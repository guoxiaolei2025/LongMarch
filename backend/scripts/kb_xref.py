"""知识库关联引用治理：链接必须有正文支撑，并据此补全「战役 → 关联人物」反向链接。

两类问题：
  1) **无支撑链接**：摄取生成的人物页在「参与战役」里罗列了与本页正文无关的战役
     （LLM 倾向给每位人物套上同一串战役）。判定规则：链接的战役标题（或去掉
     「战役/战斗/大捷」后缀的关键词）必须在该页正文（不含该章节本身）中出现过。
  2) **零入链（孤儿）**：战役页不反向指回人物页。本脚本只依据**有支撑**的人物页
     声明来补反向链接，不推断、不编造参与关系。

用法：
    cd backend
    .\\.venv\\Scripts\\python.exe scripts\\kb_xref.py --audit     # 只报告
    .\\.venv\\Scripts\\python.exe scripts\\kb_xref.py --apply     # 剪除无支撑链接 + 补反向链接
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
PERSONS = WIKI / "persons"
BATTLES = WIKI / "battles"
SECTION_ZH = "关联人物"
SECTION_EN = "Related Persons"
BATTLE_SECTIONS = ("参与战役", "Battles Participated In", "Battles", "Battles Participated in")
SUFFIXES = ("战役", "战斗", "大捷", "会师")
LINK_LINE_RE = re.compile(r"^-\s*\[([^\]]*)\]\(([^)\s]+)\)\s*(.*)$")   # 允许行尾附注，如「（强渡大渡河）」
REF_HEADINGS = ("## 参考文献", "## References")


def split_section(text: str, titles: tuple[str, ...]) -> tuple[str, list[str], dict]:
    """拆分页面：返回 (该章节前的正文, 该章节的行, 标题行位置信息)。"""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.lstrip("#").strip() and ln.startswith("## ") and ln[3:].strip() in titles), None)
    if start is None:
        return text, [], {}
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    body = "\n".join(lines[:start] + lines[end:])
    return body, lines[start:end], {"start": start, "end": end, "lines": lines}


def title_of(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^title:\s*(.+)$", text[:2000], re.M)
    if m and m.group(1).strip():
        return m.group(1).strip().strip("\"'")
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip() if m else path.stem


def supported(body: str, title: str) -> bool:
    """正文里是否提到该战役（标题或去掉后缀的关键词）。"""
    for cand in (title, *(title.replace(s, "") for s in SUFFIXES)):
        cand = cand.strip()
        if len(cand) >= 2 and cand in body:
            return True
    return False


def ensure_section(text: str, title: str, links: list[tuple[str, str]]) -> tuple[str, int]:
    if not links:
        return text, 0
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip() == f"## {title}"), None)
    if start is None:
        insert_at = next((i for i, ln in enumerate(lines) if ln.strip() in REF_HEADINGS), len(lines))
        lines[insert_at:insert_at] = [f"## {title}", ""] + [f"- [{t}]({u})" for t, u in links] + [""]
        return "\n".join(lines).rstrip() + "\n", len(links)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    existing = "\n".join(lines[start:end])
    added, at = 0, end
    for t, u in links:
        if u not in existing:
            lines.insert(at, f"- [{t}]({u})")
            at += 1
            added += 1
    return "\n".join(lines).rstrip() + "\n", added


def dedupe_link_lines(section_lines: list[str]) -> tuple[list[str], int]:
    """同一章节内指向同一目标的多余链接行：保留首次出现，并把重复行里的括号附注并入。"""
    seen: dict[str, int] = {}
    out: list[str] = []
    removed = 0
    for ln in section_lines:
        m = LINK_LINE_RE.match(ln.strip())
        if not m:
            out.append(ln)
            continue
        target = m.group(2)
        if target in seen:
            extra = [m.group(3)] if m.group(3) else re.findall(r"（[^）]*）|\([^)]*\)", ln)
            if extra:
                idx = seen[target]
                merged = out[idx].rstrip()
                for e in extra:
                    if e and e not in merged:
                        merged += " " + e
                out[idx] = merged
            removed += 1
            continue
        seen[target] = len(out)
        out.append(ln)
    return out, removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="关联引用治理（剪除无支撑链接 + 可选补反向链接）")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--audit", action="store_true", help="只报告，不改文件")
    group.add_argument("--apply", action="store_true", help="写入变更")
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="同时补「战役 → 关联人物」反向链接（默认关闭：LLM 生成的人物页对战役参与表述偏宽泛，"
        "机械反推易造出弱关联；建议人工确认后再开）",
    )
    args = parser.parse_args(argv)

    zh_map: dict[str, list[tuple[str, str]]] = {}
    en_map: dict[str, list[tuple[str, str]]] = {}
    kept_stems: dict[str, list[str]] = {}   # 人物 zh 文件名 → 保留下来的战役 zh 文件名
    pruned_total = 0

    for person_zh in sorted(PERSONS.glob("*.zh.md")):
        person_en = person_zh.with_name(person_zh.name.replace(".zh.md", ".en.md"))
        text = person_zh.read_text(encoding="utf-8")
        body, sec_lines, info = split_section(text, BATTLE_SECTIONS)
        if not info:
            continue
        kept, dropped = [], []
        for ln in sec_lines:
            m = LINK_LINE_RE.match(ln.strip())
            if not m:
                kept.append(ln)
                continue
            label, target = m.group(1), m.group(2)
            battle = (person_zh.parent / target).resolve()
            if battle.exists() and supported(body, title_of(battle)):
                kept.append(ln)
            else:
                dropped.append(label)
        if dropped:
            pruned_total += len(dropped)
            print(f"[剪除] {person_zh.name}：{', '.join(dropped)}（正文无对应叙述）")
            if args.apply:
                lines = info["lines"][: info["start"]] + kept + info["lines"][info["end"]:]
                person_zh.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        kept_stems[person_zh.name] = [
            Path(u).name
            for u in re.findall(r"\]\(([^)\s]+)\)", "\n".join(kept))   # 允许行内附带说明，如「（强渡大渡河）」
            if u.startswith("../battles/")                              # 只关心战役链接
        ]

        # 收集有支撑的关联，供反向链接使用
        p_title_zh = title_of(person_zh)
        p_title_en = title_of(person_en) if person_en.exists() else p_title_zh
        for ln in kept:
            m = LINK_LINE_RE.match(ln.strip())
            if not m:
                continue
            battle = (person_zh.parent / m.group(2)).resolve()
            if not battle.exists():
                continue
            zh_map.setdefault(battle.name, []).append((p_title_zh, f"../persons/{person_zh.name}"))
            if person_en.exists():
                en_map.setdefault(battle.name, []).append((p_title_en, f"../persons/{person_en.name}"))

    # 英文页跟随中文页的剪除结果：**只**移除英文页中"中文页已不再保留"的战役链接行，
    # 保留其它一切内容（叙述行、事件/人物链接），避免误删（早期版本曾整段重写导致清空）
    for person_en in sorted(PERSONS.glob("*.en.md")):
        zh_name = person_en.name.replace(".en.md", ".zh.md")
        stems = kept_stems.get(zh_name)
        if stems is None:
            continue
        keep_zh = {s.replace(".zh.md", ".en.md") for s in stems}
        text = person_en.read_text(encoding="utf-8")
        _, sec_lines, info = split_section(text, BATTLE_SECTIONS)
        if not info:
            continue
        out, removed = [], 0
        for ln in sec_lines:
            m = LINK_LINE_RE.match(ln.strip())
            if m and m.group(2).startswith("../battles/") and Path(m.group(2)).name not in keep_zh:
                removed += 1
                continue
            out.append(ln)
        if removed:
            print(f"[跟随·en] {person_en.name}：移除 {removed} 条中文页已剪除的战役链接")
            if args.apply:
                lines = info["lines"][: info["start"]] + out + info["lines"][info["end"]:]
                person_en.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    # 清理：剪除后若「参与战役 / Battles Participated In」章节已无任何内容，则连标题一并移除
    for p in sorted(PERSONS.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        lines = text.splitlines()
        start = next(
            (i for i, ln in enumerate(lines) if ln.startswith("## ") and ln[3:].strip() in BATTLE_SECTIONS),
            None,
        )
        if start is None:
            continue
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        if any(ln.strip() for ln in lines[start + 1 : end]):
            continue
        print(f"[清理] {p.name}：移除空章节「{lines[start][3:].strip()}」")
        if args.apply:
            kept = lines[:start] + lines[end:]
            p.write_text("\n".join(kept).rstrip() + "\n", encoding="utf-8")

    # 章节内重复链接去重（中英都做，保持两侧一致）
    for p in sorted(PERSONS.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        _, sec_lines, info = split_section(text, BATTLE_SECTIONS)
        if not info:
            continue
        deduped, removed = dedupe_link_lines(sec_lines)
        if removed:
            print(f"[去重] {p.name}：移除 {removed} 条重复链接行")
            if args.apply:
                lines = info["lines"][: info["start"]] + deduped + info["lines"][info["end"]:]
                p.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    print(f"\n共剪除 {pruned_total} 条无正文支撑的关联链接" + ("" if args.apply else "（仅预览，未写入）"))
    added_total = 0
    if not args.reverse:
        print("反向链接已跳过（如需补「战役 → 关联人物」，加 --reverse）")
        return 0
    for name, persons in sorted(zh_map.items()):
        for suffix, section, mapping in ((".zh.md", SECTION_ZH, persons), (".en.md", SECTION_EN, en_map.get(name, []))):
            path = BATTLES / name.replace(".zh.md", suffix)
            if not path.exists() or not mapping:
                continue
            new_text, added = ensure_section(path.read_text(encoding="utf-8"), section, mapping)
            if added:
                added_total += added
                print(f"{'[写入]' if args.apply else '[预览]'} {path.name} → 关联人物 +{added}：{', '.join(t for t, _ in mapping)}")
                if args.apply:
                    path.write_text(new_text, encoding="utf-8")
    print(f"\n共补给「战役 → 关联人物」{added_total} 条链接" + ("" if args.apply else "（仅预览，未写入）"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
