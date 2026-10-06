"""答题研学业务逻辑（闯关 / 错题本 / 统计 / 电子证书）。

抽到 service 层的原因：``/levels``、``/level/submit``、``/certificate`` 三处都要复用
「关卡派生 + 服务端判分 + 进度落库」这套口径，集中放在这里才能保证前后一致。

涉及表：
- ``exam_question`` / ``exam_question_lang`` / ``exam_question_option`` 题库
- ``user_exam_record`` 作答流水（无 is_deleted / updated_at，只有 id/question_id/user_id/user_answer/is_right/create_time）
- ``user_exam_progress`` 闯关进度
- ``exam_certificate`` 电子证书
"""

from __future__ import annotations

import secrets
import string
from datetime import datetime
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.battle import LongMarchBattle
from app.models.config import SysConfig
from app.models.exam import (
    ExamQuestion,
    ExamQuestionLang,
    ExamQuestionOption,
    UserExamRecord,
)
from app.models.node import LongMarchNode, LongMarchNodeLang
from app.models.user import ExamCertificate, UserExamProgress

DEFAULT_LANG = "zh-CN"
DEFAULT_USER = "anonymous"
DEFAULT_PASS_SCORE = 80
LEVEL_KEY_PREFIX = "battle-"
# 证书编号后缀字符集：大写字母 + 数字
CERT_ALPHABET = string.ascii_uppercase + string.digits
CERT_RETRY = 20


# ============================================================
# 通用小工具
# ============================================================
def norm_user_id(user_id: str | None) -> str:
    """规整用户标识：空值回退 anonymous，长度截断到 128（与表结构一致）。"""
    key = (user_id or "").strip()
    return key[:128] if key else DEFAULT_USER


def level_key_of(node_id: int) -> str:
    """关卡标识规则：``battle-{node_id}``。"""
    return f"{LEVEL_KEY_PREFIX}{node_id}"


def parse_level_key(level_key: str) -> int:
    """从 ``battle-{node_id}`` 解析点位 ID，格式非法抛 ValueError。"""
    raw = (level_key or "").strip()
    if not raw.startswith(LEVEL_KEY_PREFIX):
        raise ValueError("关卡标识无效")
    tail = raw[len(LEVEL_KEY_PREFIX):]
    if not tail.isdigit():
        raise ValueError("关卡标识无效")
    return int(tail)


def get_pass_score(db: Session) -> int:
    """闯关通过分数从 sys_config 读取（``exam.pass_score``，缺省 80）。"""
    value = db.execute(
        select(SysConfig.cfg_value).where(
            SysConfig.cfg_key == "exam.pass_score", SysConfig.is_deleted == 0
        )
    ).scalar_one_or_none()
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return DEFAULT_PASS_SCORE


# ============================================================
# 判分
# ============================================================
def parse_user_keys(raw: str | None) -> list[str]:
    """解析用户答案：逗号/顿号/分号/竖线视为分隔符，再按空白拆分、去重、排序。

    原实现为「先去掉逗号再按空白拆分」，对 ``"A,C"`` 这类多选答案会被拼成 ``"AC"``；
    这里把分隔符统一替换为空格，等价于原实现对空白分隔答案的处理，同时兼容逗号分隔。
    """
    text = raw or ""
    for sep in (",", "，", "、", ";", "；", "|", "/"):
        text = text.replace(sep, " ")
    return sorted({part.upper() for part in text.split() if part})


def grade_answer(correct_keys: list[str], user_answer: str | None) -> bool:
    """判分：用户答案集合与正确答案集合相等即正确。

    兼容前端不传分隔符的拼接写法（如多选 ``"AC"``），避免因序列化差异误判。
    """
    correct = sorted({str(k).upper() for k in (correct_keys or []) if str(k).strip()})
    if not correct:
        return False
    user_keys = parse_user_keys(user_answer)
    if user_keys == correct:
        return True
    if len(user_keys) == 1 and len(correct) > 1 and sorted(set(user_keys[0])) == correct:
        return True
    return False


def load_correct_keys(db: Session, question_ids: list[int]) -> dict[int, list[str]]:
    """批量取正确答案集合：``exam_question_option.is_correct=1`` 的 key 去重排序。"""
    if not question_ids:
        return {}
    rows = db.execute(
        select(ExamQuestionOption.question_id, ExamQuestionOption.option_key).where(
            ExamQuestionOption.question_id.in_(question_ids),
            ExamQuestionOption.is_correct == 1,
            ExamQuestionOption.is_deleted == 0,
        )
    ).all()
    grouped: dict[int, set[str]] = {}
    for question_id, option_key in rows:
        grouped.setdefault(question_id, set()).add(str(option_key).upper())
    return {qid: sorted(keys) for qid, keys in grouped.items()}


def load_question_details(
    db: Session, question_ids: list[int], lang: str
) -> dict[int, dict]:
    """批量取题干/选项/解析（按语言，缺失时回退 zh-CN）。"""
    unique_ids = list({int(qid) for qid in question_ids if qid is not None})
    if not unique_ids:
        return {}

    lang_rows = db.execute(
        select(ExamQuestionLang)
        .where(
            ExamQuestionLang.question_id.in_(unique_ids),
            ExamQuestionLang.lang_code.in_([lang, DEFAULT_LANG]),
            ExamQuestionLang.is_deleted == 0,
        )
        .order_by(ExamQuestionLang.id)
    ).scalars().all()
    text_map: dict[int, dict[str, ExamQuestionLang]] = {}
    for row in lang_rows:
        text_map.setdefault(row.question_id, {})[row.lang_code] = row

    option_rows = db.execute(
        select(ExamQuestionOption)
        .where(
            ExamQuestionOption.question_id.in_(unique_ids),
            ExamQuestionOption.is_deleted == 0,
        )
        .order_by(ExamQuestionOption.option_key, ExamQuestionOption.sort)
    ).scalars().all()
    option_map: dict[int, dict[str, list[ExamQuestionOption]]] = {}
    for opt in option_rows:
        option_map.setdefault(opt.question_id, {}).setdefault(opt.lang_code, []).append(opt)

    details: dict[int, dict] = {}
    for qid in unique_ids:
        texts = text_map.get(qid, {})
        text_row = texts.get(lang) or texts.get(DEFAULT_LANG)
        by_lang = option_map.get(qid, {})
        options = by_lang.get(lang) or by_lang.get(DEFAULT_LANG) or []
        details[qid] = {
            "title": text_row.question_title if text_row else "",
            "explain": text_row.answer_explain if text_row else None,
            "options": [{"key": o.option_key, "text": o.option_text} for o in options],
        }
    return details


def record_answer(
    db: Session, user_id: str, question_id: int, user_answer: str | None, is_right: bool
) -> UserExamRecord:
    """写入一条作答流水（user_exam_record 无逻辑删除列，直接落库）。"""
    record = UserExamRecord(
        user_id=norm_user_id(user_id),
        question_id=question_id,
        user_answer=(user_answer or "")[:128],
        is_right=1 if is_right else 0,
        create_time=datetime.now(),
    )
    db.add(record)
    return record


# ============================================================
# 关卡派生
# ============================================================
def _node_name_map(
    db: Session, node_ids: list[int], lang: str
) -> dict[tuple[int, str], str]:
    """批量取点位名称，返回 ``{(node_id, lang_code): node_name}``。

    关卡同时需要 title_zh（zh-CN）与 title_en（en-US，缺失回退 zh-CN），
    因此一次取回 zh-CN / en-US / 请求语言三种编码。
    """
    if not node_ids:
        return {}
    lang_codes = list({DEFAULT_LANG, "en-US", lang})
    rows = db.execute(
        select(LongMarchNodeLang).where(
            LongMarchNodeLang.node_id.in_(node_ids),
            LongMarchNodeLang.lang_code.in_(lang_codes),
            LongMarchNodeLang.is_deleted == 0,
        )
    ).scalars().all()
    return {(r.node_id, r.lang_code): r.node_name for r in rows}


def derive_levels(db: Session, lang: str, user_id: str | None) -> list[dict]:
    """按长征时间线派生关卡列表。

    关卡 = 未删除、enable=1 且存在已审核题目的战斗，join 启用中的点位，
    按 ``long_march_node.node_sort`` 升序；第一关默认解锁，其后关卡要求前一关已通关。
    """
    uid = norm_user_id(user_id)
    question_count = (
        select(
            ExamQuestion.battle_id.label("battle_id"),
            func.count(ExamQuestion.id).label("cnt"),
        )
        .where(
            ExamQuestion.is_deleted == 0,
            ExamQuestion.audit_status == 1,
            ExamQuestion.battle_id.isnot(None),
        )
        .group_by(ExamQuestion.battle_id)
        .subquery()
    )
    rows = db.execute(
        select(LongMarchBattle, LongMarchNode, question_count.c.cnt)
        .join(LongMarchNode, LongMarchNode.id == LongMarchBattle.node_id)
        .join(question_count, question_count.c.battle_id == LongMarchBattle.id)
        .where(
            LongMarchBattle.is_deleted == 0,
            LongMarchBattle.enable == 1,
            LongMarchNode.is_deleted == 0,
            LongMarchNode.enable == 1,
        )
        .order_by(LongMarchNode.node_sort.asc(), LongMarchBattle.id.asc())
    ).all()
    if not rows:
        return []

    node_ids = [node.id for _, node, _ in rows]
    names = _node_name_map(db, node_ids, lang)
    progress = {
        p.level_key: p
        for p in db.execute(
            select(UserExamProgress).where(
                UserExamProgress.user_id == uid, UserExamProgress.is_deleted == 0
            )
        ).scalars()
    }

    levels: list[dict] = []
    prev_passed = True  # 第一关默认解锁
    for battle, node, count in rows:
        key = level_key_of(node.id)
        row = progress.get(key)
        stored_status = int(row.status or 0) if row else 0
        unlocked = prev_passed
        # 未解锁统一呈现 status=0；已解锁至少呈现 1（已解锁）
        status = max(stored_status, 1) if unlocked else 0
        title_zh = names.get((node.id, DEFAULT_LANG)) or ""
        title_en = names.get((node.id, "en-US")) or title_zh
        levels.append(
            {
                "key": key,
                "sort": node.node_sort,
                "node_id": node.id,
                "battle_id": battle.id,
                "title_zh": title_zh,
                "title_en": title_en,
                "question_count": int(count or 0),
                "status": status,
                "unlocked": unlocked,
                "best_score": int(row.best_score or 0) if row else 0,
                "total": int(count or 0),
            }
        )
        prev_passed = unlocked and stored_status == 2
    return levels


def level_question_ids(db: Session, battle_id: int) -> list[int]:
    """某战斗下的已审核题目 ID（升序）。"""
    return list(
        db.execute(
            select(ExamQuestion.id)
            .where(
                ExamQuestion.is_deleted == 0,
                ExamQuestion.audit_status == 1,
                ExamQuestion.battle_id == battle_id,
            )
            .order_by(ExamQuestion.id)
        ).scalars()
    )


# ============================================================
# 闯关进度
# ============================================================
def _get_progress(db: Session, user_id: str, level_key: str) -> UserExamProgress | None:
    return db.execute(
        select(UserExamProgress).where(
            UserExamProgress.user_id == user_id,
            UserExamProgress.level_key == level_key,
            UserExamProgress.is_deleted == 0,
        )
    ).scalar_one_or_none()


def _get_or_create_progress(
    db: Session, user_id: str, level_key: str
) -> UserExamProgress:
    row = _get_progress(db, user_id, level_key)
    if row is None:
        row = UserExamProgress(user_id=user_id, level_key=level_key, status=0, best_score=0, total=0)
        db.add(row)
    return row


def submit_level(
    db: Session,
    level_key: str,
    answers: list,
    user_id: str | None,
    user_name: str | None,
    lang: str,
) -> dict:
    """服务端重新判分并落库闯关结果，返回 LevelSubmitResult 数据。

    ValueError 表示业务校验失败（关卡不存在/未解锁），由 router 转 400。
    """
    uid = norm_user_id(user_id)
    levels = derive_levels(db, lang, uid)
    index = next((i for i, lv in enumerate(levels) if lv["key"] == level_key), None)
    if index is None:
        raise ValueError("关卡不存在")
    level = levels[index]
    if not level["unlocked"]:
        raise ValueError("关卡尚未解锁，请先通关前置关卡")

    question_ids = level_question_ids(db, level["battle_id"])
    total = len(question_ids)
    allowed = set(question_ids)
    correct_map = load_correct_keys(db, question_ids)

    right = 0
    handled: set[int] = set()
    for item in answers or []:
        question_id = int(getattr(item, "question_id", 0) or 0)
        # 只认本关卡题目，且同题重复提交只计一次分
        if question_id not in allowed or question_id in handled:
            continue
        handled.add(question_id)
        is_right = grade_answer(correct_map.get(question_id, []), getattr(item, "user_answer", ""))
        record_answer(db, uid, question_id, getattr(item, "user_answer", ""), is_right)
        if is_right:
            right += 1

    score = round(right * 100 / total) if total else 0
    pass_score = get_pass_score(db)
    passed = score >= pass_score

    progress = _get_or_create_progress(db, uid, level["key"])
    progress.total = total
    progress.best_score = max(int(progress.best_score or 0), right)
    if passed:
        progress.status = 2
        if progress.passed_at is None:
            progress.passed_at = datetime.now()
    elif int(progress.status or 0) != 2:
        progress.status = 1

    next_level = levels[index + 1] if index + 1 < len(levels) else None
    unlocked_next: str | None = None
    if passed and next_level is not None:
        next_progress = _get_or_create_progress(db, uid, next_level["key"])
        if not next_progress.total:
            next_progress.total = next_level["question_count"]
        if int(next_progress.status or 0) < 1:
            next_progress.status = 1
        # unlocked_next 语义：本次新解锁的下一关标识（未解锁为 null）
        unlocked_next = next_level["key"]

    db.commit()

    # 提交后重新派生，确保 all_passed 与最新进度一致
    levels_after = derive_levels(db, lang, uid)
    all_passed = bool(levels_after) and all(lv["status"] == 2 for lv in levels_after)
    certificate = None
    if all_passed:
        # 已签发过闯关证书则直接复用，避免重复刷证
        existing = latest_certificate(db, uid, mode="level")
        certificate = existing or issue_certificate(db, uid, user_name, lang, "level")

    return {
        "level_key": level["key"],
        "right": right,
        "total": total,
        "score": score,
        "pass_score": pass_score,
        "passed": passed,
        "unlocked_next": unlocked_next,
        "next_level_key": next_level["key"] if next_level else None,
        "all_passed": all_passed,
        "certificate": serialize_certificate(certificate) if certificate else None,
    }


# ============================================================
# 错题本 / 统计
# ============================================================
def _latest_record_ids(db: Session, user_id: str):
    """每个题目取该用户最新一条作答记录 id 的子查询（id 自增，等价于 create_time 最大）。"""
    return (
        select(
            UserExamRecord.question_id.label("question_id"),
            func.max(UserExamRecord.id).label("max_id"),
        )
        .where(UserExamRecord.user_id == user_id)
        .group_by(UserExamRecord.question_id)
        .subquery()
    )


def wrong_question_ids(db: Session, user_id: str, limit: int | None = None) -> list[int]:
    """错题题目 ID：最新一条作答为错误的题目，按最近作答倒序。"""
    latest = _latest_record_ids(db, user_id)
    stmt = (
        select(UserExamRecord.question_id)
        .join(latest, latest.c.max_id == UserExamRecord.id)
        .where(UserExamRecord.is_right == 0)
        .order_by(UserExamRecord.id.desc())
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return [row[0] for row in db.execute(stmt).all()]


def build_wrongbook(
    db: Session, lang: str, user_id: str | None, page: int = 1, page_size: int = 20
) -> dict:
    """错题本分页：最新一次作答为错的题目，携带正确答案与解析。"""
    uid = norm_user_id(user_id)
    page = max(1, int(page or 1))
    page_size = min(max(1, int(page_size or 20)), 100)
    latest = _latest_record_ids(db, uid)

    base = (
        select(UserExamRecord)
        .join(latest, latest.c.max_id == UserExamRecord.id)
        .where(UserExamRecord.is_right == 0)
    )
    total = int(
        db.scalar(select(func.count()).select_from(base.subquery())) or 0
    )
    rows = db.execute(
        base.order_by(UserExamRecord.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).scalars().all()
    if not rows:
        return {"list": [], "total": total}

    question_ids = [r.question_id for r in rows]
    details = load_question_details(db, question_ids, lang)
    correct_map = load_correct_keys(db, question_ids)
    meta = {
        q.id: q
        for q in db.execute(
            select(ExamQuestion).where(ExamQuestion.id.in_(question_ids))
        ).scalars()
    }
    wrong_counts = dict(
        db.execute(
            select(UserExamRecord.question_id, func.count(UserExamRecord.id))
            .where(
                UserExamRecord.user_id == uid,
                UserExamRecord.is_right == 0,
                UserExamRecord.question_id.in_(question_ids),
            )
            .group_by(UserExamRecord.question_id)
        ).all()
    )

    items = []
    for record in rows:
        qid = record.question_id
        detail = details.get(qid, {})
        question = meta.get(qid)
        items.append(
            {
                "question_id": qid,
                "title": detail.get("title", ""),
                "question_type": question.question_type if question else 0,
                "battle_id": question.battle_id if question else None,
                "options": detail.get("options", []),
                "user_answer": record.user_answer,
                "correct_keys": correct_map.get(qid, []),
                "explain": detail.get("explain"),
                "wrong_count": int(wrong_counts.get(qid, 0)),
            }
        )
    return {"list": items, "total": total}


def build_stats(db: Session, lang: str, user_id: str | None) -> dict:
    """答题统计：总作答次数 / 正确数 / 正确率 / 去重错题数 / 分题型 / 最近 10 条。"""
    uid = norm_user_id(user_id)
    answered = int(
        db.scalar(
            select(func.count(UserExamRecord.id)).where(UserExamRecord.user_id == uid)
        )
        or 0
    )
    right = int(
        db.scalar(
            select(func.count(UserExamRecord.id)).where(
                UserExamRecord.user_id == uid, UserExamRecord.is_right == 1
            )
        )
        or 0
    )
    wrong = answered - right
    accuracy = round(right * 100 / answered, 2) if answered else 0.0

    type_rows = db.execute(
        select(
            ExamQuestion.question_type,
            func.count(UserExamRecord.id).label("answered"),
            func.sum(case((UserExamRecord.is_right == 1, 1), else_=0)).label("right"),
        )
        .join(ExamQuestion, ExamQuestion.id == UserExamRecord.question_id)
        .where(UserExamRecord.user_id == uid)
        .group_by(ExamQuestion.question_type)
        .order_by(ExamQuestion.question_type)
    ).all()
    by_type = [
        {
            "question_type": int(row.question_type),
            "answered": int(row.answered or 0),
            "right": int(row.right or 0),
        }
        for row in type_rows
    ]

    recent_rows = db.execute(
        select(UserExamRecord)
        .where(UserExamRecord.user_id == uid)
        .order_by(UserExamRecord.id.desc())
        .limit(10)
    ).scalars().all()
    recent_details = load_question_details(db, [r.question_id for r in recent_rows], lang)
    recent = [
        {
            "question_id": r.question_id,
            "title": recent_details.get(r.question_id, {}).get("title", ""),
            "is_right": r.is_right,
            "create_time": r.create_time.isoformat() if r.create_time else "",
        }
        for r in recent_rows
    ]

    return {
        "answered": answered,
        "right": right,
        "wrong": wrong,
        "accuracy": accuracy,
        "wrong_count": len(wrong_question_ids(db, uid)),
        "by_type": by_type,
        "recent": recent,
    }


# ============================================================
# 电子证书
# ============================================================
def _gen_cert_no() -> str:
    """证书编号：``LM-{YYYYMMDD}-{4位随机大写字母数字}``。"""
    suffix = "".join(secrets.choice(CERT_ALPHABET) for _ in range(4))
    return f"LM-{datetime.now().strftime('%Y%m%d')}-{suffix}"


def serialize_certificate(cert: ExamCertificate) -> dict:
    """证书对象转接口结构。"""
    return {
        "id": cert.id,
        "cert_no": cert.cert_no,
        "user_name": cert.user_name,
        "lang_code": cert.lang_code,
        "mode": cert.mode,
        "total_score": int(cert.total_score or 0),
        "total_questions": int(cert.total_questions or 0),
        "accuracy": float(cert.accuracy) if cert.accuracy is not None else None,
        "levels_passed": int(cert.levels_passed or 0),
        "issued_at": cert.issued_at.isoformat() if cert.issued_at else None,
    }


def latest_certificate(
    db: Session, user_id: str, mode: str | None = None
) -> ExamCertificate | None:
    """取用户最近一张证书（可按 mode 过滤）。"""
    stmt = select(ExamCertificate).where(
        ExamCertificate.user_id == norm_user_id(user_id),
        ExamCertificate.is_deleted == 0,
    )
    if mode:
        stmt = stmt.where(ExamCertificate.mode == mode)
    return db.execute(stmt.order_by(ExamCertificate.id.desc()).limit(1)).scalar_one_or_none()


def list_certificates(db: Session, user_id: str | None) -> list[dict]:
    """用户全部证书（倒序）。"""
    rows = db.execute(
        select(ExamCertificate)
        .where(
            ExamCertificate.user_id == norm_user_id(user_id),
            ExamCertificate.is_deleted == 0,
        )
        .order_by(ExamCertificate.id.desc())
    ).scalars().all()
    return [serialize_certificate(c) for c in rows]


def issue_certificate(
    db: Session,
    user_id: str | None,
    user_name: str | None,
    lang: str,
    mode: str = "level",
) -> ExamCertificate:
    """签发电子证书；无任何作答记录时抛 ValueError（router 转 400）。"""
    uid = norm_user_id(user_id)
    answered = int(
        db.scalar(
            select(func.count(UserExamRecord.id)).where(UserExamRecord.user_id == uid)
        )
        or 0
    )
    if answered <= 0:
        raise ValueError("请先完成答题再申请证书")
    right = int(
        db.scalar(
            select(func.count(UserExamRecord.id)).where(
                UserExamRecord.user_id == uid, UserExamRecord.is_right == 1
            )
        )
        or 0
    )
    distinct_answered = int(
        db.scalar(
            select(func.count(func.distinct(UserExamRecord.question_id))).where(
                UserExamRecord.user_id == uid
            )
        )
        or 0
    )
    accuracy = round(right * 100 / answered, 2) if answered else 0.0

    mode = (mode or "level").strip() or "level"
    passed_levels = [lv for lv in derive_levels(db, lang, uid) if lv["status"] == 2]
    levels_passed = len(passed_levels)
    if mode == "level":
        # 闯关模式：累计各关最好成绩（答对题数）与已通关关卡题量
        total_score = sum(int(lv["best_score"] or 0) for lv in passed_levels)
        total_questions = sum(int(lv["total"] or 0) for lv in passed_levels)
    else:
        # 练习模式：按作答流水汇总
        total_score = right
        total_questions = distinct_answered

    name = (user_name or "").strip()[:64]
    for _ in range(CERT_RETRY):
        cert = ExamCertificate(
            cert_no=_gen_cert_no(),
            user_id=uid,
            user_name=name or None,
            lang_code=(lang or DEFAULT_LANG).strip() or DEFAULT_LANG,
            mode=mode,
            total_score=total_score,
            total_questions=total_questions,
            accuracy=Decimal(str(accuracy)),
            levels_passed=levels_passed,
            issued_at=datetime.now(),
        )
        db.add(cert)
        try:
            db.commit()
        except IntegrityError:
            # 证书编号唯一冲突：回滚后换号重试
            db.rollback()
            continue
        db.refresh(cert)
        return cert
    raise ValueError("证书编号生成失败，请稍后重试")
