"""重建知识库索引 ``index.md``：按「类型 × 语言」分区分组，条目摘要取自页面正文首段。

背景：摄取流程早期只是把新条目**追加到 index.md 末尾**，导致所有新页面堆在最后一个分区里，
索引可读性与定位效率下降（问答的定位阶段正是先读 index.md）。
本脚本按页面实际类型/语言重建索引，已存在的条目**保留原有摘要**，不丢失人工润色。

用法：
    cd backend
    .\\.venv\\Scripts\\python.exe scripts\\kb_reindex.py --dry-run
    .\\.venv\\Scripts\\python.exe scripts\\kb_reindex.py --apply
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.knowledge_wiki import WIKI_ROOT  # noqa: E402

WIKI = WIKI_ROOT / "wiki"
INDEX = WIKI_ROOT / "index.md"
ORDER = ["battles", "persons", "events", "concepts", "sources"]
SECTION_NAME = {
    "battles": "Battles (战斗)",
    "persons": "Persons (人物)",
    "events": "Events (事件)",
    "concepts": "Concepts (概念)",
    "sources": "Sources (来源)",
}
SECTION_NAME_EN = {
    "battles": "Battles (en)",
    "persons": "Persons (en)",
    "events": "Events (en)",
    "concepts": "Concepts (en)",
    "sources": "Sources (en)",
}
HEADER = """# 知识库索引

> llm-wiki 模式内容目录。问答定位入口：先在此缩小范围，再钻取页面。
> 更新约定：每次摄取/更新后必须同步本文件对应条目（可按类型分区插入，勿堆到文件末尾）。
> 本文件由 `scripts/kb_reindex.py` 按「类型 × 语言」重建；已有摘要会保留。
"""

FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def page_title(text: str, fallback: str) -> str:
    m = re.search(r"^title:\s*(.+)$", text[:2000], re.M)
    if m and m.group(1).strip():
        return m.group(1).strip().strip("\"'")
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip() if m else fallback


def _clip_sentence(text: str, limit: int = 60) -> str:
    """把一段正文压成**语义完整**的短句（不出现「…」、不断在半句/半词）。

    - 首句不超长 → 直接取首句；
    - 首句超长 → 在次级标点（，；、：）处收尾并补句号；
    - 英文优先按空格断词，并用英文句点收尾（不让英文条目出现中文句号）；
    - 兜底 → 硬截后去掉悬空标点并补句号。
    """
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    ascii_heavy = _is_ascii_heavy(text)
    period = "." if ascii_heavy else "。"
    # 1) 首句（中文 。！？；英文 ". " 或行尾句点）
    m = re.search(r"[。！？]|\.(?=\s|$)", text)
    if m:
        first = text[: m.end()].strip()
        if len(first) <= limit + 2:
            return _normalize_end(first, ascii_heavy)
    # 2) 首句超长 → 次级标点处收尾
    cut = min(len(text), limit)
    for i in range(cut, 0, -1):
        if text[i - 1] in "，；、：,;:":
            return text[:i].rstrip("，；、：,;: ").strip() + period
    # 3) 英文按词边界截断，避免断在半词
    if ascii_heavy and " " in text[:cut]:
        return text[:cut].rsplit(" ", 1)[0].rstrip(",;: ") + "."
    return text[:cut].rstrip("，；、：,;: ").strip() + period


def _is_ascii_heavy(text: str) -> bool:
    """粗略判断是否英文正文（ASCII 占比 > 60%）。"""
    return sum(1 for c in text if ord(c) < 128) > len(text) * 0.6


def _normalize_end(text: str, ascii_heavy: bool) -> str:
    """英文摘要的句末标点归一为 ``.``（避免出现中文句号）。"""
    text = text.strip()
    if not ascii_heavy:
        return text
    text = re.sub(r"[。！？]\s*$", ".", text)
    return text


def _brief_is_complete(brief: str) -> bool:
    """判断已有摘要是否「语句完整」：句末标点结尾，或尾部带 (sources: …) 的人工摘要。"""
    if not brief:
        return False
    # 英文条目却以中文句号结尾 → 视为上一版生成的坏摘要，需要重算
    if _is_ascii_heavy(brief) and re.search(r"[。！？]\s*$", brief):
        return False
    if re.search(r"[。！？.!?]\s*$", brief):
        return True
    return "(sources:" in brief or brief.endswith(")")


_BRIEF_SKIP = ("#", "-", ">", "|", "!", "```", "<", "---")


def page_brief(text: str, limit: int = 60) -> str:
    """从页面正文提炼一句短简介。

    优先「标题与首个二级标题之间的引言」，其次「首个章节内的第一段正文」——
    兼容"只有 ``# 标题`` 直接进 ``## 生平``"的页面（此前这类页面简介为空）。
    """
    body = FM_RE.sub("", text, count=1)
    blocks = body.split("\n## ")
    # 1) 首个二级标题之前的引言段
    for line in blocks[0].splitlines():
        line = line.strip()
        if line and not line.startswith(_BRIEF_SKIP):
            brief = _clip_sentence(re.sub(r"[*_`\[\]]", "", line), limit)
            if brief:
                return brief
    # 2) 回退：首个章节（跳过章节标题行）里的第一段正文
    for block in blocks[1:]:
        lines = block.splitlines()
        for line in lines[1:]:
            line = line.strip()
            if line and not line.startswith(_BRIEF_SKIP):
                brief = _clip_sentence(re.sub(r"[*_`\[\]]", "", line), limit)
                if brief:
                    return brief
    return ""


def load_existing() -> dict[str, str]:
    """现有 index.md 条目 → 摘要（保留人工润色）。"""
    out: dict[str, str] = {}
    if not INDEX.exists():
        return out
    for line in INDEX.read_text(encoding="utf-8").splitlines():
        m = re.match(r"-\s*\[[^\]]+\]\(([^)]+)\)\s*(?:—\s*(.*))?$", line.strip())
        if m:
            out[m.group(1)] = (m.group(2) or "").strip()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="重建 index.md")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)

    existing = load_existing()
    groups: dict[tuple[str, bool], list[str]] = {}
    for f in sorted(WIKI.rglob("*.md")):
        rel = f.relative_to(WIKI_ROOT).as_posix()
        type_name = f.parent.name
        if type_name not in ORDER:
            continue
        is_en = rel.endswith(".en.md")
        text = f.read_text(encoding="utf-8")
        title = page_title(text, f.stem)
        # 人工摘要（语句完整）保留；**缺失、以 … 结尾、或断在半句的条目重新生成**，
        # 保证每条简介都是完整句子。英文条目放宽到 110 字符（60 字符对英文太短）。
        old = existing.get(rel) or ""
        brief = old if _brief_is_complete(old) else (page_brief(text, 110 if is_en else 60) or old)
        if brief.endswith("…"):
            brief = _clip_sentence(brief.rstrip("…"), 110 if is_en else 60)
        groups.setdefault((type_name, is_en), []).append(f"- [{title}]({rel}) — {brief}".rstrip(" —"))

    lines = [HEADER.rstrip(), ""]
    for is_en in (False, True):
        for type_name in ORDER:
            items = groups.get((type_name, is_en))
            if not items:
                continue
            lines.append(f"## {SECTION_NAME_EN[type_name] if is_en else SECTION_NAME[type_name]}")
            lines.append("")
            lines += items
            lines.append("")
    content = "\n".join(lines).rstrip() + "\n"

    old_count = len(existing)
    new_count = sum(len(v) for v in groups.values())
    print(f"条目：原 {old_count} → 新 {new_count}；分区：" +
          ", ".join(f"{('en' if k[1] else 'zh')}-{k[0]}:{len(v)}" for k, v in sorted(groups.items())))
    if args.dry_run:
        print("\n--- 预览前 25 行 ---")
        print("\n".join(content.splitlines()[:25]))
        return 0
    INDEX.write_text(content, encoding="utf-8")
    print(f"[已写入] {INDEX}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
