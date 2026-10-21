"""知识库史实校验 Lint（P2-10）：结构检查 + LLM 语义检查。

依据《知识库Schema约定》第 7.3 节「维护（Lint）」：
1. 检查页面间矛盾（新史料 vs 旧结论）、过期结论（LLM 语义检查）；
2. 检查孤儿页（无入链）、缺失交叉引用、概念缺页（纯 Python 结构检查）。

结构检查项（均为逐页纯 Python 扫描，不依赖 LLM）：
- ``broken_link``        error   页面内相对 .md 链接指向的文件不存在
- ``orphan_page``        warning 没有任何其他页面指向它（sources 页与 index 计入入链）
- ``missing_index``      warning 页面未出现在 index.md 的链接里
- ``index_missing_file`` error   index.md 中的链接指向不存在的文件
- ``missing_frontmatter`` error  缺少 frontmatter 或缺少任一必需字段
- ``invalid_id``         warning frontmatter 的 id 与文件名（去 .lang）不一致
- ``missing_lang_pair``  warning 存在 .zh.md 但缺少同名 .en.md（或反之）
- ``empty_page``         warning 正文（去掉 frontmatter）少于 100 字

LLM 检查：把所有页面「id + 标题 + 正文摘要（每页截断 800 字）」交给 LLM，
要求只输出 JSON 数组，转换为 ``kind="llm_conflict"`` 的 issue；
LLM 调用/解析失败只写入 ``llm_analysis`` 说明，**不让整个 Lint 失败**。
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path

from app.services.knowledge_wiki import WIKI_ROOT, _append_file, _read_file
from app.services.llm import llm_client

logger = logging.getLogger("longmarch.kb_lint")

# ------------------------------------------------------------
# 常量
# ------------------------------------------------------------
KB_ROOT: Path = WIKI_ROOT
WIKI_DIR: Path = KB_ROOT / "wiki"
INDEX_REL = "index.md"
LOG_REL = "log.md"
REPORT_REL = "lint_report.md"

REQUIRED_FRONTMATTER = ("type", "id", "title", "lang", "tags", "sources", "audit_status")
MIN_BODY_CHARS = 100          # 正文少于 100 字判定为空页
LLM_EXCERPT_CHARS = 800       # 每页送给 LLM 的正文字数上限
MAX_LLM_ANALYSIS_CHARS = 4000  # llm_analysis 落库/落盘的原始说明上限
LEVEL_ORDER = {"error": 0, "warning": 1, "info": 2}

_LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.S)


# ------------------------------------------------------------
# 小工具
# ------------------------------------------------------------
def _list_pages() -> list[str]:
    """列出 wiki 下所有 markdown 页面（相对 knowledge-base 的 posix 路径，已排序）。"""
    if not WIKI_DIR.is_dir():
        return []
    return sorted(
        p.relative_to(KB_ROOT).as_posix()
        for p in WIKI_DIR.rglob("*.md")
        if p.is_file()
    )


def _split_frontmatter(text: str) -> tuple[dict, str]:
    """拆分 frontmatter 与正文，返回 ``(字段字典, 正文)``。"""
    if not text.lstrip().startswith("---"):
        return {}, text
    m = _FRONTMATTER_RE.match(text.lstrip())
    if not m:
        return {}, text
    fields: dict[str, str] = {}
    for line in m.group(1).splitlines():
        line = line.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        m2 = re.match(r"^([A-Za-z_][\w\-]*)\s*:\s*(.*)$", line)
        if m2:
            fields[m2.group(1)] = m2.group(2).strip().strip("\"'")
    return fields, text.lstrip()[m.end():]


def _iter_md_links(text: str) -> list[str]:
    """提取页面内的相对 .md 链接目标（忽略 http/#/mailto 等）。"""
    targets: list[str] = []
    for m in _LINK_RE.finditer(text):
        target = m.group(1).strip()
        if not target or target.startswith(("http://", "https://", "#", "mailto:", "data:")):
            continue
        if not target.split("#")[0].endswith(".md"):
            continue
        targets.append(target.split("#")[0])
    return targets


def _resolve(base_rel: str, target: str) -> str | None:
    """把页面内相对链接解析为相对 knowledge-base 的 posix 路径。"""
    if target.startswith("/"):
        rel = target.lstrip("/")
    else:
        base_dir = str(Path(base_rel).parent).replace("\\", "/")
        base_dir = "" if base_dir == "." else base_dir
        rel = f"{base_dir}/{target}" if base_dir else target
    parts: list[str] = []
    for seg in rel.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if not parts:
                return None  # 越界（逃出 knowledge-base）
            parts.pop()
            continue
        parts.append(seg)
    return "/".join(parts) or None


def _exists(rel: str) -> bool:
    return (KB_ROOT / rel).is_file()


def _issue(level: str, kind: str, page: str, detail: str, suggestion: str | None = None) -> dict:
    """构造一条 Lint 问题（字段与 types.ts 的 LintIssue 对齐）。"""
    item = {"level": level, "kind": kind, "page": page, "detail": detail}
    if suggestion:
        item["suggestion"] = suggestion
    return item


# ------------------------------------------------------------
# 结构检查
# ------------------------------------------------------------
def _structure_issues(
    pages: list[str], contents: dict[str, str], index_text: str
) -> list[dict]:
    """逐页结构检查（纯 Python）。"""
    issues: list[dict] = []
    pages_set = set(pages)

    # index.md 中的链接（相对 knowledge-base）
    index_links: set[str] = set()
    for target in _iter_md_links(index_text):
        rel = _resolve(INDEX_REL, target)
        if rel is None:
            issues.append(
                _issue("error", "index_missing_file", INDEX_REL, f"索引链接越界：{target}")
            )
            continue
        index_links.add(rel)
        if not _exists(rel):
            issues.append(
                _issue(
                    "error",
                    "index_missing_file",
                    INDEX_REL,
                    f"索引链接指向不存在的文件：{target}",
                    "请修正 index.md 中的链接或补齐对应页面",
                )
            )

    # 页面内链接与反向链接表
    backlinks: dict[str, set[str]] = {}
    for rel in pages:
        for target in _iter_md_links(contents[rel]):
            resolved = _resolve(rel, target)
            if resolved is None:
                issues.append(
                    _issue(
                        "error",
                        "broken_link",
                        rel,
                        f"相对链接越界（逃出知识库）：{target}",
                        "改用知识库内相对路径",
                    )
                )
                continue
            backlinks.setdefault(resolved, set()).add(rel)
            if not _exists(resolved):
                issues.append(
                    _issue(
                        "error",
                        "broken_link",
                        rel,
                        f"相对链接指向不存在的文件：{target}",
                        f"请创建 {resolved} 或修正链接",
                    )
                )

    for rel in pages:
        text = contents[rel]
        fields, body = _split_frontmatter(text)
        missing = [f for f in REQUIRED_FRONTMATTER if f not in fields]
        if not fields or missing:
            issues.append(
                _issue(
                    "error",
                    "missing_frontmatter",
                    rel,
                    "缺少 frontmatter 必需字段：" + ("、".join(missing) if missing else "整个 frontmatter 块"),
                    "按 SCHEMA 第 3.1 节补齐 frontmatter（type/id/title/lang/tags/sources/updated/audit_status）",
                )
            )

        # id 与文件名一致性
        stem = Path(rel).name
        for suffix in (".zh.md", ".en.md", ".md"):
            if stem.endswith(suffix):
                stem = stem[: -len(suffix)]
                break
        fm_id = fields.get("id", "")
        if fm_id and fm_id != stem:
            issues.append(
                _issue(
                    "warning",
                    "invalid_id",
                    rel,
                    f"frontmatter id（{fm_id}）与文件名（{stem}）不一致",
                    "按命名规范改为 <id>.<lang>.md",
                )
            )

        # 中英语言对
        if rel.endswith(".zh.md"):
            pair = rel[: -len(".zh.md")] + ".en.md"
            if pair not in pages_set:
                issues.append(
                    _issue(
                        "warning",
                        "missing_lang_pair",
                        rel,
                        f"缺少英文对应页：{pair}",
                        "按 SCHEMA 第 4 节补齐中英成对页面（英文页需人工审核）",
                    )
                )
        elif rel.endswith(".en.md"):
            pair = rel[: -len(".en.md")] + ".zh.md"
            if pair not in pages_set:
                issues.append(
                    _issue(
                        "warning",
                        "missing_lang_pair",
                        rel,
                        f"缺少中文对应页：{pair}",
                        "按 SCHEMA 第 4 节补齐中英成对页面",
                    )
                )

        # 空页
        plain = re.sub(r"\s+", "", re.sub(r"[#*>`\[\]()\-]", "", body))
        if len(plain) < MIN_BODY_CHARS:
            issues.append(
                _issue(
                    "warning",
                    "empty_page",
                    rel,
                    f"正文过短（{len(plain)} 字，少于 {MIN_BODY_CHARS} 字）",
                    "补充史料依据与内容，或标记为 deprecated 归档",
                )
            )

        # 孤儿页 / 索引缺失
        srcs = backlinks.get(rel, set()) - {rel}
        if not srcs and rel not in index_links:
            issues.append(
                _issue(
                    "warning",
                    "orphan_page",
                    rel,
                    "没有任何其他页面或 index.md 指向它（孤儿页）",
                    "在相关页面补交叉引用，或加入 index.md",
                )
            )
        if rel not in index_links:
            issues.append(
                _issue(
                    "warning",
                    "missing_index",
                    rel,
                    "未出现在 index.md 的链接条目中",
                    "在 index.md 对应分类下补一行：- [标题](路径) — 一句话摘要",
                )
            )

    return issues


# ------------------------------------------------------------
# LLM 语义检查
# ------------------------------------------------------------
_LLM_SYSTEM = (
    "你是红军长征史料校验员。给定知识库多个页面的摘要，只找**互斥问题**：\n"
    "1) 同一事实在两页给出互相矛盾的表述（时间、地点、番号、兵力数字、人物职务、伤亡数字等不能同时成立）；\n"
    "2) 与权威党史口径明显不符的过期结论（如把不存在的事物当作事实）。\n"
    "以下情况**一律不要输出**：两页详略不同、职务可以衔接、需要人工核对但未构成矛盾、"
    "仅提示'需核对'或'未见矛盾'、写作风格差异。\n"
    "每条 detail 必须同时引用两处的具体表述（'A 页作「…」，B 页作「…」'），否则不要输出。\n"
    "没有真正互斥的问题时，必须输出空数组 []。\n"
    "只输出 JSON 数组，不要 markdown 代码块、不要任何解释文字。\n"
    '格式：[{"page": "wiki/battles/xxx.zh.md", "detail": "A 页作「…」，B 页作「…」，二者矛盾",'
    ' "severity": "warning|error"}]\n'
    "没有发现问题时输出 []。禁止编造问题，禁止把页面自身的写作风格算作矛盾。"
)


def _parse_json_array(content: str) -> list | None:
    """从 LLM 输出中提取 JSON 数组（容忍代码块包裹），失败返回 None。"""
    text = (content or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(re.sub(r",\s*([}\]])", r"\1", text[start : end + 1]))
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, list) else None


def _salvage_objects(content: str) -> list[dict]:
    """从**被截断**的 JSON 数组里抢救完整对象（大括号配对扫描，跳过字符串内的括号）。

    背景：LLM 输出超过 ``max_tokens`` 时数组会被截断，整段 ``json.loads`` 必然失败，
    此前会静默丢弃全部告警（summary 显示 0，掩盖真实问题）。这里逐个对象解析。
    """
    text = content or ""
    out: list[dict] = []
    depth = 0
    start: int | None = None
    in_str = False
    escaped = False
    for i, ch in enumerate(text):
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth:
                depth -= 1
                if depth == 0 and start is not None:
                    chunk = text[start : i + 1]
                    try:
                        obj = json.loads(chunk)
                    except (json.JSONDecodeError, ValueError):
                        obj = None
                    if isinstance(obj, dict):
                        out.append(obj)
                    start = None
    return out


def _llm_check(pages: list[str], contents: dict[str, str]) -> tuple[list[dict], str | None]:
    """LLM 语义检查，返回 ``(issues, llm_analysis)``；任何失败都不抛异常。"""
    if not pages:
        return [], None

    blocks: list[str] = []
    for rel in pages:
        fields, body = _split_frontmatter(contents[rel])
        excerpt = re.sub(r"\s+", " ", body).strip()[:LLM_EXCERPT_CHARS]
        blocks.append(
            f"### {rel}\nid: {fields.get('id', '?')} | title: {fields.get('title', '?')}"
            f" | lang: {fields.get('lang', '?')}\n正文摘要：{excerpt}"
        )
    user = "以下是知识库页面摘要：\n\n" + "\n\n".join(blocks) + "\n\n请输出 JSON 数组。"

    try:
        # 放宽输出上限：212 页摘要的语义告警可能超过 2000 token，截断会导致解析失败
        result = llm_client.chat(_LLM_SYSTEM, user, max_tokens=6000)
    except RuntimeError as exc:  # LLM 未配置
        return [], f"LLM 未配置，已跳过语义检查：{exc}"
    except Exception as exc:  # 网络/服务端错误：不阻断整体 Lint
        return [], f"LLM 调用失败，已跳过语义检查：{exc}"

    raw = getattr(result, "content", "") or ""
    data = _parse_json_array(raw)
    salvaged = 0
    if data is None:
        # 输出被截断时，从完整对象中抢救告警（不再静默丢弃）
        data = _salvage_objects(raw)
        salvaged = len(data)
        if not data:
            return [], f"LLM 分析结果解析失败，未生成语义告警。原始输出：{raw[:1000]}"
        logger.warning("LLM Lint 输出被截断，已抢救 %d 条告警（可调大 max_tokens）", salvaged)

    issues: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        page = str(item.get("page") or "").strip().lstrip("/")
        detail = str(item.get("detail") or "").strip()
        if not page or not detail:
            continue
        if not page.endswith(".md"):
            continue
        severity = str(item.get("severity") or "warning").strip().lower()
        level = "error" if severity == "error" else "warning"
        issues.append(
            _issue(
                level,
                "llm_conflict",
                page,
                detail,
                "请管理员人工甄别，必要时置采集任务 conflict_alert=1",
            )
        )
    if salvaged:
        return (
            issues,
            f"⚠ LLM 输出被截断，已从完整对象中抢救 {salvaged} 条告警（如需全量请调大 max_tokens）。\n"
            + raw[:MAX_LLM_ANALYSIS_CHARS],
        )
    return issues, raw[:MAX_LLM_ANALYSIS_CHARS]


# ------------------------------------------------------------
# 报告
# ------------------------------------------------------------
def _write_report(report: dict) -> str:
    """写出人可读的 ``lint_report.md``，返回报告内容。"""
    lines = [
        "# 知识库 Lint 报告",
        "",
        f"- 检查时间：{report['checked_at']}",
        f"- 页面总数：{report['page_count']}",
        f"- 问题统计：error {report['summary']['error']} / "
        f"warning {report['summary']['warning']} / info {report['summary']['info']}",
        "",
    ]
    issues = report["issues"]
    if not issues:
        lines += ["## 检查结果", "", "未发现问题。", ""]
    else:
        for level, label in (("error", "错误"), ("warning", "告警"), ("info", "提示")):
            group = [i for i in issues if i["level"] == level]
            if not group:
                continue
            lines += [f"## {label}（{len(group)}）", ""]
            for item in group:
                lines.append(f"- **[{item['kind']}]** `{item['page']}` — {item['detail']}")
                if item.get("suggestion"):
                    lines.append(f"  - 建议：{item['suggestion']}")
            lines.append("")

    lines += ["## LLM 语义分析", "", report.get("llm_analysis") or "（未启用或未执行）", ""]
    content = "\n".join(lines)
    path = KB_ROOT / REPORT_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return content


# ------------------------------------------------------------
# 入口
# ------------------------------------------------------------
def lint_wiki(db=None, *, with_llm: bool = True) -> dict:
    """执行知识库健康检查，返回与前端 ``LintReport`` 一致的结构。

    :param db: 预留数据库会话（当前 Lint 不改写业务表，仅用于未来冲突告警落库）
    :param with_llm: 是否执行 LLM 语义检查；LLM 失败不会让整体失败
    """
    pages = _list_pages()
    contents = {rel: _read_file(rel) for rel in pages}
    index_text = _read_file(INDEX_REL)

    issues = _structure_issues(pages, contents, index_text)

    llm_analysis: str | None = None
    if with_llm:
        llm_issues, llm_analysis = _llm_check(pages, contents)
        issues.extend(llm_issues)

    issues.sort(key=lambda i: (LEVEL_ORDER.get(i["level"], 9), i["kind"], i["page"]))
    summary = {"error": 0, "warning": 0, "info": 0}
    for item in issues:
        summary[item["level"]] = summary.get(item["level"], 0) + 1

    report = {
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "page_count": len(pages),
        "issues": issues,
        "llm_analysis": llm_analysis,
        "summary": summary,
    }
    _write_report(report)
    _append_file(
        LOG_REL,
        f"## [{datetime.now().strftime('%Y-%m-%d')}] lint | "
        f"检查发现 {len(issues)} 处问题\n",
    )
    return report


__all__ = ["lint_wiki", "REPORT_REL"]
