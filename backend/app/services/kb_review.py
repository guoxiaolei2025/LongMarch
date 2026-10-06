"""知识库摄取人工审核（P2-9）：pending 快照 + unified diff + 通过/驳回。

设计要点（依据《知识库Schema约定》第 7.1 节「摄取」与第 8 节「史实与审核红线」）：
- 摄取阶段**绝不直接写 ``wiki/``**：LLM 生成的页面先落在
  ``knowledge-base/.pending/<review_id>/wiki/...`` 快照目录，供管理员审核 diff；
- 审核通过：快照复制（覆盖）到 ``wiki/``，并追加 ``log.md``、补齐 ``index.md`` 条目；
- 审核驳回：快照移动到 ``.rejected/<review_id>/`` 保留审计轨迹；
- 知识库不是 git 仓库（上级目录的 git 仓库与本项目无关），
  因此 diff 与回滚全部基于「文件系统快照 + difflib」自实现，不使用任何 git 命令。
"""

from __future__ import annotations

import difflib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.knowledge import KnowledgeReview
from app.services.crawler import HEADERS, _extract_article_body, _extract_meta
from app.services.knowledge_wiki import (
    WIKI_ROOT,
    _append_file,
    _parse_index,
    _read_file,
    _write_file,
)
from app.services.llm import llm_client

# ------------------------------------------------------------
# 目录约定（均相对 knowledge-base 根目录）
# ------------------------------------------------------------
KB_ROOT: Path = WIKI_ROOT
WIKI_DIR: Path = KB_ROOT / "wiki"
PENDING_ROOT: Path = KB_ROOT / ".pending"
REJECTED_ROOT: Path = KB_ROOT / ".rejected"
APPROVED_ROOT: Path = KB_ROOT / ".approved"   # 已通过审批的快照归档（审计轨迹）
RAW_INGEST_DIR: Path = KB_ROOT / "raw" / "ingest"
CRAWL_LOG_REL = "crawl_log.md"
LOG_REL = "log.md"
INDEX_REL = "index.md"
# index.md 分区标题（页面目录名 → 人类可读分区名），用于把新条目插入正确分区
_INDEX_SECTIONS = {
    "battles": "Battles",
    "persons": "Persons",
    "events": "Events",
    "concepts": "Concepts",
    "sources": "Sources",
}

MAX_PAGES = 6               # 单次摄取最多生成的页面数（Schema：1~6）
MIN_PAGES = 1
MAX_DIFF_BYTES = 200 * 1024  # diff_text 总长度上限 200KB
MAX_LLM_SOURCE_CHARS = 12000  # 送给 LLM 的史料正文上限（raw 落盘仍保留全文）
RESERVED_TOP_DIRS = {"raw", "wiki", ".pending", ".rejected"}
REQUIRED_FRONTMATTER = (
    "type",
    "id",
    "title",
    "lang",
    "tags",
    "sources",
    "updated",
    "audit_status",
)


# ------------------------------------------------------------
# 通用小工具
# ------------------------------------------------------------
def _safe_filename(title: str) -> str:
    """标题转安全文件名（去掉路径分隔符与非法字符）。"""
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", (title or "").strip())
    name = re.sub(r"\s+", "_", name).strip("._")
    return (name or "未命名史料")[:60]


def _safe_title(title: str) -> str:
    """标题转单行字符串（入库字段用）。"""
    text = re.sub(r"\s+", " ", (title or "").strip())
    return text[:255]


def _normalize_wiki_path(path: str) -> str | None:
    """校验并归一化 LLM 返回的页面路径。

    规则：必须落在 ``wiki/`` 下、以 ``.md`` 结尾、不含 ``..``（防路径穿越）；
    省略 ``wiki/`` 前缀时按 ``wiki/`` 补齐，但显式指向 ``raw/`` 等其它顶层目录的路径直接拒绝。
    返回相对 knowledge-base 的 posix 路径；非法返回 None。
    """
    p = (path or "").strip().replace("\\", "/").lstrip("/")
    if p.startswith("./"):
        p = p[2:]
    if not p.endswith(".md"):
        return None
    if not p.startswith("wiki/"):
        if p.split("/")[0] in RESERVED_TOP_DIRS:
            return None
        p = "wiki/" + p
    if ".." in p.split("/"):
        return None
    target = (KB_ROOT / p).resolve()
    wiki_dir = WIKI_DIR.resolve()
    if target != wiki_dir and wiki_dir not in target.parents:
        return None
    return p


def _parse_json_payload(content: str) -> dict | None:
    """从 LLM 输出中提取 JSON 对象（容忍 ```json 代码块与前后解释文字）。"""
    text = (content or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(_repair_json(text[start : end + 1]))
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _repair_json(text: str) -> str:
    """轻量 JSON 修复：去掉尾随逗号（LLM 常见问题）。"""
    return re.sub(r",\s*([}\]])", r"\1", text)


# ------------------------------------------------------------
# 史料抓取与落盘
# ------------------------------------------------------------
def _fetch_source(source_url: str) -> tuple[str, str, dict]:
    """抓取网页正文，返回 ``(正文, 页面标题, meta)``。编码按页面声明处理。"""
    try:
        resp = httpx.get(
            source_url, timeout=25.0, follow_redirects=True, headers=HEADERS
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"史料抓取失败：{exc}") from exc

    # 编码按页面处理：优先页面自身 charset，缺失时按 utf-8（参考 crawler.py）
    try:
        resp.encoding = resp.charset_encoding or "utf-8"
    except (AttributeError, TypeError):
        resp.encoding = "utf-8"
    html = resp.text

    body = _extract_article_body(html)
    if len(body) < 50:
        # 兜底：直接用纯文本（短页面 / 非标准结构）
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()
        body = soup.get_text("\n", strip=True)
    body = body.strip()
    if len(body) < 50:
        raise HTTPException(status_code=502, detail="史料抓取失败：未能从页面提取正文")

    page_title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if m:
        page_title = re.sub(r"\s+", " ", m.group(1)).strip()
    return body, page_title, _extract_meta(html)


def _save_raw_source(
    *, title: str, source_name: str | None, source_url: str | None,
    text: str, meta: dict | None = None,
) -> str:
    """原始史料落盘到 ``raw/ingest/<YYYYMMDD-HHMM>-<安全标题>.md``，并追加 crawl_log。

    返回相对 knowledge-base 的落盘路径。
    """
    RAW_INGEST_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    stamp_id = now.strftime("%Y%m%d-%H%M")
    base = f"{stamp_id}-{_safe_filename(title)}"
    path = RAW_INGEST_DIR / f"{base}.md"
    idx = 2
    while path.exists():
        path = RAW_INGEST_DIR / f"{base}-{idx}.md"
        idx += 1

    meta = meta or {}
    lines = [
        f"# {title}",
        "",
        f"来源：{source_name or '未知'}",
        f"原文：{source_url or '手动录入'}",
        f"作者：{meta.get('author') or '未知'}",
        f"发布时间：{meta.get('pub_date') or '未知'}",
        f"采集时间：{now.strftime('%Y-%m-%d %H:%M')}",
        "",
        "---",
        "",
        text.strip(),
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")

    rel = path.relative_to(KB_ROOT).as_posix()
    _append_file(
        CRAWL_LOG_REL,
        f"- [{now.strftime('%Y-%m-%d %H:%M')}] ingest: {title} "
        f"({len(text)}字) {source_url or '手动录入'}\n",
    )
    return rel


# ------------------------------------------------------------
# LLM 生成页面变更
# ------------------------------------------------------------
_INGEST_SYSTEM = (
    "你是红军长征知识库的维护者，严格依据《知识库 Schema 约定》工作，"
    "只依据给定史料改写页面，禁止编造、推测性补全历史细节。\n"
    "输出要求（必须严格遵守）：\n"
    "1) 只输出一个 JSON 对象，不要 markdown 代码块、不要解释文字；\n"
    '2) 结构：{"summary": "变更摘要", "pages": [{"path": "wiki/xxx/yyy.zh.md",'
    ' "content": "页面完整 markdown 内容"}]}；\n'
    "3) pages 数量 1~6 个，优先更新已有同名页面（path 必须与已有页面一致），"
    "确需新建时才用新 path；\n"
    "4) path 必须位于 wiki/ 下、以 .md 结尾、文件名为 <id>.<lang>.md；\n"
    "5) content 必须是完整页面（不是 diff/片段），首行开始即为 YAML frontmatter，"
    "必须包含 type/id/title/lang/tags/sources/updated/audit_status 八个字段，"
    "其中 audit_status 固定为 pending；\n"
    "6) 正文按 Schema 的页面模板组织（战斗页：概览/背景/敌我兵力/战斗过程/"
    "历史意义/关联诗词/关联人物/参考文献；人物页：生平/长征事迹/参与战役/"
    "历史评价/参考文献），页面内引用使用相对链接；\n"
    "7) 每页正文控制在 300~800 字，简明准确。"
)


def _generate_pages(
    text: str, *, title: str, source_name: str | None, source_url: str | None
) -> tuple[str, list[dict]]:
    """调用 LLM 生成页面变更，返回 ``(summary, pages)``；失败抛 503（不写 pending）。"""
    schema = _read_file("SCHEMA.md")
    index_text = _read_file(INDEX_REL)
    entries = _parse_index(index_text)[:200]
    source_excerpt = text[:MAX_LLM_SOURCE_CHARS]
    truncated = "（史料过长，已截断）" if len(text) > MAX_LLM_SOURCE_CHARS else ""

    user = (
        "## 一、Schema 规范（节选）\n"
        f"{schema[:6000]}\n\n"
        "## 二、index.md 现有条目（新建页面前先检查是否已有对应页面，优先更新）\n"
        f"{entries}\n\n"
        "## 三、待摄取史料\n"
        f"标题：{title}\n来源：{source_name or '未知'}\n原文链接：{source_url or '手动录入'}\n"
        f"正文{truncated}：\n{source_excerpt}\n\n"
        "请输出 JSON 对象。"
    )

    try:
        result = llm_client.chat(_INGEST_SYSTEM, user, max_tokens=6000)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=f"LLM 摄取失败：{exc}") from exc
    except Exception as exc:  # 网络/超时/服务端错误
        raise HTTPException(status_code=503, detail=f"LLM 摄取失败：{exc}") from exc

    data = _parse_json_payload(getattr(result, "content", "") or "")
    if data is None:
        raise HTTPException(
            status_code=503,
            detail="LLM 摄取失败：返回内容不是合法 JSON 对象（已丢弃本次变更）",
        )

    summary = str(data.get("summary") or "").strip()
    raw_pages = data.get("pages")
    if not isinstance(raw_pages, list):
        raise HTTPException(
            status_code=503, detail="LLM 摄取失败：JSON 中缺少 pages 数组"
        )

    pages: list[dict] = []
    seen: set[str] = set()
    for item in raw_pages:
        if not isinstance(item, dict):
            continue
        rel = _normalize_wiki_path(str(item.get("path") or ""))
        content = item.get("content")
        if not rel or not isinstance(content, str) or not content.strip():
            continue
        if rel in seen:
            continue
        seen.add(rel)
        pages.append({"path": rel, "content": content.rstrip() + "\n"})
        if len(pages) >= MAX_PAGES:
            break

    if len(pages) < MIN_PAGES:
        raise HTTPException(
            status_code=503, detail="LLM 摄取失败：未生成任何有效 wiki 页面"
        )
    return summary or f"摄取《{title}》，生成 {len(pages)} 个页面变更", pages


# ------------------------------------------------------------
# 快照与 diff
# ------------------------------------------------------------
def _write_snapshot(dir_name: str, pages: list[dict]) -> str:
    """把页面写入 ``.pending/<dir_name>/wiki/...``，返回相对 pending_dir。"""
    snap = PENDING_ROOT / dir_name
    if snap.exists():
        shutil.rmtree(snap)
    for page in pages:
        dest = snap / page["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(page["content"], encoding="utf-8")
    return f".pending/{dir_name}"


def _make_diff(pages: list[dict]) -> str:
    """对每个页面与 ``wiki/`` 现有同名文件做 unified diff（新文件与空内容对比）。"""
    chunks: list[str] = []
    for page in pages:
        rel = page["path"]
        old = _read_file(rel)
        new = page["content"]
        diff = difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=f"a/{rel}",
            tofile=f"b/{rel}",
            lineterm="\n",
        )
        body = "".join(diff)
        if not body:
            body = "（内容与现有页面一致，无差异）\n"
        chunks.append(f"# ===== {rel} =====\n{body}")
    text = "\n".join(chunks)
    if len(text.encode("utf-8")) > MAX_DIFF_BYTES:
        cut = text.encode("utf-8")[:MAX_DIFF_BYTES].decode("utf-8", errors="ignore")
        text = (
            cut
            + f"\n\n... [diff 超过 {MAX_DIFF_BYTES // 1024}KB，已截断；"
            f"本次共 {len(pages)} 个页面变更]"
        )
    return text


# ------------------------------------------------------------
# 摄取入口（绝不写 wiki/）
# ------------------------------------------------------------
def create_review(
    db: Session | None,
    *,
    source_url: str | None = None,
    source_name: str | None = None,
    title: str | None = None,
    text: str | None = None,
    task_id: int | None = None,
    created_by: str | None = None,
) -> KnowledgeReview:
    """摄取史料并生成待审核变更（pending 快照 + unified diff）。

    流程：抓取正文（text 为空时）→ raw 落盘 + crawl_log → LLM 生成页面
    → 写入 ``.pending/<review_id>/`` → 生成 diff → 写 ``knowledge_review`` 行。

    ``db`` 为 None 时返回未入库的 ``KnowledgeReview``（快照目录用时间戳命名）。
    LLM 失败一律抛 ``HTTPException(503)``，且不写 pending。
    """
    if not (text and text.strip()):
        if not source_url:
            raise HTTPException(
                status_code=400, detail="缺少史料内容：text 与 source_url 至少提供一个"
            )
        body, page_title, meta = _fetch_source(source_url)
        text = body
        title = title or page_title
    else:
        meta = {}
        text = text.strip()

    title = _safe_title(title or source_name or "未命名史料")
    source_url = (source_url or "").strip() or None
    source_name = (source_name or "").strip() or None

    # 1) 原始史料落盘（只读留档，不参与合入）
    raw_rel = _save_raw_source(
        title=title,
        source_name=source_name,
        source_url=source_url,
        text=text,
        meta=meta,
    )

    # 2) LLM 生成页面变更（失败抛 503，不写 pending）
    summary, pages = _generate_pages(
        text, title=title, source_name=source_name, source_url=source_url
    )
    if raw_rel not in summary:
        summary = f"{summary}（原始史料：{raw_rel}）"

    # 3) 先入库拿 review_id（flush），再按其命名快照目录
    review = KnowledgeReview(
        task_id=task_id,
        source_url=source_url,
        source_name=source_name,
        title=title,
        summary=summary,
        page_count=len(pages),
        status=0,
        created_by=created_by,
        is_deleted=0,
    )
    if db is not None:
        try:
            db.add(review)
            db.flush()  # 拿到自增 id，用于快照目录命名
        except Exception:
            db.rollback()
            raise

    try:
        dir_name = str(review.id) if review.id is not None else datetime.now().strftime(
            "%Y%m%d-%H%M%S"
        )
        review.pending_dir = _write_snapshot(dir_name, pages)
        review.diff_text = _make_diff(pages)
        if db is not None:
            db.commit()
            db.refresh(review)
    except Exception:
        if db is not None:
            db.rollback()
        raise
    return review


# ------------------------------------------------------------
# 审核：通过 / 驳回
# ------------------------------------------------------------
def _resolve_pending_dir(review: KnowledgeReview) -> Path:
    """解析并校验待审快照目录（必须位于 knowledge-base 内且存在）。"""
    rel = (review.pending_dir or "").strip().replace("\\", "/")
    if not rel:
        raise HTTPException(status_code=400, detail="该审核记录缺少待审快照目录")
    path = (KB_ROOT / rel).resolve()
    if KB_ROOT not in path.parents:
        raise HTTPException(status_code=400, detail="待审快照目录非法（越界）")
    if not path.is_dir():
        raise HTTPException(status_code=400, detail="待审快照目录不存在或已被清理")
    return path


def _page_meta(rel: str) -> tuple[str, str]:
    """从快照页面中取「标题」与「一句话摘要」，用于补 index.md 条目。"""
    text = _read_file(rel)
    title = ""
    m = re.search(r"^title:\s*(.+)$", text, re.M)
    if m:
        title = m.group(1).strip().strip("\"'")
    if not title:
        title = Path(rel).name.replace(".zh.md", "").replace(".en.md", "").replace(".md", "")

    brief = ""
    body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", text, count=1, flags=re.S)
    for line in body.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-") or line.startswith(">"):
            continue
        brief = re.sub(r"[*`\[\]]", "", line)
        break
    return title, (brief[:60] or "新增页面")


_AUDIT_RE = re.compile(r"^(audit_status\s*:\s*)(\S.*)$", re.M)


def _mark_audit_approved(path: Path) -> bool:
    """把已合入页面的 frontmatter ``audit_status`` 置为 approved。

    遵循《知识库 Schema 约定》§3.1/§7.1：LLM 产出为 pending，**人工审核通过后才生效**，
    因此这里由审核动作本身翻转审计状态（对外发布只读 approved 页面）。
    仅改写文件开头第一个 frontmatter 块，正文不动。
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    if not text.startswith("---"):
        return False
    end = text.find("\n---", 3)
    if end < 0:
        return False
    head, tail = text[:end], text[end:]
    if "audit_status" not in head:
        return False
    new_head = _AUDIT_RE.sub(r"\1approved", head, count=1)
    if new_head == head:
        return False
    path.write_text(new_head + tail, encoding="utf-8")
    return True


def _insert_index_entry(index_text: str, rel: str, line: str) -> str:
    """把索引条目插入到 ``rel`` 所属类型/语言的分区里（分区不存在则在文件末尾新建）。

    分区标题沿用 index.md 现有约定：``## Battles (战斗)`` / ``## Persons (en)`` 等。
    """
    type_name = Path(rel).parent.name          # battles / persons / events / concepts / sources
    is_en = rel.endswith(".en.md")
    section = _INDEX_SECTIONS.get(type_name, type_name.title())
    heading = f"## {section} (en)" if is_en else f"## {section}"
    lines = index_text.rstrip().splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip() == heading), None)
    if start is None:
        return "\n".join(lines + ["", heading, "", line, ""]).lstrip("\n")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    # 插到该分区最后一条条目之后（跳过分区末的空白行）
    insert_at = end
    while insert_at > start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, line)
    return "\n".join(lines) + "\n"


def approve_review(
    db: Session, review: KnowledgeReview, *, reviewer: str, note: str | None = None
) -> KnowledgeReview:
    """审核通过：快照合入 ``wiki/`` → 追加 log.md → 补齐 index.md 条目。"""
    if review.status != 0:
        raise HTTPException(status_code=400, detail="该变更已审核，不能重复审核")
    snap = _resolve_pending_dir(review)

    merged: list[str] = []
    for f in sorted(snap.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(snap).as_posix()
        if not rel.startswith("wiki/") or not rel.endswith(".md"):
            continue  # 只合入 wiki 页面
        rel = _normalize_wiki_path(rel)
        if not rel:
            continue
        dest = (KB_ROOT / rel).resolve()
        if WIKI_DIR.resolve() not in dest.parents:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        # 审核通过即生效：frontmatter 审计状态由 pending 翻转为 approved
        _mark_audit_approved(dest)
        merged.append(rel)

    if not merged:
        raise HTTPException(status_code=400, detail="待审快照中没有可合入的 wiki 页面")

    # log.md（Schema 第 6 节格式）
    log_title = review.title or review.source_name or "知识库摄取"
    _append_file(
        LOG_REL,
        f"## [{datetime.now().strftime('%Y-%m-%d')}] ingest | {log_title}\n",
    )

    # index.md 补齐新页面条目：按页面类型与语言插入对应分区（而非盲追加到文件末尾，
    # 否则新页面会全部堆到最后一个分区里，破坏索引可读性与定位效率）
    index_text = _read_file(INDEX_REL)
    if index_text:
        for rel in merged:
            if f"]({rel})" in index_text:
                continue
            title, brief = _page_meta(rel)
            line = f"- [{title}]({rel}) — {brief}"
            index_text = _insert_index_entry(index_text, rel, line)
        _write_file(INDEX_REL, index_text if index_text.endswith("\n") else index_text + "\n")

    # 审核通过后归档快照：.pending/<dir> → .approved/<dir>
    # （与驳回进 .rejected/ 对称；避免已通过的快照长期堆在待审区造成误判与重复合入风险）
    rel = (review.pending_dir or "").strip().replace("\\", "/")
    if rel:
        src = (KB_ROOT / rel).resolve()
        if KB_ROOT in src.parents and src.is_dir():
            APPROVED_ROOT.mkdir(parents=True, exist_ok=True)
            dest = APPROVED_ROOT / src.name
            if dest.exists():
                dest = APPROVED_ROOT / f"{src.name}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
            shutil.move(str(src), str(dest))
            review.pending_dir = dest.relative_to(KB_ROOT).as_posix()

    review.status = 1
    review.reviewer = reviewer
    review.reviewed_at = datetime.now()
    review.review_note = note
    db.commit()
    db.refresh(review)
    return review


def reject_review(
    db: Session, review: KnowledgeReview, *, reviewer: str, note: str | None = None
) -> KnowledgeReview:
    """审核驳回：理由必填；快照移动到 ``.rejected/<dir>/`` 保留审计轨迹。"""
    if review.status != 0:
        raise HTTPException(status_code=400, detail="该变更已审核，不能重复审核")
    if not (note and note.strip()):
        raise HTTPException(status_code=400, detail="驳回理由不能为空")

    rel = (review.pending_dir or "").strip().replace("\\", "/")
    if rel:
        src = (KB_ROOT / rel).resolve()
        if KB_ROOT in src.parents and src.is_dir():
            REJECTED_ROOT.mkdir(parents=True, exist_ok=True)
            dest = REJECTED_ROOT / src.name
            if dest.exists():
                dest = REJECTED_ROOT / (
                    f"{src.name}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
                )
            shutil.move(str(src), str(dest))

    review.status = 2
    review.reviewer = reviewer
    review.reviewed_at = datetime.now()
    review.review_note = note.strip()
    db.commit()
    db.refresh(review)
    return review


__all__ = [
    "KB_ROOT",
    "PENDING_ROOT",
    "REJECTED_ROOT",
    "APPROVED_ROOT",
    "RAW_INGEST_DIR",
    "create_review",
    "approve_review",
    "reject_review",
]
