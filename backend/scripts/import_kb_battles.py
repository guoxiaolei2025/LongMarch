"""把知识库战例页导入数据库（非路线战例 + 人物关联）。

背景（P1-7）：``long_march_battle.node_id`` 原本 NOT NULL + UNIQUE，导致红二/红四/红二十五军等
不在中央红军路线图上的战例无法入库，人物"参与战役"只能覆盖 7 条路线战斗。
V4 迁移把 ``node_id`` 改为可空并增加 ``battle_name_zh/en``，本脚本据此：

1. 扫描 ``wiki/battles/*.zh.md``；
2. 若该战例名与某个路线战斗点位同名 → 跳过（路线战斗已有 battle 行，由后台维护）；
3. 否则创建**非路线战例**（node_id=NULL，名称取自页面 title），并按语言写入
   ``long_march_battle_lang``（概览/过程/意义三段）；
4. 解析页面 ``## 关联人物`` 中的 ``../persons/<slug>.zh.md`` 链接，写入
   ``long_march_person_battle_rel``（幂等）。

用法（在 backend/ 下）：
    .\\.venv\\Scripts\\python.exe scripts\\import_kb_battles.py --dry-run
    .\\.venv\\Scripts\\python.exe scripts\\import_kb_battles.py
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.battle import LongMarchBattle, LongMarchBattleLang  # noqa: E402
from app.models.node import LongMarchNode, LongMarchNodeLang  # noqa: E402
from app.models.person import (  # noqa: E402
    LongMarchPerson,
    LongMarchPersonBattleRel,
    LongMarchPersonLang,
)

BACKEND = Path(__file__).resolve().parent.parent
WIKI = BACKEND / "knowledge-base" / "wiki" / "battles"
PERSON_WIKI = BACKEND / "knowledge-base" / "wiki" / "persons"

# 中文小节 → battle_lang 字段
ZH_SECTIONS = {
    "story_summary": "概览",
    "battle_process": "战斗过程",
    "battle_significance": "历史意义",
}
EN_SECTIONS = {
    "story_summary": "Overview",
    "battle_process": "Battle Process",
    "battle_significance": "Historical Significance",
}
RELATED_HEADINGS = ("关联人物", "Related Persons")


def read_page(path: Path) -> tuple[str, str, dict[str, str]]:
    """返回 (title, body, {小节名: 内容})。"""
    text = path.read_text(encoding="utf-8")
    title = ""
    m = re.search(r"^title:\s*(.+)$", text[:2000], re.M)
    if m:
        title = m.group(1).strip()
    body = re.sub(r"^---\n.*?\n---\n", "", text, count=1, flags=re.S)
    sections: dict[str, str] = {}
    current = None
    buf: list[str] = []
    for line in body.splitlines():
        if line.startswith("## "):
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = line[3:].strip()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return title, body, sections


def extract_person_slugs(sections: dict[str, str]) -> list[str]:
    slugs: list[str] = []
    for heading in RELATED_HEADINGS:
        content = sections.get(heading) or ""
        for m in re.finditer(r"\.\./persons/([a-z0-9-]+)\.(?:zh|en)\.md", content):
            if m.group(1) not in slugs:
                slugs.append(m.group(1))
    return slugs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    db = SessionLocal()
    created, skipped, relations, missing_persons = [], [], 0, set()
    try:
        # 人物：知识库 slug → 页面 title → 数据库 person_id（人物主键是自增整数，非 slug）
        slug_to_name: dict[str, str] = {}
        for f in PERSON_WIKI.glob("*.zh.md"):
            m = re.search(r"^title:\s*(.+)$", f.read_text(encoding="utf-8")[:2000], re.M)
            if m:
                slug_to_name[f.name.replace(".zh.md", "")] = m.group(1).strip()
        name_to_person: dict[str, int] = {}
        for pid, lang_code, name in db.execute(
            select(LongMarchPersonLang.person_id, LongMarchPersonLang.lang_code, LongMarchPersonLang.person_name)
        ).all():
            if lang_code == "zh-CN" or name not in name_to_person:
                name_to_person.setdefault(name.strip(), pid)

        # 路线战斗：点位名（zh/en）→ battle
        route_names: dict[str, LongMarchBattle] = {}
        for battle in db.execute(
            select(LongMarchBattle).where(
                LongMarchBattle.node_id.isnot(None), LongMarchBattle.is_deleted == 0
            )
        ).scalars():
            for nl in db.execute(
                select(LongMarchNodeLang).where(LongMarchNodeLang.node_id == battle.node_id)
            ).scalars():
                if nl.node_name:
                    route_names[nl.node_name.strip()] = battle

        existing_names: dict[str, LongMarchBattle] = {
            b.battle_name_zh: b
            for b in db.execute(
                select(LongMarchBattle).where(LongMarchBattle.is_deleted == 0)
            ).scalars()
            if b.battle_name_zh
        }

        for zh_page in sorted(WIKI.glob("*.zh.md")):
            slug = zh_page.name.replace(".zh.md", "")
            title, _body, zh_sections = read_page(zh_page)
            if not title:
                print(f"  ! 跳过（无 title）：{slug}")
                continue

            en_page = WIKI / f"{slug}.en.md"
            en_title, _, en_sections = read_page(en_page) if en_page.exists() else ("", None, {})

            battle = route_names.get(title) or existing_names.get(title)
            if battle is not None:
                skipped.append(f"{title}（已存在 battle_id={battle.id}）")
            else:
                if not args.dry_run:
                    battle = LongMarchBattle(
                        node_id=None,
                        battle_name_zh=title,
                        battle_name_en=en_title or None,
                        enable=1,
                        is_deleted=0,
                    )
                    db.add(battle)
                    db.flush()
                    for lang_code, sections, mapping in (
                        ("zh-CN", zh_sections, ZH_SECTIONS),
                        ("en-US", en_sections, EN_SECTIONS),
                    ):
                        if not sections:
                            continue
                        db.add(
                            LongMarchBattleLang(
                                battle_id=battle.id,
                                lang_code=lang_code,
                                story_summary=sections.get(mapping["story_summary"], "") or "",
                                battle_process=sections.get(mapping["battle_process"], "") or "",
                                battle_significance=sections.get(mapping["battle_significance"], "") or "",
                                is_deleted=0,
                            )
                        )
                    db.flush()
                created.append(f"{title}（node_id=NULL）")

            # 人物关联（在 dry-run 下也统计，便于预演）
            for person_slug in extract_person_slugs(zh_sections):
                person_name = slug_to_name.get(person_slug)
                person_id = name_to_person.get(person_name) if person_name else None
                if person_id is None:
                    missing_persons.add(person_slug)
                    continue
                if args.dry_run:
                    relations += 1
                    continue
                exists = db.execute(
                    select(LongMarchPersonBattleRel).where(
                        LongMarchPersonBattleRel.person_id == person_id,
                        LongMarchPersonBattleRel.battle_id == battle.id,
                    )
                ).scalar_one_or_none()
                if exists is None:
                    db.add(
                        LongMarchPersonBattleRel(
                            person_id=person_id, battle_id=battle.id, is_deleted=0
                        )
                    )
                    relations += 1

        if not args.dry_run:
            db.commit()
    finally:
        db.close()

    print(f"{'[dry-run] ' if args.dry_run else ''}新增非路线战例 {len(created)} 个：")
    for c in created:
        print("  +", c)
    print(f"跳过（已有 battle 行）{len(skipped)} 个")
    print(f"新增人物-战役关联 {relations} 条")
    if missing_persons:
        print("知识库里引用了但数据库没有的人物：", "、".join(sorted(missing_persons)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
