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
    - 首句超长 → 优先**向后补齐成完整句**（允许略微超出上限）；
    - 实在补不齐 → 在次级标点（，；、：）处收尾并补句号；
    - 英文按空格断词，句末统一用英文句点。
    """
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return ""
    ascii_heavy = _is_ascii_heavy(text)
    period = "." if ascii_heavy else "。"
    sentence_end = r"\.(?=\s|$)" if ascii_heavy else r"[。！？]"
    # 1) 首句不超长 → 直接用
    m = re.search(sentence_end, text)
    if m:
        first = text[: m.end()].strip()
        if len(first) <= limit + 2:
            return _normalize_end(first, ascii_heavy)
    # 2) 首句超长 → 向后找最近的句末标点，补成完整句（上限 1.6 倍）
    if m:
        nm = re.search(sentence_end, text[m.end():])
        if nm and m.end() + nm.end() <= int(limit * 1.6):
            return _normalize_end(text[: m.end() + nm.end()].strip(), ascii_heavy)
    # 3) 次级标点处收尾（**不用「、」**：它是并列分隔符，切断会得到"决定率红一。"这类残句）
    #    英文要求截断点不小于上限的 60%，否则改按词边界（避免"On October 1, 1935."这种情况）
    cut = min(len(text), limit)
    comma_cut = 0
    for i in range(cut, 0, -1):
        if text[i - 1] in "，；,;":
            comma_cut = i
            break
    if comma_cut and (not ascii_heavy or comma_cut >= limit * 0.6):
        return text[:comma_cut].rstrip("，；,; ").strip() + period
    # 4) 英文按词边界截断，避免断在半词
    if ascii_heavy and " " in text[:cut]:
        return text[:cut].rsplit(" ", 1)[0].rstrip(",;: ") + "."
    if comma_cut:
        return text[:comma_cut].rstrip("，；,; ").strip() + period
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
    """判断已有摘要是否「语句完整且信息量足够」。

    - 句末标点结尾，或尾部带 (sources: …) 的人工摘要；
    - **少于 24 字**（如纯日期"1935年6月."）判为不合格，需要重新生成。
    """
    if not brief:
        return False
    # 英文条目却以中文句号结尾 → 视为上一版生成的坏摘要，需要重算
    if _is_ascii_heavy(brief) and re.search(r"[。！？]\s*$", brief):
        return False
    if len(brief) < 24:
        return False
    if re.search(r"[。！？.!?]\s*$", brief):
        return True
    return "(sources:" in brief or brief.endswith(")")


_BRIEF_SKIP = ("#", "-", ">", "|", "!", "```", "<", "---")


def _brief_candidates(body: str) -> list[str]:
    """按出现顺序收集可作简介的正文段落（跳过标题/列表/引用/表格/代码）。"""
    blocks = body.split("\n## ")
    out: list[str] = []
    for line in blocks[0].splitlines():
        s = line.strip()
        if s and not s.startswith(_BRIEF_SKIP):
            out.append(re.sub(r"[*_`\[\]]", "", s))
    for block in blocks[1:]:
        for line in block.splitlines()[1:]:
            s = line.strip()
            if s and not s.startswith(_BRIEF_SKIP):
                out.append(re.sub(r"[*_`\[\]]", "", s))
    return out


# 优先取"能说清页面主题"的小节：概览 > 经过 > 结果 > 意义 > 生平 > 背景
# （"时间""地点"只有一行事实、"背景"是泛化铺垫，都排到最后）
_PREFERRED_SECTIONS = (
    "概览", "Overview",
    "经过", "Course", "Battle Process",
    "结果", "Outcome",
    "意义", "Significance", "Historical Significance",
    "生平", "Life",
    "背景", "Background",
)


def _section_candidates(body: str) -> list[tuple[str, list[str]]]:
    """返回 [(小节标题, 段落列表)]；首个二级标题之前的引言归入标题 ""。"""
    blocks = body.split("\n## ")
    sections: list[tuple[str, list[str]]] = []
    intro = [
        re.sub(r"[*_`\[\]]", "", line.strip())
        for line in blocks[0].splitlines()
        if line.strip() and not line.strip().startswith(_BRIEF_SKIP)
    ]
    if intro:
        sections.append(("", intro))
    for block in blocks[1:]:
        lines = block.splitlines()
        if not lines:
            continue
        heading = lines[0].strip()
        paras = [
            re.sub(r"[*_`\[\]]", "", line.strip())
            for line in lines[1:]
            if line.strip() and not line.strip().startswith(_BRIEF_SKIP)
        ]
        sections.append((heading, paras))
    return sections


def _brief_from_paragraph(para: str, limit: int) -> str:
    """从一段正文取简介：以完整句为单位拼接，尽量凑到 40 字但不超过 limit。"""
    text = re.sub(r"\s+", " ", para).strip()
    if not text:
        return ""
    ascii_heavy = _is_ascii_heavy(text)
    pattern = r"[^.!?]*(?:[.!?]|$)" if ascii_heavy else r"[^。！？]*(?:[。！？]|$)"
    sentences = [s.strip() for s in re.findall(pattern, text) if s.strip()]
    if not sentences:
        return _clip_sentence(text, limit)
    out = ""
    for sent in sentences:
        trial = (out + (" " if ascii_heavy and out else "") + sent) if out else sent
        if out and len(trial) > limit:
            break
        out = trial
        if len(out) >= 40:
            break
    # 单句段落：偏长但完整（limit+2 < len ≤ 90）整句保留；过短返回空串交给下一段；
    # 单句但过长（如 400 字符、无标点的整段）→ 交给裁剪
    if len(sentences) == 1:
        if limit + 2 < len(out) <= 90:
            return _normalize_end(out, ascii_heavy) if ascii_heavy else out
        if len(out) < 24:
            return ""
        return _clip_sentence(out, limit)
    # 首句过短（如"红二、红六军团会师后的第一个大胜仗。"）→ 续接第二句；
    # 若续接出来的只是"10月24日。"这类日期残片，则改用第二句整句作简介。
    if len(out) < 24:
        remaining = max(24, limit - len(out))
        tail = _clip_sentence(sentences[1], remaining)
        date_only = bool(re.fullmatch(r"[\d\s年月日号，、.．\-—～~至]+", (tail or "").strip()))
        if len(tail) < 20 or date_only:
            return _clip_sentence(sentences[1], limit)
        merged = (out + (" " if ascii_heavy else "") + tail).strip()
        if len(merged) <= limit + 12:
            return merged
        return _clip_sentence(sentences[1], limit)
    return out if len(out) <= limit + 2 else _clip_sentence(out, limit)


def page_brief(text: str, limit: int = 60) -> str:
    """从页面正文提炼一句短简介（保证是完整句子且信息量足够）。

    取值顺序：**实质小节**（概览 → 经过 → 结果 → 意义 → 生平 → 背景）→ 其它。
    事件页的「时间」「地点」小节只有一行事实，直接跳过；同一段落内按完整句拼接，
    避免出现"1935年6月."、"1935年9月9日，四川松潘巴西。"这类纯时间/地点简介。
    """
    body = FM_RE.sub("", text, count=1)
    sections = _section_candidates(body)

    def first_usable(paras: list[str]) -> str:
        for para in paras:
            brief = _brief_from_paragraph(para, limit)
            if len(brief) >= 18:
                return brief
        return ""

    # 1) 按「优先级顺序」取实质小节（注意：不是文档顺序——事件页的"背景"排在"经过"之前）
    for pref in _PREFERRED_SECTIONS:
        for heading, paras in sections:
            if heading == pref:
                brief = first_usable(paras)
                if brief:
                    return brief
    # 2) 其次引言 + 任意小节（合并过短段落，避免纯日期/纯地点）
    candidates = _brief_candidates(body)
    if not candidates:
        return ""
    brief = _clip_sentence(candidates[0], limit)
    if len(brief) < 24:
        for nxt in candidates[1:]:
            sep = ", " if _is_ascii_heavy(brief) else "，"
            merged = _clip_sentence(brief.rstrip("。.") + sep + nxt, limit)
            if len(merged) > len(brief) + 6:
                brief = merged
                break
    return brief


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
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="按当前规则重算所有自动摘要（保留带 (sources:) 的人工摘要）",
    )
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
        # 人工摘要（语句完整）保留；**缺失、以 … 结尾、断在半句或信息量不足的条目重新生成**。
        # --refresh：除人工摘要（含 "(sources:"）外一律按新规则重算。
        # 英文条目放宽到 110 字符（60 字符对英文太短）。
        old = existing.get(rel) or ""
        manual = "(sources:" in old
        keep = manual if args.refresh else _brief_is_complete(old)
        brief = old if keep else (page_brief(text, 110 if is_en else 60) or old)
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
