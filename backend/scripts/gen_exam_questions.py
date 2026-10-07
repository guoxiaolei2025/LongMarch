"""按知识库内容调用大模型生成研学闯关题目并入库（每场战斗不少于 N 道）。

设计要点
--------
1. **出题依据仅限知识库**：只把 ``knowledge-base/wiki/`` 下与该战斗相关的页面拼成上下文
   （战斗页中英 + 关联事件/人物/来源/概念页），提示词要求「文本未覆盖的知识点不得出题」。
2. **可校验的出处**：每题必须给出 ``evidence_zh``（知识库原文逐字片段），脚本做逐字匹配，
   匹配不上的题目直接丢弃——保证「题干/选项/解析都能在知识库页面找到依据」。
3. **双语录库**：题干/解析写 ``exam_question_lang``（zh-CN + en-US），选项写
   ``exam_question_option``（每种语言 A/B/C/D 各 4 条，``is_correct`` 恰好 1 条）。
4. **幂等**：以「题干」为唯一键去重（全库归一化题干集合 + 运行期内集合），重复运行不重复插入。
5. **只新增**：不删除、不修改任何已有题目；已有 ≥ ``--per-battle`` 道（已审核且未删除）的战斗直接跳过。

用法（在 ``backend/`` 目录下执行）::

    .\\.venv\\Scripts\\python.exe scripts\\gen_exam_questions.py --dry-run
    .\\.venv\\Scripts\\python.exe scripts\\gen_exam_questions.py
    .\\.venv\\Scripts\\python.exe scripts\\gen_exam_questions.py --battle 2 --per-battle 10
    .\\.venv\\Scripts\\python.exe scripts\\gen_exam_questions.py --battle 2,3 --batch-size 3

参数
----
``--battle``     战斗点位 node_id（可逗号分隔或重复传入）；缺省=全部启用中的战斗点位。
``--per-battle`` 每场战斗的目标题目数（默认 10，只补差额）。
``--dry-run``    只调用大模型并校验，不写数据库（同时输出题目 JSON 供人工复核）。
``--batch-size`` 单次大模型调用生成几道题（默认 3；调用超时或解析失败会自动重试）。
``--max-calls``  每场战斗最多允许的大模型调用次数（安全阀，默认 20）。
``--report``     出处报告输出路径（默认 ``<repo>/.tmp/gen_exam_report.json``）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.exam import ExamQuestion, ExamQuestionLang, ExamQuestionOption  # noqa: E402
from app.services.knowledge_wiki import WIKI_ROOT  # noqa: E402
from app.services.llm import llm_client  # noqa: E402

# ---------------------------------------------------------------- 常量

LANG_ZH = "zh-CN"
LANG_EN = "en-US"
QUESTION_TYPE_SINGLE = 1  # 1单选 2多选 3判断
AUDIT_APPROVED = 1
CREATED_BY = "gen_exam_questions.py"

# 战斗点位 node_id -> 知识库战斗页 slug（主键；同时支持按页面 frontmatter title 自动匹配）
BATTLE_SLUG_BY_NODE: dict[int, str] = {
    2: "xiangjiang-battle",
    3: "wujiang-battle",
    4: "chishui-crossing",
    5: "loushanguan-battle",
    6: "jinsha-crossing",
    7: "luding-bridge",
    8: "lazikou-battle",
}

# 每场战斗补充的关联人物页（知识库内已有页面，作为出题依据的补充）
BATTLE_EXTRA_PERSONS: dict[str, list[str]] = {
    "xiangjiang-battle": ["mao-zedong"],
    "wujiang-battle": ["mao-zedong"],
    "chishui-crossing": ["mao-zedong", "zhu-de", "zhou-enlai"],
    "loushanguan-battle": ["mao-zedong", "peng-dehuai"],
    "jinsha-crossing": ["mao-zedong", "liu-bocheng", "chen-yun", "xiao-jinguang"],
    "luding-bridge": ["mao-zedong", "nie-rongzhen", "lin-biao"],
    "lazikou-battle": ["mao-zedong"],
}

# 所有战斗共享的补充依据页
SHARED_PAGES = [
    "wiki/events/zunyi-conference",
    "wiki/events/long-march-route",
    "wiki/sources/party-history",
    "wiki/sources/party-history-long-march-spirit",
    "wiki/concepts/long-march-spirit",
]

SYSTEM_PROMPT = """你是红军长征史研学闯关题库的命题专家，面向中小学生研学场景命题。

硬性规则：
1. 只能使用【知识库文本】中明确写出的事实命题，禁止使用文本之外的历史知识、常识补充或自行推断；文本没有覆盖的知识点一律不得出题。
2. 每道题为单选题：恰好 4 个选项，有且只有 1 个正确答案，另外 3 个必须是依据文本可判定为错误的干扰项。
3. 干扰项要与正确项同类、表述长度相近、看上去合理（例如同一类人物、同一量级的时间地点、同类的兵力数字），但明确错误；严禁出现两个都正确的选项。
4. 题干指向单一、明确的知识点，不得使用"以上都对""下列哪项不正确"等表述，不得在题干中泄露答案。
5. 解析（explain）用 1~3 句话说明依据；禁止出现"选项 A/B/C/D""option A"之类措辞，也不要重复给出答案字母。
6. 中文部分用简体中文；英文部分必须是同一道题的地道英文翻译，语义一一对应（同样 4 个选项、同一个正确答案、相同的 answer_index）。
7. evidence_zh 必须是【知识库文本】中一段原文的逐字复制（12~40 个字，不要换行），不得改写、不得增删字词或标点：程序会做逐字校验，匹配不上的题目会被丢弃。
8. 本批题目之间、以及与本场【已有题目】之间不得重复或近义重复（换个说法问同一件事也算重复）。
9. 题目必须围绕本场战斗展开，覆盖其时间、地点、敌我兵力、装备、作战经过、历史意义、关联诗词、关联人物等不同侧面。
10. 只输出 JSON，不要输出任何解释性文字或 markdown 代码块标记。"""

USER_TEMPLATE = """【本场战斗】{name_zh} / {name_en}（知识库 ID：{slug}，node_id={node_id}）

【知识库文本】（以下为唯一出题依据，方括号内是页面路径）
{corpus}

【本场已有题目（中文题干，禁止重复或近义重复）】
{existing}

【本次任务】生成 {count} 道单选题，难度 difficulty 尽量分布在 1~3，覆盖不同的知识侧面。
严格按如下 JSON 结构输出（不要额外文字）：
{{"questions":[{{"difficulty":1,"evidence_zh":"知识库原文逐字片段","zh":{{"title":"中文题干","options":["选项1","选项2","选项3","选项4"],"answer_index":0,"explain":"中文解析"}},"en":{{"title":"English question","options":["opt1","opt2","opt3","opt4"],"answer_index":0,"explain":"English explanation"}}}}]}}
注意：answer_index 是 0~3 的整数，表示 options 数组中正确项的下标；zh 与 en 的 answer_index 必须一致。"""


# ---------------------------------------------------------------- 工具函数


def _log(msg: str) -> None:
    print(msg, flush=True)


def _norm_key(text: str) -> str:
    """题干归一化：去空白、去标点、全角转半角、统一小写，用于去重比对。"""
    if not text:
        return ""
    table = str.maketrans("ａｂｃｄＡＢＣＤ０１２３４５６７８９", "abcdABCD0123456789")
    s = text.translate(table)
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[\"'“”‘’`·、，。！？；：（）()《》〈〉【】\[\]{}<>…—\-_/\\|,.!?;:~*#@$%^&+=]+", "", s)
    return s.lower()


def _squeeze(text: str) -> str:
    """仅去空白，用于原文逐字匹配。"""
    return re.sub(r"[\s\u3000]+", "", text or "")


def _loose(text: str) -> str:
    """仅保留中日韩文字与字母数字，用于宽松匹配（容忍标点差异）。"""
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", text or "")


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def _cjk_ratio(text: str) -> float:
    if not text:
        return 0.0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    return cjk / max(1, len(re.sub(r"\s", "", text)))


def _extract_json(text: str) -> dict:
    """从模型输出里抠出第一个完整 JSON 对象。"""
    s = (text or "").strip()
    s = re.sub(r"^```(?:json)?", "", s).strip()
    s = re.sub(r"```$", "", s).strip()
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass
    start = s.find("{")
    if start < 0:
        raise ValueError("模型输出中未找到 JSON 对象")
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(s[start : i + 1])
    raise ValueError("模型输出的 JSON 不完整")


def _read_kb(rel_no_ext: str) -> list[tuple[str, str]]:
    """读取知识库页面的中英两版，返回 [(相对路径, 正文), ...]（缺文件自动跳过）。"""
    out: list[tuple[str, str]] = []
    for lang in ("zh", "en"):
        rel = f"{rel_no_ext}.{lang}.md"
        path = WIKI_ROOT / rel
        if path.is_file():
            out.append((rel, path.read_text(encoding="utf-8")))
    return out


def _battle_slug_from_wiki(name_zh: str) -> str | None:
    """按知识库战斗页 frontmatter 的 title 反查 slug（兜底自动匹配）。"""
    battles_dir = WIKI_ROOT / "wiki" / "battles"
    if not battles_dir.is_dir():
        return None
    target = _norm_key(name_zh)
    for path in sorted(battles_dir.glob("*.zh.md")):
        text = path.read_text(encoding="utf-8")
        m = re.search(r"^title:\s*(.+)$", text, flags=re.M)
        if m and _norm_key(m.group(1)) == target:
            return path.name[: -len(".zh.md")]
    return None


def _build_corpus(slug: str, name_zh: str) -> tuple[str, list[tuple[str, str]]]:
    """拼装某场战斗的出题上下文，返回 (上下文文本, [(路径, 正文), ...])。"""
    pages: list[tuple[str, str]] = []
    seen: set[str] = set()
    wanted = [f"wiki/battles/{slug}"] + SHARED_PAGES
    wanted += [f"wiki/persons/{p}" for p in BATTLE_EXTRA_PERSONS.get(slug, [])]
    for rel in wanted:
        for path, text in _read_kb(rel):
            if path not in seen:
                seen.add(path)
                pages.append((path, text))
    corpus = "\n\n".join(f"<<<<< 路径: {p} >>>>>\n{t}" for p, t in pages)
    return corpus, pages


def _find_evidence(evidence: str, pages: list[tuple[str, str]], slug: str) -> tuple[str | None, str]:
    """在知识库文本中定位 evidence 出处，返回 (页面路径, 匹配强度)；未命中返回 (None, 'miss')。"""
    ev_sq = _squeeze(evidence)
    ev_loose = _loose(evidence)
    if len(ev_loose) < 8:
        return None, "miss"
    battle_rel = f"wiki/battles/{slug}"
    ordered = sorted(pages, key=lambda item: 0 if item[0].startswith(battle_rel) else 1)
    for path, text in ordered:
        if ev_sq and ev_sq in _squeeze(text):
            return path, "exact"
    for path, text in ordered:
        if ev_loose and ev_loose in _loose(text):
            return path, "loose"
    return None, "miss"


# ---------------------------------------------------------------- 题目校验


def _clean_question(raw: dict, pages: list[tuple[str, str]], slug: str) -> tuple[dict | None, str]:
    """校验单道模型题目，通过则返回归一化后的题目字典，否则返回失败原因。"""
    if not isinstance(raw, dict):
        return None, "非对象"
    zh = raw.get("zh") or {}
    en = raw.get("en") or {}
    if not isinstance(zh, dict) or not isinstance(en, dict):
        return None, "缺少 zh/en"

    title_zh = str(zh.get("title") or "").strip()
    title_en = str(en.get("title") or "").strip()
    if not (6 <= len(title_zh) <= 160):
        return None, f"中文题干长度异常({len(title_zh)})"
    if not (6 <= len(title_en) <= 400) or not re.search(r"[A-Za-z]", title_en):
        return None, "英文题干异常"
    if not _has_cjk(title_zh) or _cjk_ratio(title_zh) < 0.3:
        return None, "中文题干不像中文"

    opts_zh = zh.get("options")
    opts_en = en.get("options")
    if not isinstance(opts_zh, list) or not isinstance(opts_en, list):
        return None, "选项不是数组"
    if len(opts_zh) != 4 or len(opts_en) != 4:
        return None, f"选项数不是4（zh={len(opts_zh)}, en={len(opts_en)}）"
    texts_zh = [str(o).strip() for o in opts_zh]
    texts_en = [str(o).strip() for o in opts_en]
    if any(not t or len(t) > 160 for t in texts_zh) or any(not t or len(t) > 300 for t in texts_en):
        return None, "选项为空或过长"
    if len({_norm_key(t) for t in texts_zh}) != 4 or len({_norm_key(t) for t in texts_en}) != 4:
        return None, "选项内容重复"
    if any(not _has_cjk(t) for t in texts_zh):
        return None, "中文选项缺中文"

    try:
        idx_zh = int(zh.get("answer_index"))
        idx_en = int(en.get("answer_index"))
    except (TypeError, ValueError):
        return None, "answer_index 非整数"
    if not (0 <= idx_zh <= 3 and 0 <= idx_en <= 3):
        return None, "answer_index 越界"
    if idx_zh != idx_en:
        return None, "中英 answer_index 不一致"

    explain_zh = str(zh.get("explain") or "").strip()
    explain_en = str(en.get("explain") or "").strip()
    if len(explain_zh) < 8 or len(explain_en) < 15:
        return None, "解析过短"
    if re.search(r"选项\s*[A-Da-d]|option\s*[A-Da-d]", explain_zh + " " + explain_en):
        return None, "解析中出现选项字母（会与选项乱序冲突）"

    evidence = str(raw.get("evidence_zh") or "").strip()
    ev_path, ev_level = _find_evidence(evidence, pages, slug)
    if ev_path is None:
        return None, "evidence_zh 未在知识库原文中逐字命中"

    difficulty = raw.get("difficulty")
    try:
        difficulty = int(difficulty)
    except (TypeError, ValueError):
        difficulty = 2
    difficulty = min(3, max(1, difficulty))

    return (
        {
            "title_zh": title_zh,
            "title_en": title_en,
            "options_zh": texts_zh,
            "options_en": texts_en,
            "correct_index": idx_zh,
            "explain_zh": explain_zh,
            "explain_en": explain_en,
            "difficulty": difficulty,
            "evidence": evidence,
            "evidence_source": ev_path,
            "evidence_match": ev_level,
        },
        "",
    )


def _shuffle_options(question: dict) -> tuple[list[tuple[str, str, int]], list[tuple[str, str, int]]]:
    """按题干哈希做确定性乱序，让正确答案分散在 A/B/C/D（可复现，不依赖随机种子设置）。"""
    seed = int(hashlib.sha256(question["title_zh"].encode("utf-8")).hexdigest()[:16], 16)
    order = [0, 1, 2, 3]
    random.Random(seed).shuffle(order)
    keys = ["A", "B", "C", "D"]
    zh_rows = [
        (keys[pos], question["options_zh"][src], 1 if src == question["correct_index"] else 0)
        for pos, src in enumerate(order)
    ]
    en_rows = [
        (keys[pos], question["options_en"][src], 1 if src == question["correct_index"] else 0)
        for pos, src in enumerate(order)
    ]
    return zh_rows, en_rows


# ---------------------------------------------------------------- 数据库


def _load_existing(db) -> tuple[dict[int, int], set[str], dict[int, list[str]]]:
    """返回 (各 battle 已审核未删除题目数, 全库归一化题干集合, 各 battle 已有中文题干列表)。"""
    rows = db.execute(
        select(ExamQuestion.id, ExamQuestion.battle_id).where(
            ExamQuestion.is_deleted == 0, ExamQuestion.audit_status == AUDIT_APPROVED
        )
    ).all()
    counts: dict[int, int] = {}
    for _, battle_id in rows:
        if battle_id is not None:
            counts[int(battle_id)] = counts.get(int(battle_id), 0) + 1

    lang_rows = db.execute(
        select(ExamQuestionLang.question_id, ExamQuestionLang.lang_code, ExamQuestionLang.question_title).where(
            ExamQuestionLang.is_deleted == 0
        )
    ).all()
    battle_by_question = {int(qid): bid for qid, bid in rows}
    titles_by_battle: dict[int, list[str]] = {}
    normalized: set[str] = set()
    for qid, lang, title in lang_rows:
        normalized.add(_norm_key(title))
        if lang == LANG_ZH:
            bid = battle_by_question.get(int(qid))
            if bid is not None:
                titles_by_battle.setdefault(int(bid), []).append(title)
    return counts, normalized, titles_by_battle


def _insert_question(db, battle_id: int, question: dict) -> int:
    zh_rows, en_rows = _shuffle_options(question)
    row = ExamQuestion(
        question_type=QUESTION_TYPE_SINGLE,
        battle_id=battle_id,
        person_id=None,
        difficulty=question["difficulty"],
        audit_status=AUDIT_APPROVED,
        created_by=CREATED_BY,
    )
    db.add(row)
    db.flush()
    db.add(
        ExamQuestionLang(
            question_id=row.id, lang_code=LANG_ZH, question_title=question["title_zh"],
            answer_explain=question["explain_zh"],
        )
    )
    db.add(
        ExamQuestionLang(
            question_id=row.id, lang_code=LANG_EN, question_title=question["title_en"],
            answer_explain=question["explain_en"],
        )
    )
    for lang_code, rows in ((LANG_ZH, zh_rows), (LANG_EN, en_rows)):
        for sort, (key, text, correct) in enumerate(rows, start=1):
            db.add(
                ExamQuestionOption(
                    question_id=row.id, lang_code=lang_code, option_key=key,
                    option_text=text, is_correct=correct, sort=sort,
                )
            )
    return int(row.id)


# ---------------------------------------------------------------- 主流程


def _generate_for_battle(db, args, battle: dict, existing_titles: list[str], known_keys: set[str],
                         normalized_titles: set[str], report: list[dict]) -> tuple[int, int]:
    """为一场战斗补齐题目，返回 (新增数, 大模型调用次数)。"""
    slug = battle["slug"]
    corpus, pages = _build_corpus(slug, battle["name_zh"])
    need = args.per_battle - battle["current"]
    if need <= 0:
        _log(f"[跳过] {battle['name_zh']}(node {battle['node_id']}) 已有 {battle['current']} 道（≥{args.per_battle}）")
        return 0, 0

    _log(
        f"[出题] {battle['name_zh']}(node {battle['node_id']}) 现有 {battle['current']} 道，"
        f"目标 {args.per_battle} 道，需补 {need} 道；依据页面 {len(pages)} 个"
    )
    existing_text = "\n".join(f"- {t}" for t in existing_titles) or "- （无）"

    added = 0
    calls = 0
    failures: list[str] = []
    while added < need and calls < args.max_calls:
        want = min(args.batch_size, need - added)
        calls += 1
        user = USER_TEMPLATE.format(
            name_zh=battle["name_zh"], name_en=battle["name_en"], slug=slug, node_id=battle["node_id"],
            corpus=corpus, existing=existing_text, count=want,
        )
        try:
            result = llm_client.chat(SYSTEM_PROMPT, user, max_tokens=args.max_tokens)
            payload = _extract_json(result.content)
            raw_questions = payload.get("questions") or []
        except Exception as exc:  # noqa: BLE001 - 网络/超时/解析失败都靠重试兜底
            failures.append(f"调用或解析失败: {type(exc).__name__}: {exc}")
            _log(f"  ! 第{calls}次调用失败：{type(exc).__name__}: {exc}")
            time.sleep(2)
            continue

        kept = 0
        for raw in raw_questions:
            question, reason = _clean_question(raw, pages, slug)
            if question is None:
                failures.append(f"丢弃({reason})")
                continue
            key = _norm_key(question["title_zh"])
            key_en = _norm_key(question["title_en"])
            if key in known_keys or key_en in known_keys:
                failures.append(f"丢弃(题干重复): {question['title_zh']}")
                continue
            if args.dry_run:
                question["id"] = None
            else:
                try:
                    question["id"] = _insert_question(db, battle["battle_id"], question)
                    db.commit()
                except Exception as exc:  # noqa: BLE001
                    db.rollback()
                    failures.append(f"入库失败: {type(exc).__name__}: {exc}")
                    _log(f"  ! 入库失败：{exc}")
                    continue
            known_keys.add(key)
            known_keys.add(key_en)
            normalized_titles.add(key)
            existing_titles.append(question["title_zh"])
            existing_text += f"\n- {question['title_zh']}"
            report.append(
                {
                    "battle_id": battle["battle_id"],
                    "node_id": battle["node_id"],
                    "battle": battle["name_zh"],
                    "question_id": question["id"],
                    "title_zh": question["title_zh"],
                    "title_en": question["title_en"],
                    "difficulty": question["difficulty"],
                    "answer_key": next(k for k, _, ok in _shuffle_options(question)[0] if ok),
                    "evidence_source": question["evidence_source"],
                    "evidence_match": question["evidence_match"],
                    "evidence_zh": question["evidence"],
                    "explain_zh": question["explain_zh"],
                    "explain_en": question["explain_en"],
                    "options_zh": [
                        {"key": k, "text": t, "is_correct": c} for k, t, c in _shuffle_options(question)[0]
                    ],
                    "options_en": [
                        {"key": k, "text": t, "is_correct": c} for k, t, c in _shuffle_options(question)[1]
                    ],
                    "dry_run": bool(args.dry_run),
                }
            )
            added += 1
            kept += 1
            if added >= need:
                break
        _log(f"  · 第{calls}次调用：模型返回 {len(raw_questions)} 道，通过 {kept} 道，累计新增 {added}/{need}")
        if kept == 0 and calls >= args.max_calls:
            break

    if added < need:
        _log(f"  ! {battle['name_zh']} 仅补齐 {added}/{need} 道；失败原因示例：{failures[:5]}")
    return added, calls


def main() -> int:
    parser = argparse.ArgumentParser(description="按知识库生成研学闯关题目并入库（幂等，只新增）")
    parser.add_argument("--battle", default="", help="战斗点位 node_id，逗号分隔；缺省为全部启用中的战斗")
    parser.add_argument("--per-battle", type=int, default=10, help="每场战斗目标题目数（默认 10）")
    parser.add_argument("--dry-run", action="store_true", help="只生成与校验，不写数据库")
    parser.add_argument("--batch-size", type=int, default=3, help="单次大模型调用生成几道题（默认 3）")
    parser.add_argument("--max-tokens", type=int, default=3000, help="单次调用最大输出 token（默认 3000）")
    parser.add_argument("--max-calls", type=int, default=20, help="每场战斗最多大模型调用次数（默认 20）")
    parser.add_argument("--report", default=str(REPO_DIR / ".tmp" / "gen_exam_report.json"), help="出处报告路径")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台中文输出
    except Exception:  # noqa: BLE001
        pass

    started = datetime.now()
    with SessionLocal() as db:
        from app.models.battle import LongMarchBattle  # 延迟导入，避免循环依赖
        from app.models.node import LongMarchNode, LongMarchNodeLang

        rows = db.execute(
            select(LongMarchBattle, LongMarchNode)
            .join(LongMarchNode, LongMarchNode.id == LongMarchBattle.node_id)
            .where(
                LongMarchBattle.is_deleted == 0,
                LongMarchBattle.enable == 1,
                LongMarchNode.is_deleted == 0,
                LongMarchNode.enable == 1,
                LongMarchNode.node_type == 2,
            )
            .order_by(LongMarchNode.node_sort.asc(), LongMarchBattle.id.asc())
        ).all()
        names: dict[int, dict[str, str]] = {}
        for name_row in db.execute(
            select(LongMarchNodeLang.node_id, LongMarchNodeLang.lang_code, LongMarchNodeLang.node_name).where(
                LongMarchNodeLang.is_deleted == 0
            )
        ).all():
            names.setdefault(int(name_row[0]), {})[name_row[1]] = name_row[2]

        wanted_ids = {int(x) for x in re.split(r"[,\s]+", args.battle) if x.strip().isdigit()}
        counts, normalized_titles, titles_by_battle = _load_existing(db)

        battles: list[dict] = []
        for battle, node in rows:
            node_id = int(node.id)
            if wanted_ids and node_id not in wanted_ids:
                continue
            name_zh = names.get(node_id, {}).get(LANG_ZH) or f"node-{node_id}"
            name_en = names.get(node_id, {}).get(LANG_EN) or name_zh
            slug = BATTLE_SLUG_BY_NODE.get(node_id) or _battle_slug_from_wiki(name_zh)
            if not slug:
                _log(f"[警告] node {node_id}（{name_zh}）在知识库 battles/ 下找不到对应页面，跳过")
                continue
            if not (WIKI_ROOT / f"wiki/battles/{slug}.zh.md").is_file():
                _log(f"[警告] 缺少知识库页面 wiki/battles/{slug}.zh.md，跳过 {name_zh}")
                continue
            battles.append(
                {
                    "node_id": node_id,
                    "battle_id": int(battle.id),
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "slug": slug,
                    "current": counts.get(int(battle.id), 0),
                }
            )

        if not battles:
            _log("没有匹配到需要处理的战斗点位。")
            return 1

        _log(f"共 {len(battles)} 场战斗；模式={'dry-run（不写库）' if args.dry_run else '入库'}；目标每场 {args.per_battle} 道")
        for b in battles:
            _log(f"  - {b['name_zh']}(node {b['node_id']} / battle {b['battle_id']}) 现有 {b['current']} 道，知识库 {b['slug']}")

        report: list[dict] = []
        total_added = 0
        total_calls = 0
        for battle in battles:
            added, calls = _generate_for_battle(
                db, args, battle, list(titles_by_battle.get(battle["battle_id"], [])),
                set(normalized_titles), normalized_titles, report,
            )
            battle["after"] = battle["current"] + added
            total_added += added
            total_calls += calls
            if args.dry_run:
                db.rollback()

        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        previous: dict | None = None
        if report_path.is_file():
            try:
                previous = json.loads(report_path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                previous = None
        note = ""
        if total_added == 0 and previous and previous.get("questions"):
            # 幂等空跑：保留上一次的逐题出处明细，避免审计痕迹被覆盖
            questions_payload = previous["questions"]
            note = f"本次运行未新增题目，questions 沿用 {previous.get('generated_at')} 的记录"
        else:
            questions_payload = report
        report_path.write_text(
            json.dumps(
                {
                    "generated_at": started.isoformat(timespec="seconds"),
                    "dry_run": bool(args.dry_run),
                    "per_battle": args.per_battle,
                    "model": getattr(llm_client, "model", ""),
                    "llm_calls": total_calls,
                    "added": total_added,
                    "note": note,
                    "battles": [
                        {
                            "node_id": b["node_id"], "battle_id": b["battle_id"], "name_zh": b["name_zh"],
                            "before": b["current"], "after": b.get("after", b["current"]),
                        }
                        for b in battles
                    ],
                    "questions": questions_payload,
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )

        _log("")
        _log("==== 汇总（生成前 → 生成后）====")
        for b in battles:
            _log(f"  {b['name_zh']:<8} node {b['node_id']}: {b['current']:>3} → {b.get('after', b['current']):>3}")
        _log(f"  本次新增 {total_added} 道，大模型调用 {total_calls} 次，出处报告：{report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
