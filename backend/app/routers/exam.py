"""答题研学模块（用户端）：闯关 / 错题本 / 统计 / 电子证书。

挂载前缀由 main.py 提供：``/api/question``。
业务逻辑集中在 ``app/services/exam_service.py``，本文件只做参数校验与响应包装。
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import current_user_optional
from app.database import get_db
from app.models.battle import LongMarchBattle
from app.models.exam import ExamQuestion, ExamQuestionLang
from app.models.user import SysUser
from app.schemas.common import ok
from app.services import exam_service as svc

router = APIRouter()


def _effective_user_id(raw: str | None, user: SysUser | None) -> str:
    """确定本次答题归属的用户标识。

    - **已登录**：一律以 JWT 令牌为准（``u{id}``），忽略请求里传来的 user_id，
      防止伪造他人身份提交/查看记录；
    - **游客**：只接受 ``anonymous`` 或 ``guest-*`` 形式的本地标识；
      传其它值（如他人 ``u123``）直接 401，避免越权读取他人答题数据。
    """
    if user is not None:
        return f"u{user.id}"
    uid = (raw or "").strip() or "anonymous"
    if uid == "anonymous" or uid.startswith("guest"):
        return uid
    raise HTTPException(status_code=401, detail="登录状态无效，请重新登录后再试")


# ============================================================
# 请求体
# ============================================================
class AnswerSubmit(BaseModel):
    """单题作答提交。"""

    question_id: int
    user_answer: str
    user_id: str = "anonymous"
    lang: str = "zh-CN"
    mode: str = "practice"


class LevelAnswer(BaseModel):
    """闯关模式下单题作答。"""

    question_id: int
    user_answer: str = ""


class LevelSubmit(BaseModel):
    """整关提交。"""

    level_key: str
    answers: list[LevelAnswer] = Field(default_factory=list)
    user_id: str = "anonymous"
    user_name: str | None = None
    lang: str = "zh-CN"


class CertificateApply(BaseModel):
    """证书申请。"""

    user_name: str
    lang: str = "zh-CN"
    mode: str = "level"
    user_id: str = "anonymous"


# ============================================================
# 题目列表
# ============================================================
@router.get("/list")
def list_questions(
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    battle_id: int | None = Query(None, description="战斗关联题目筛选"),
    level_key: str | None = Query(None, description="关卡标识 battle-{node_id}"),
    only_wrong: bool = Query(False, description="只看错题（按用户最新作答判定）"),
    user_id: str = Query("anonymous", description="用户标识，only_wrong 时用于定位错题"),
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """获取题目列表（含选项，可按战斗/关卡筛选）。选项只返回 key/text，不泄露正确答案。"""
    if level_key:
        # 关卡标识 → 点位 → 战斗
        try:
            node_id = svc.parse_level_key(level_key)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        battle_id = db.execute(
            select(LongMarchBattle.id).where(
                LongMarchBattle.node_id == node_id,
                LongMarchBattle.is_deleted == 0,
                LongMarchBattle.enable == 1,
            )
        ).scalar_one_or_none()
        if battle_id is None:
            return ok([])

    stmt = (
        select(
            ExamQuestion.id,
            ExamQuestion.question_type,
            ExamQuestion.difficulty,
            ExamQuestion.battle_id,
            ExamQuestionLang.question_title,
        )
        .join(
            ExamQuestionLang,
            (ExamQuestionLang.question_id == ExamQuestion.id)
            & (ExamQuestionLang.lang_code == lang)
            & (ExamQuestionLang.is_deleted == 0),
        )
        .where(ExamQuestion.is_deleted == 0, ExamQuestion.audit_status == 1)
        .order_by(ExamQuestion.id)
    )
    if battle_id is not None:
        stmt = stmt.where(ExamQuestion.battle_id == battle_id)
    if only_wrong:
        wrong_ids = svc.wrong_question_ids(db, svc.norm_user_id(_effective_user_id(user_id, user)))
        if not wrong_ids:
            return ok([])
        stmt = stmt.where(ExamQuestion.id.in_(wrong_ids))

    rows = db.execute(stmt).all()
    details = svc.load_question_details(db, [row.id for row in rows], lang)
    items = [
        {
            "id": row.id,
            "question_type": row.question_type,
            "difficulty": row.difficulty,
            "battle_id": row.battle_id,
            "title": row.question_title,
            "options": details.get(row.id, {}).get("options", []),
        }
        for row in rows
    ]
    return ok(items)


# ============================================================
# 单题作答（练习模式）
# ============================================================
@router.post("/submit")
def submit_answer(
    payload: AnswerSubmit,
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """提交单题作答：服务端判分，写入作答流水，返回答案与解析。"""
    question = db.execute(
        select(ExamQuestion).where(
            ExamQuestion.id == payload.question_id, ExamQuestion.is_deleted == 0
        )
    ).scalar_one_or_none()
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")

    correct_keys = svc.load_correct_keys(db, [question.id]).get(question.id, [])
    is_right = svc.grade_answer(correct_keys, payload.user_answer)
    svc.record_answer(
        db, _effective_user_id(payload.user_id, user), question.id, payload.user_answer, is_right
    )
    db.commit()

    detail = svc.load_question_details(db, [question.id], payload.lang).get(question.id, {})
    return ok(
        {
            "question_id": question.id,
            "is_right": is_right,
            "correct_keys": correct_keys,
            "explain": detail.get("explain"),
            "user_answer": payload.user_answer,
        }
    )


# ============================================================
# 闯关
# ============================================================
@router.get("/levels")
def list_levels(
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    user_id: str = Query("anonymous", description="用户标识"),
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """闯关关卡列表（按长征时间线派生，含用户进度与解锁状态）。"""
    return ok(svc.derive_levels(db, lang, _effective_user_id(user_id, user)))


@router.post("/level/submit")
def submit_level(
    payload: LevelSubmit,
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """整关提交：服务端重新判分，更新进度并解锁下一关，全部通关自动签发证书。"""
    try:
        result = svc.submit_level(
            db,
            payload.level_key,
            payload.answers,
            _effective_user_id(payload.user_id, user),
            payload.user_name,
            payload.lang,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return ok(result)


# ============================================================
# 错题本 / 统计
# ============================================================
@router.get("/wrongbook")
def get_wrongbook(
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    user_id: str = Query("anonymous", description="用户标识"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """错题本分页：最新一次作答为错的题目（允许展示正确答案与解析）。"""
    return ok(svc.build_wrongbook(db, lang, _effective_user_id(user_id, user), page, page_size))


@router.get("/stats")
def get_stats(
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    user_id: str = Query("anonymous", description="用户标识"),
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """答题统计：作答次数 / 正确率 / 分题型 / 最近记录。"""
    return ok(svc.build_stats(db, lang, _effective_user_id(user_id, user)))


# ============================================================
# 电子证书
# ============================================================
@router.post("/certificate")
def apply_certificate(
    payload: CertificateApply,
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """申请研学电子证书（无作答记录时返回 400）。"""
    if not (payload.user_name or "").strip():
        raise HTTPException(status_code=400, detail="请填写证书署名")
    try:
        cert = svc.issue_certificate(
            db, _effective_user_id(payload.user_id, user), payload.user_name, payload.lang, payload.mode
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return ok(svc.serialize_certificate(cert))


@router.get("/certificate/mine")
def my_certificates(
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    user_id: str = Query("anonymous", description="用户标识"),
    db: Session = Depends(get_db),
    user: SysUser | None = Depends(current_user_optional),
):
    """我的证书列表（倒序）。证书中英双语内容由前端按 lang_code 渲染。"""
    return ok(svc.list_certificates(db, _effective_user_id(user_id, user)))
