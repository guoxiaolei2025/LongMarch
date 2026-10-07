# -*- coding: utf-8 -*-
"""知识库人物页 → long_march_person / long_march_person_lang / long_march_person_battle_rel 导入脚本。

数据来源：backend/knowledge-base/wiki/persons/<slug>.zh.md 与 <slug>.en.md
字段映射：
    person_name        ← frontmatter title
    life_brief         ← 「生平」/ Biography / Life 小节
    march_story        ← 「长征事迹」/ Long March Deeds / Role in the Long March 小节
    history_evaluation ← 「历史评价」/ Historical Evaluation / Historical Assessment 小节
    duty / troop       ← LONG_MARCH_ROLE 表（逐条来自页面正文明确表述，见该表注释）
    avatar_url         ← backend/static/uploads/persons/<slug>.jpg 存在时才写入
    birth_date / native_place ← 人物页无结构化生卒/籍贯字段，一律留 NULL（不臆造）；
                                知识库正文里的年份/籍贯保留在 life_brief 原文中
    battle rel         ← 「参与战役」小节中 ../battles/<slug>.zh.md 链接解析后映射到
                         long_march_battle.id（与 long_march_node 1:1）

幂等策略：
    - 以长 march_person_lang.person_name（zh-CN）与长 march_person_lang.person_name（en-US）
      对应 person 去重；已存在的人物跳过 person / person_lang 的插入（绝不改已有行）。
    - battle rel 按 (person_id, battle_id) 唯一约束跳过已存在行，只做「补充」。

用法：
    cd backend
    .venv\\Scripts\\python.exe scripts\\import_kb_persons.py --dry-run
    .venv\\Scripts\\python.exe scripts\\import_kb_persons.py
    .venv\\Scripts\\python.exe scripts\\import_kb_persons.py --only he-long
"""

from __future__ import annotations

import argparse
import os
import re
import sys

try:  # Windows 控制台中文输出
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:  # pragma: no cover
    pass

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.battle import LongMarchBattle  # noqa: E402
from app.models.node import LongMarchNode, LongMarchNodeLang  # noqa: E402
from app.models.person import (  # noqa: E402
    LongMarchPerson,
    LongMarchPersonBattleRel,
    LongMarchPersonLang,
)

PERSONS_DIR = os.path.join(BACKEND_DIR, "knowledge-base", "wiki", "persons")
BATTLES_DIR = os.path.join(BACKEND_DIR, "knowledge-base", "wiki", "battles")
AVATAR_DIR = os.path.join(BACKEND_DIR, "static", "uploads", "persons")

LANGS = ("zh-CN", "en-US")

# 小节标题 → 目标字段（zh-CN / en-US 标题变体，均为知识库中实际出现的写法）
SECTION_ALIASES = {
    "life_brief": ("生平", "Biography", "Life"),
    "march_story": ("长征事迹", "Long March Deeds", "Role in the Long March"),
    "history_evaluation": ("历史评价", "Historical Evaluation", "Historical Assessment"),
}
BATTLE_SECTIONS = ("参与战役", "Battles Participated In", "Campaigns Participated In")

# 知识库人物页中的长征时期职务/部队。
# 每项都取自对应页面正文的明确表述（含「任…」句式或职务直接陈述），不做推断补写；
# 页面未明确写出的字段保持 None（写库为 NULL），避免编造。
LONG_MARCH_ROLE: dict[str, dict[str, str | None]] = {
    "chen-geng":     {"duty": "干部团团长", "troop": "军委纵队"},
    "chen-yi":       {"duty": "中共中央分局委员、中央政府办事处主任", "troop": None},
    "chen-yun":      {"duty": "红五军团中央代表", "troop": "红五军团"},
    "deng-xiaoping": {"duty": "中共中央秘书长", "troop": None},
    "fang-zhimin":   {"duty": "红十军团军政委员会主席", "troop": None},
    "he-long":       {"duty": "红二方面军总指挥", "troop": "红二方面军"},
    "huang-kecheng": {"duty": "红三军团第四师政治委员", "troop": "红三军团"},
    "li-xiannian":   {"duty": "红四方面军第三十军政治委员", "troop": "红四方面军"},
    "lin-biao":      {"duty": "红一军团军团长", "troop": "红一军团"},
    "liu-bocheng":   {"duty": "红军总参谋长", "troop": "红军总司令部"},
    "liu-shaoqi":    {"duty": "红三军团政治部主任", "troop": None},
    "liu-zhidan":    {"duty": "红十五军团副军团长兼参谋长", "troop": None},
    "luo-binghui":   {"duty": "红九军团军团长", "troop": "红九军团"},
    "luo-ronghuan":  {"duty": "红三军团代理政治部主任", "troop": "红三军团"},
    "luo-ruiqing":   {"duty": "红军先遣队参谋长", "troop": None},
    "mao-zedong":    {"duty": "中央政治局常委、三人军事指挥小组成员", "troop": "中央红军"},
    "nie-rongzhen":  {"duty": "红一军团政治委员", "troop": "红一军团"},
    "peng-dehuai":   {"duty": "红三军团军团长", "troop": "红三军团"},
    "peng-xuefeng":  {"duty": "红三军团第五师师长", "troop": "红三军团"},
    "ren-bishi":     {"duty": "红二方面军政治委员", "troop": "红二方面军"},
    "tan-zheng":     {"duty": "红一军团政治部组织部部长", "troop": "红一军团"},
    "wang-jiaxiang": {"duty": "红军总政治部主任", "troop": "军委纵队"},
    "wang-shusheng": {"duty": "红四方面军副总指挥", "troop": "红四方面军"},
    "xiao-jinguang": {"duty": "红二十九军军长", "troop": None},
    "xu-haidong":    {"duty": "红二十五军军长", "troop": None},
    "xu-xiangqian":  {"duty": "红军前敌总指挥部总指挥", "troop": "红四方面军"},
    "yang-shangkun": {"duty": "红三军团政治委员", "troop": "红三军团"},
    "ye-jianying":   {"duty": "中革军委第一野战纵队司令员", "troop": "军委纵队"},
    "zhang-wentian": {"duty": "中共中央总负责人", "troop": "军委纵队"},
    "zhang-yunyi":   {"duty": "中央军委副参谋长兼作战局局长", "troop": None},
    "zhou-enlai":    {"duty": "中革军委副主席", "troop": "军委纵队"},
    "zhu-de":        {"duty": "中革军委主席、红军总司令", "troop": "红军总司令部"},
    "zuo-quan":      {"duty": "红一军团参谋长", "troop": "红一军团"},
}

# 战斗页 slug → 数据库 long_march_battle.id。
# 表中节点名以 long_march_node_lang 为准；wuqizhen-battle 等无对应战斗节点的
# 知识库页面在解析阶段会被记入 unmapped，不写库。
BATTLE_SLUG_TO_NAME = {
    "xiangjiang-battle": ("湘江战役", "Battle of the Xiang River"),
    "wujiang-battle": ("强渡乌江", "Forcing the Wujiang River"),
    "chishui-crossing": ("四渡赤水", "Crossing the Chishui River Four Times"),
    "loushanguan-battle": ("娄山关战斗", "Battle of Loushanguan"),
    "jinsha-crossing": ("巧渡金沙江", "Crossing the Jinsha River"),
    "luding-bridge": ("飞夺泸定桥", "Capture of Luding Bridge"),
    "lazikou-battle": ("激战腊子口", "Battle of Lazikou"),
    "wuqizhen-battle": ("吴起镇会师与“切尾巴”战役", "The Joining of Forces at Wuqi Town"),
}


# --------------------------------------------------------------------------- #
# 解析
# --------------------------------------------------------------------------- #
def read_text(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    block = text.split("---", 2)[1]
    out: dict[str, str] = {}
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_]+):\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def split_sections(text: str) -> dict[str, str]:
    """按 `## 标题` 切分正文小节。"""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m.group(1)
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items()}


def pick_section(sections: dict[str, str], aliases: tuple[str, ...]) -> str:
    for name in aliases:
        value = sections.get(name)
        if value:
            return value
    return ""


def strip_markdown_links(text: str) -> str:
    """把 markdown 链接降级为纯文本，保留正文可读性。"""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.strip()


def parse_battle_slugs(sections: dict[str, str], lang_suffix: str) -> list[str]:
    """解析「参与战役」小节里的 ../battles/<slug>.<lang>.md 链接，按出现顺序去重。"""
    body = ""
    for name in BATTLE_SECTIONS:
        if sections.get(name):
            body = sections[name]
            break
    found = re.findall(r"\.\./battles/([a-z0-9\-]+)\." + re.escape(lang_suffix) + r"\.md", body)
    seen: list[str] = []
    for slug in found:
        if slug not in seen:
            seen.append(slug)
    return seen


def load_person_page(slug: str, lang_code: str) -> dict | None:
    suffix = "zh" if lang_code == "zh-CN" else "en"
    path = os.path.join(PERSONS_DIR, f"{slug}.{suffix}.md")
    if not os.path.exists(path):
        return None
    text = read_text(path)
    sections = split_sections(text)
    fm = parse_frontmatter(text)
    title = fm.get("title") or slug
    avatar_rel = f"/static/uploads/persons/{slug}.jpg"
    avatar_url = avatar_rel if os.path.exists(os.path.join(AVATAR_DIR, f"{slug}.jpg")) else None
    return {
        "slug": slug,
        "lang_code": lang_code,
        "person_name": title,
        "life_brief": strip_markdown_links(pick_section(sections, SECTION_ALIASES["life_brief"])),
        "march_story": strip_markdown_links(pick_section(sections, SECTION_ALIASES["march_story"])),
        "history_evaluation": strip_markdown_links(
            pick_section(sections, SECTION_ALIASES["history_evaluation"])
        ),
        "avatar_url": avatar_url,
        "battle_slugs": parse_battle_slugs(sections, suffix),
        "sections_present": tuple(sections.keys()),
    }


def discover_slugs(only: str | None) -> list[str]:
    slugs = []
    for name in sorted(os.listdir(PERSONS_DIR)):
        if name.endswith(".zh.md"):
            slugs.append(name[: -len(".zh.md")])
    if only:
        if only not in slugs:
            raise SystemExit(f"[error] 知识库中没有人物页：{only}")
        return [only]
    return slugs


# --------------------------------------------------------------------------- #
# 数据库
# --------------------------------------------------------------------------- #
def load_battle_index(db) -> dict[str, dict]:
    """战斗节点名（zh/en）→ {battle_id, node_id}。"""
    rows = db.execute(
        select(
            LongMarchBattle.id,
            LongMarchBattle.node_id,
            LongMarchNodeLang.lang_code,
            LongMarchNodeLang.node_name,
        )
        .join(LongMarchNode, LongMarchNode.id == LongMarchBattle.node_id)
        .join(LongMarchNodeLang, LongMarchNodeLang.node_id == LongMarchNode.id)
        .where(
            LongMarchBattle.is_deleted == 0,
            LongMarchNode.is_deleted == 0,
            LongMarchNodeLang.is_deleted == 0,
        )
    ).all()
    index: dict[str, dict] = {}
    for battle_id, node_id, _lang, node_name in rows:
        if node_name:
            index[node_name.strip()] = {"battle_id": battle_id, "node_id": node_id}
    return index


def load_existing_persons(db) -> tuple[dict[str, int], dict[int, set[str]]]:
    """返回 {人物名: person_id} 与 {person_id: {已有 lang_code}}。"""
    rows = db.execute(
        select(
            LongMarchPersonLang.person_id,
            LongMarchPersonLang.lang_code,
            LongMarchPersonLang.person_name,
        ).where(LongMarchPersonLang.is_deleted == 0)
    ).all()
    name_to_id: dict[str, int] = {}
    id_to_langs: dict[int, set[str]] = {}
    for person_id, lang_code, name in rows:
        if name:
            # 同名多 id 时保留最早一条，避免误配
            name_to_id.setdefault(name.strip(), person_id)
        id_to_langs.setdefault(person_id, set()).add(lang_code)
    return name_to_id, id_to_langs


def load_existing_rels(db) -> set[tuple[int, int]]:
    rows = db.execute(
        select(LongMarchPersonBattleRel.person_id, LongMarchPersonBattleRel.battle_id).where(
            LongMarchPersonBattleRel.is_deleted == 0
        )
    ).all()
    return {(pid, bid) for pid, bid in rows}


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def main() -> int:
    parser = argparse.ArgumentParser(description="知识库人物页导入 long_march_person 相关表")
    parser.add_argument("--dry-run", action="store_true", help="只打印将要写入的内容，不落库")
    parser.add_argument("--only", help="只处理指定 slug（如 he-long）")
    parser.add_argument(
        "--no-relations",
        action="store_true",
        help="跳过「参与战役」关联写入，只导入人物与文案",
    )
    args = parser.parse_args()

    slugs = discover_slugs(args.only)
    pages: dict[str, dict[str, dict]] = {}
    for slug in slugs:
        pages[slug] = {lang: load_person_page(slug, lang) for lang in LANGS}

    db = SessionLocal()
    try:
        battle_index = load_battle_index(db)
        name_to_id, id_to_langs = load_existing_persons(db)
        existing_rels = load_existing_rels(db)

        stat = {
            "kb_pages": len(slugs),
            "new_persons": 0,
            "updated_langs": 0,
            "skipped_persons": 0,
            "new_rels": 0,
            "skipped_rels": 0,
        }
        added_names: list[str] = []
        unmapped_slugs: dict[str, list[str]] = {}
        missing_sections: list[str] = []
        missing_avatar: list[str] = []
        missing_lang_rows: list[str] = []

        for slug in slugs:
            zh = pages[slug]["zh-CN"]
            en = pages[slug]["en-US"]
            if zh is None or en is None:
                missing_lang_rows.append(f"{slug}(zh={'ok' if zh else 'missing'}, en={'ok' if en else 'missing'})")
                continue

            for lang, page in (("zh-CN", zh), ("en-US", en)):
                for field in ("life_brief", "march_story", "history_evaluation"):
                    if not page[field]:
                        missing_sections.append(f"{slug}[{lang}].{field}")
            if not zh["avatar_url"]:
                missing_avatar.append(slug)

            primary = zh["person_name"]
            existing_id = name_to_id.get(primary)
            if existing_id is None:
                existing_id = name_to_id.get(en["person_name"])

            role = LONG_MARCH_ROLE.get(slug, {})
            if existing_id is None:
                stat["new_persons"] += 1
                added_names.append(f"{primary}({slug})")
                if args.dry_run:
                    person_id = -1
                else:
                    person = LongMarchPerson(
                        avatar_url=zh["avatar_url"],
                        birth_date=None,
                        native_place=None,
                        duty=role.get("duty"),
                        troop=role.get("troop"),
                        enable=1,
                        is_deleted=0,
                    )
                    db.add(person)
                    db.flush()
                    person_id = person.id
                    name_to_id[primary] = person_id
                    name_to_id[en["person_name"]] = person_id
                    id_to_langs[person_id] = set()
            else:
                stat["skipped_persons"] += 1
                person_id = existing_id

            have = id_to_langs.get(existing_id, set()) if (existing_id or 0) > 0 else set()
            for lang, page in (("zh-CN", zh), ("en-US", en)):
                if lang in have:
                    continue  # 已有该语言行：保持原样，绝不覆盖
                stat["updated_langs"] += 1
                if not args.dry_run:
                    db.add(
                        LongMarchPersonLang(
                            person_id=person_id,
                            lang_code=lang,
                            person_name=page["person_name"],
                            life_brief=page["life_brief"] or None,
                            march_story=page["march_story"] or None,
                            history_evaluation=page["history_evaluation"] or None,
                            is_deleted=0,
                        )
                    )

            if args.no_relations:
                continue

            wanted_ids: list[int] = []
            for battle_slug in zh["battle_slugs"]:
                names = BATTLE_SLUG_TO_NAME.get(battle_slug)
                entry = None
                if names:
                    entry = battle_index.get(names[0]) or battle_index.get(names[1])
                if entry is None:
                    unmapped_slugs.setdefault(slug, []).append(battle_slug)
                    continue
                if entry["battle_id"] not in wanted_ids:
                    wanted_ids.append(entry["battle_id"])

            if args.dry_run:
                for bid in wanted_ids:
                    if (person_id, bid) in existing_rels:
                        stat["skipped_rels"] += 1
                    else:
                        stat["new_rels"] += 1
            else:
                for bid in wanted_ids:
                    if (person_id, bid) in existing_rels:
                        stat["skipped_rels"] += 1
                        continue
                    db.add(
                        LongMarchPersonBattleRel(
                            person_id=person_id, battle_id=bid, is_deleted=0
                        )
                    )
                    existing_rels.add((person_id, bid))
                    stat["new_rels"] += 1

        if args.dry_run:
            db.rollback()
        else:
            db.commit()

        mode = "DRY-RUN" if args.dry_run else "COMMIT"
        print(f"=== import_kb_persons [{mode}] ===")
        print(f"知识库人物页：{stat['kb_pages']}")
        print(f"新增人物：{stat['new_persons']}  已存在(跳过人物主体)：{stat['skipped_persons']}")
        print(f"新增多语言行：{stat['updated_langs']}")
        print(f"新增战役关联：{stat['new_rels']}  已有关联(跳过)：{stat['skipped_rels']}")
        if added_names:
            print("新增名单：" + "、".join(added_names))
        if unmapped_slugs:
            print(f"[warn] 以下页面的战役链接无对应 long_march_battle 节点：{unmapped_slugs}")
        if missing_sections:
            print(f"[warn] 缺失小节（写 NULL）：{missing_sections}")
        if missing_avatar:
            print(f"[info] 无肖像图：{missing_avatar}")
        if missing_lang_rows:
            print(f"[warn] 中英不成对：{missing_lang_rows}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
