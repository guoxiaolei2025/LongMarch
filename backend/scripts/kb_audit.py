"""知识库健康检查（llm-wiki 模式）。

用途：定期体检 ``knowledge-base/``，输出 Markdown 报告，覆盖：
  1) 页面结构：frontmatter 完整性、id 与文件名一致性、空页、中英配对、审计状态分布；
  2) 索引一致性：index.md 指向缺失文件 / 页面未登记索引；
  3) 链接图：断链、孤儿页（无任何入链）、出链数；
  4) **RAW 覆盖率**：raw/ 下尚未被任何 wiki 页面「消化」（frontmatter sources 或正文引用）的素材，
     按体量排序，作为下一轮摄取的优先队列。

用法：
    cd backend
    .\\.venv\\Scripts\\python.exe scripts\\kb_audit.py            # Markdown 报告到标准输出
    .\\.venv\\Scripts\\python.exe scripts\\kb_audit.py --json     # JSON（便于脚本消费）
    .\\.venv\\Scripts\\python.exe scripts\\kb_audit.py --out knowledge-base/audit_report.md

说明：与 ``app/services/kb_lint.py``（产品化的 Lint，含 LLM 语义检查、后台 A07 调用）互补——
本脚本是**只读**的运维体检，不做 LLM 调用，聚焦结构与 RAW 覆盖度，可随时跑。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.knowledge_wiki import WIKI_ROOT  # noqa: E402

WIKI_DIR = WIKI_ROOT / "wiki"
RAW_DIR = WIKI_ROOT / "raw"
INDEX_FILE = WIKI_ROOT / "index.md"

REQUIRED_FM = ["type", "id", "title", "lang", "sources", "audit_status"]
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)

# 非长征主题的党史素材（本知识库范围外）：采集器按"党史和文献研究院"栏目整体抓取时混入，
# 不计入"待消化"队列，但在报告中单列，避免把范围外素材误当成治理欠账。
OUT_OF_SCOPE_HINTS = (
    "华中抗日根据地",
    "延安时期中国共产党对外接待",
    "与时俱进是江泽民",
    "西安事变中我们党",
    "党章是党的纪律规矩",
    "抗战时期红色音乐",
    # 学习强国「36 位军事家」中与长征无直接关系的牺牲将领（本知识库为长征主题，暂不消化）
    "14-叶挺",
    "25-许光达",
    "26-许继慎",
    "27-蔡申熙",
    "28-段德昌",
    "29-曾中生",
    "33-黄公略",
)


def is_out_of_scope(name: str) -> bool:
    return any(h in name for h in OUT_OF_SCOPE_HINTS)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """极简 frontmatter 解析（仅取 key: value 与 [a, b] 列表），返回 (meta, body)。"""
    m = FM_RE.match(text)
    if not m:
        return {}, text
    meta: dict = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if value.startswith("[") and value.endswith("]"):
            meta[key] = [v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip()]
        else:
            meta[key] = value
    return meta, text[m.end():]


def rel_posix(path: Path, base: Path) -> str:
    return path.relative_to(base).as_posix()


def load_pages() -> list[dict]:
    pages: list[dict] = []
    if not WIKI_DIR.exists():
        return pages
    for f in sorted(WIKI_DIR.rglob("*.md")):
        text = f.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(text)
        rel = rel_posix(f, WIKI_ROOT)  # wiki/...
        links = []
        for raw in LINK_RE.findall(body):
            target = raw.split("#")[0].strip()
            if not target or target.startswith(("http://", "https://", "mailto:")):
                continue
            resolved = (f.parent / target).resolve()
            links.append({"raw": target, "resolved": rel_posix(resolved, WIKI_ROOT) if resolved.exists() else None})
        pages.append(
            {
                "path": rel,
                "file": str(f),
                "meta": meta,
                "body_len": len(body.strip()),
                "links": links,
                "missing_fm": [k for k in REQUIRED_FM if k not in meta],
                "has_fm": bool(meta),
            }
        )
    return pages


def load_index_entries() -> list[dict]:
    if not INDEX_FILE.exists():
        return []
    entries = []
    for title, path in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", INDEX_FILE.read_text(encoding="utf-8")):
        if path.endswith(".md"):
            entries.append({"title": title, "path": path.strip()})
    return entries


def load_raw_files() -> list[dict]:
    out = []
    if not RAW_DIR.exists():
        return out
    for f in sorted(RAW_DIR.rglob("*.md")):
        if "ingest" in f.parts or f.name == "README.md":
            continue  # 摄取暂存区 与 目录说明文档，不作为"素材"统计
        text = f.read_text(encoding="utf-8", errors="ignore")
        first_heading = next((ln.strip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), "")
        out.append(
            {
                "path": rel_posix(f, WIKI_ROOT),
                "name": f.stem,
                "bytes": f.stat().st_size,
                "chars": len(text),
                "heading": first_heading[:60],
            }
        )
    return out


def audit() -> dict:
    pages = load_pages()
    entries = load_index_entries()
    raw_files = load_raw_files()

    index_paths = {e["path"] for e in entries}
    page_paths = {p["path"] for p in pages}

    # 标题重复 / 同语言 id 冲突（重复页面或 id 撞车都会干扰检索定位）
    title_map: dict[str, list[str]] = {}
    id_map: dict[tuple[str, str], list[str]] = {}
    for p in pages:
        title = (p["meta"].get("title") or "").strip()
        if title:
            title_map.setdefault(title, []).append(p["path"])
        pid = (p["meta"].get("id") or "").strip()
        lang = (p["meta"].get("lang") or "").strip()
        if pid and lang:
            id_map.setdefault((pid, lang), []).append(p["path"])

    # 入链统计（页面正文链接 + index 链接）
    inbound: dict[str, set] = {p: set() for p in page_paths}
    for p in pages:
        for link in p["links"]:
            if link["resolved"] and link["resolved"] in inbound:
                inbound[link["resolved"]].add(p["path"])
    for e in entries:
        if e["path"] in inbound:
            inbound[e["path"]].add("index.md")

    issues: list[dict] = []
    for p in pages:
        if not p["has_fm"]:
            issues.append({"kind": "missing_frontmatter", "level": "error", "page": p["path"], "detail": "文件无 frontmatter"})
        elif p["missing_fm"]:
            issues.append({"kind": "missing_frontmatter", "level": "error", "page": p["path"], "detail": f"缺少字段 {p['missing_fm']}"})
        fm_id = p["meta"].get("id")
        if fm_id and Path(p["path"]).name.split(".")[0] != fm_id:
            issues.append({"kind": "invalid_id", "level": "warning", "page": p["path"], "detail": f"id={fm_id} 与文件名不一致"})
        if p["body_len"] < 100:
            issues.append({"kind": "empty_page", "level": "warning", "page": p["path"], "detail": f"正文仅 {p['body_len']} 字"})
        for link in p["links"]:
            if link["resolved"] is None:
                issues.append({"kind": "broken_link", "level": "error", "page": p["path"], "detail": f"链接目标不存在：{link['raw']}"})
        if p["path"] not in index_paths:
            issues.append({"kind": "missing_index", "level": "warning", "page": p["path"], "detail": "未登记到 index.md"})
        if not inbound.get(p["path"]):
            issues.append({"kind": "orphan_page", "level": "warning", "page": p["path"], "detail": "无任何入链（页面互链与 index 均未指向它）"})
        # lang_alt 指向的文件必须存在
        alt = p["meta"].get("lang_alt")
        if alt:
            alt_rel = str(alt).strip()
            if alt_rel and alt_rel not in page_paths:
                issues.append({"kind": "bad_lang_alt", "level": "warning", "page": p["path"], "detail": f"lang_alt 指向不存在的页面：{alt_rel}"})
        # 空章节（标题下没有任何内容直到下一个标题）
        file_text = Path(p["file"]).read_text(encoding="utf-8")
        body = FM_RE.sub("", file_text, count=1)
        lines = body.splitlines()
        for i, ln in enumerate(lines):
            if not ln.startswith("## "):
                continue
            nxt = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
            if not any(x.strip() for x in lines[i + 1 : nxt]):
                issues.append({"kind": "empty_section", "level": "info", "page": p["path"], "detail": f"空章节「{ln[3:].strip()}」"})

    for e in entries:
        if e["path"] not in page_paths:
            issues.append({"kind": "index_missing_file", "level": "error", "page": "index.md", "detail": f"索引指向不存在的文件：{e['path']}"})

    for title, paths in title_map.items():
        if len(paths) > 1:
            issues.append({"kind": "duplicate_title", "level": "warning", "page": paths[0], "detail": f"标题「{title}」被 {len(paths)} 个页面使用：{paths}"})
    for (pid, lang), paths in id_map.items():
        if len(paths) > 1:
            issues.append({"kind": "duplicate_id", "level": "error", "page": paths[0], "detail": f"同语言 id 冲突：{pid}（{lang}）→ {paths}"})

    # 审核快照生命周期：待审区应清空（审批通过 → .approved/，驳回 → .rejected/）
    snapshot_counts = {}
    for name in (".pending", ".approved", ".rejected"):
        d = WIKI_ROOT / name
        dirs = sorted(p.name for p in d.iterdir() if p.is_dir()) if d.is_dir() else []
        snapshot_counts[name] = len(dirs)
        if name == ".pending" and dirs:
            issues.append(
                {
                    "kind": "stale_pending_snapshot",
                    "level": "warning",
                    "page": ".pending/",
                    "detail": f"待审区残留 {len(dirs)} 个快照（应已审核并归档到 .approved/ 或 .rejected/）：{dirs[:8]}",
                }
            )

    # 中英配对
    for p in pages:
        lang = p["meta"].get("lang", "")
        if lang not in ("zh-CN", "en-US"):
            continue
        other = p["path"].replace(f".{ 'zh' if lang == 'zh-CN' else 'en'}.md", f".{'en' if lang == 'zh-CN' else 'zh'}.md")
        if other not in page_paths:
            issues.append({"kind": "missing_lang_pair", "level": "warning", "page": p["path"], "detail": f"缺少配对页面 {other}"})

    # RAW 覆盖：三选一即视为"已消化"
    #   a) 页面 frontmatter sources 指向该素材；
    #   b) 页面正文提到该素材路径或文件名；
    #   c) 某页面的 title/id 与该素材标题（或文件名）语义匹配（如 raw/battles/jinshajiang.md「巧渡金沙江」
    #      对应 wiki/battles/jinsha-crossing.zh.md「巧渡金沙江」——两者 path 不同，只能靠标题判定）。
    def norm(s: str) -> str:
        return re.sub(r"[^\w\u4e00-\u9fff]", "", s or "").lower()

    page_keys: list[tuple[str, str]] = []
    for p in pages:
        title = p["meta"].get("title") or ""
        pid = p["meta"].get("id") or ""
        for k in (title, pid.replace("-", "")):
            if len(norm(k)) >= 2:
                page_keys.append((norm(k), p["path"]))

    referenced: set[str] = set()
    covered_by: dict[str, str] = {}
    for p in pages:
        srcs = p["meta"].get("sources") or []
        if isinstance(srcs, str):
            srcs = [srcs]
        for s in srcs:
            referenced.add(str(s).strip())
        body_text = Path(p["file"]).read_text(encoding="utf-8")
        for rf in raw_files:
            if rf["path"] in body_text or rf["name"] in body_text:
                referenced.add(rf["path"])

    def coverage_of(rf: dict) -> str | None:
        # a/b) 路径或文件名被引用
        for r in referenced:
            if rf["path"] == r or rf["path"].endswith(str(r)) or str(r).endswith(rf["path"]):
                return f"ref:{r}"
        if rf["name"] in referenced:
            return f"ref:{rf['name']}"
        # c) 标题语义匹配（用素材标题+文件名做匹配文本）
        hay = norm(f"{rf['heading']}{rf['name']}")
        for key, page in page_keys:
            if key and key in hay:
                return f"title:{page}"
        return None

    undigested = []
    out_of_scope = []
    for rf in raw_files:
        hit = coverage_of(rf)
        if hit:
            covered_by[rf["path"]] = hit
        elif is_out_of_scope(rf["path"]):
            out_of_scope.append(rf)
        else:
            undigested.append(rf)
    undigested.sort(key=lambda x: -x["chars"])
    out_of_scope.sort(key=lambda x: -x["chars"])

    summary = {
        "pages": len(pages),
        "index_entries": len(entries),
        "snapshots": snapshot_counts,
        "by_type": {},
        "by_lang": {},
        "audit_status": {},
        "raw_files": len(raw_files),
        "raw_digested": len(raw_files) - len(undigested) - len(out_of_scope),
        "raw_undigested": len(undigested),
        "raw_out_of_scope": len(out_of_scope),
        "issues": len(issues),
        "issue_kinds": {},
    }
    for p in pages:
        summary["by_type"][p["meta"].get("type", "(无)")] = summary["by_type"].get(p["meta"].get("type", "(无)"), 0) + 1
        summary["by_lang"][p["meta"].get("lang", "(无)")] = summary["by_lang"].get(p["meta"].get("lang", "(无)"), 0) + 1
        st = p["meta"].get("audit_status", "(无)")
        summary["audit_status"][st] = summary["audit_status"].get(st, 0) + 1
    for i in issues:
        summary["issue_kinds"][i["kind"]] = summary["issue_kinds"].get(i["kind"], 0) + 1

    return {
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "wiki_root": str(WIKI_ROOT),
        "summary": summary,
        "issues": issues,
        "undigested_raw": undigested,
        "out_of_scope_raw": out_of_scope,
        "covered_raw": covered_by,
        "pages": [
            {
                "path": p["path"],
                "type": p["meta"].get("type"),
                "lang": p["meta"].get("lang"),
                "audit_status": p["meta"].get("audit_status"),
                "body_len": p["body_len"],
                "inbound": len(inbound.get(p["path"], ())),
                "outbound": len([x for x in p["links"] if x["resolved"]]),
            }
            for p in pages
        ],
    }


def to_markdown(r: dict) -> str:
    s = r["summary"]
    lines = [
        "# 知识库健康检查报告",
        "",
        f"> 生成时间：{r['checked_at']} ｜ 根目录：`{r['wiki_root']}`",
        "",
        "## 一、总览",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        f"| wiki 页面数 | {s['pages']} |",
        f"| 按类型 | {', '.join(f'{k}:{v}' for k, v in s['by_type'].items())} |",
        f"| 按语言 | {', '.join(f'{k}:{v}' for k, v in s['by_lang'].items())} |",
        f"| 审计状态 | {', '.join(f'{k}:{v}' for k, v in s['audit_status'].items())} |",
        f"| raw 素材数 | {s['raw_files']}（已消化 {s['raw_digested']} / 待消化 {s['raw_undigested']} / 范围外 {s.get('raw_out_of_scope', 0)}） |",
        f"| 问题总数 | {s['issues']} |",
        f"| 索引条目 | {s.get('index_entries', '-')}（页面 {s['pages']}） |",
        f"| 审核快照 | 待审 {s.get('snapshots', {}).get('.pending', 0)} ｜ 已归档 {s.get('snapshots', {}).get('.approved', 0)} ｜ 已驳回 {s.get('snapshots', {}).get('.rejected', 0)} |",
        "",
    ]
    if s["issue_kinds"]:
        lines += ["| 问题类型 | 数量 |", "|---|---|"]
        lines += [f"| {k} | {v} |" for k, v in sorted(s["issue_kinds"].items(), key=lambda x: -x[1])]
        lines.append("")

    if r["issues"]:
        lines += ["## 二、问题清单", "", "| 级别 | 类型 | 页面 | 说明 |", "|---|---|---|---|"]
        for i in r["issues"]:
            lines.append(f"| {i['level']} | {i['kind']} | `{i['page']}` | {i['detail']} |")
        lines.append("")

    lines += ["## 三、RAW 未消化素材（按体量排序，摄取的优先队列）", ""]
    if r["undigested_raw"]:
        lines += ["| 素材 | 字数 | 首个标题 |", "|---|---|---|"]
        for rf in r["undigested_raw"]:
            lines.append(f"| `{rf['path']}` | {rf['chars']} | {rf['heading']} |")
    else:
        lines.append("（长征主题素材已全部消化）")
    lines.append("")
    if r.get("out_of_scope_raw"):
        lines += [
            "### 范围外素材（非长征主题，不纳入本知识库）",
            "",
            "> 两类：① 采集器按「党史和文献研究院」栏目整体抓取时混入的其他时期/主题文章；",
            "> ② 学习强国「36 位军事家」中与长征无直接关系的牺牲将领。均保留在 `raw/` 作为素材库，",
            "> 若后续扩展为更宽的党史范围知识库，可再行消化。",
            "",
            "| 素材 | 字数 |",
            "|---|---|",
        ]
        for rf in r["out_of_scope_raw"]:
            lines.append(f"| `{rf['path']}` | {rf['chars']} |")
        lines.append("")

    zero_in = [p for p in r["pages"] if p["inbound"] == 0]
    lines += ["## 四、零入链页面", ""]
    lines.append("、".join(f"`{p['path']}`" for p in zero_in) if zero_in else "（无）")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="知识库健康检查")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--out", help="把 Markdown 报告写入文件")
    args = parser.parse_args(argv)

    result = audit()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        report = to_markdown(result)
        print(report)
        if args.out:
            out = Path(args.out)
            if not out.is_absolute():
                out = BACKEND_DIR / out
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(report, encoding="utf-8")
            print(f"\n[报告已写入] {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
