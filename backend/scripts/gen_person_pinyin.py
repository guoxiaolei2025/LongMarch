"""重新生成前端人物拼音索引（frontend/src/personPinyin.ts）。

P1 自动化项：新增人物页后无需手工改 TS——
- 拼音串自动取自人物页 slug（slug 即标准拼音，如 ``mao-zedong``）；
- 声母缩写（mzd 这类）取 ``knowledge-base/person_initials.json``（人工核对，唯一真源）；
- 生成后若发现"有人物缺声母缩写"，脚本会列出并以非零码退出，提醒补表。

用法（在 backend/ 下）：
    .\\.venv\\Scripts\\python.exe scripts\\gen_person_pinyin.py           # 生成
    .\\.venv\\Scripts\\python.exe scripts\\gen_person_pinyin.py --check   # 只检查（CI 用）
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
WIKI = BACKEND / "knowledge-base" / "wiki" / "persons"
INITIALS_JSON = BACKEND / "knowledge-base" / "person_initials.json"
OUT = BACKEND.parent / "frontend" / "src" / "personPinyin.ts"


def load_initials() -> dict[str, str]:
    if INITIALS_JSON.exists():
        return json.loads(INITIALS_JSON.read_text(encoding="utf-8"))
    return {}


def scan_pages() -> tuple[dict[str, str], dict[str, str]]:
    """返回 (name→slug, zh_name→en_name)。"""
    pairs: dict[str, str] = {}
    zh_to_en: dict[str, str] = {}
    for f in sorted(WIKI.glob("*.zh.md")):
        slug = f.name.replace(".zh.md", "")
        zh = re.search(r"^title:\s*(.+)$", f.read_text(encoding="utf-8")[:2000], re.M)
        en_file = WIKI / f"{slug}.en.md"
        en = re.search(r"^title:\s*(.+)$", en_file.read_text(encoding="utf-8")[:2000], re.M) if en_file.exists() else None
        if zh:
            zname = zh.group(1).strip()
            pairs[zname] = slug
            if en:
                pairs[en.group(1).strip()] = slug
                zh_to_en[zname] = en.group(1).strip()
        # 去括注别名：凯丰（何克全）→ 凯丰
        if zh:
            m = re.match(r"^(.+?)（.+?）$", zh.group(1).strip())
            if m:
                pairs.setdefault(m.group(1), slug)
    return pairs, zh_to_en


def render(pairs: dict[str, str], initials: dict[str, str], zh_to_en: dict[str, str]) -> str:
    merged = dict(initials)
    for zh, code in initials.items():
        en = zh_to_en.get(zh)
        if en:
            merged[en] = code
    lines = [
        "// 人物拼音索引（**由 backend/scripts/gen_person_pinyin.py 自动生成，请勿手改**）",
        "// 拼音串来自知识库人物页 slug；声母缩写来自 backend/knowledge-base/person_initials.json",
        "// 用途：人物专题搜索（拼音全拼 / 声母缩写 / 中英文姓名）与默认拼音排序",
        "",
        "export const PERSON_PINYIN: Record<string, string> = {",
    ]
    for name, slug in sorted(pairs.items()):
        lines.append(f"  {name!r}: {slug!r},")
    lines += ["}", "", "/** 声母缩写（如 毛泽东 → mzd），人工核对，用于缩写检索 */", "export const PERSON_INITIALS: Record<string, string> = {"]
    for name, code in sorted(merged.items()):
        lines.append(f"  {name!r}: {code!r},")
    lines += [
        "}",
        "",
        "/** 拼音全拼（如 mao-zedong）；无索引返回空串 */",
        "export function pinyinOf(name: string | null | undefined): string {",
        "  if (!name) return ''",
        "  return PERSON_PINYIN[name] ?? ''",
        "}",
        "",
        "/** 声母缩写：优先取人工核对表，缺失时按 slug 各段首字母回退 */",
        "export function pinyinInitials(name: string | null | undefined): string {",
        "  if (!name) return ''",
        "  const hit = PERSON_INITIALS[name]",
        "  if (hit) return hit",
        "  return pinyinOf(name).split('-').map((s) => s[0] ?? '').join('')",
        "}",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只校验不写入（缺声母表则非零退出）")
    args = ap.parse_args()

    pairs, zh_to_en = scan_pages()
    initials = load_initials()
    zh_names = {n for n in zh_to_en}
    missing = sorted(n for n in zh_names if n not in initials)

    content = render(pairs, initials, zh_to_en)
    if args.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == content
        print(f"人物 {len(zh_names)} 位；缺声母缩写 {len(missing)} 位；TS 是否最新：{same}")
        if missing:
            print("请补充到 person_initials.json：", "、".join(missing))
        return 0 if (same and not missing) else 1

    if not INITIALS_JSON.exists():
        INITIALS_JSON.write_text(
            json.dumps({n: "" for n in sorted(zh_names)}, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"已初始化 {INITIALS_JSON.name}（共 {len(zh_names)} 位，请补全缩写）")
    OUT.write_text(content, encoding="utf-8")
    print(f"已生成 {OUT.name}：人物 {len(zh_names)} 位；缺声母缩写 {len(missing)} 位")
    if missing:
        print("需补 person_initials.json：", "、".join(missing))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
