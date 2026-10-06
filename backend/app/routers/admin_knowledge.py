"""管理后台 - 知识库管理（A07：采集任务 / 人工审核 diff / 史实 Lint）。

挂载方式：``app.include_router(admin_knowledge.router, prefix="/api/admin")``。

端点：
- GET  /knowledge/tasks                 采集任务分页（status 过滤）
- POST /knowledge/tasks                 建采集任务（可选同步执行 LLM 摄取，生成待审变更）
- GET  /knowledge/reviews               待审变更分页（列表不返回 diff_text，避免响应过大）
- GET  /knowledge/reviews/{id}          待审变更详情（含 diff_text 全文）
- POST /knowledge/reviews/{id}/approve  审核通过：快照合入 wiki/ + log.md + index.md
- POST /knowledge/reviews/{id}/reject   审核驳回：快照移入 .rejected/，理由必填
- POST /knowledge/lint                  执行知识库 Lint（结构 + LLM 语义检查）

约定：成功返回 ``ok(data)``；失败抛 ``HTTPException(状态码, 中文提示)``。
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import require_admin
from app.database import get_db
from app.models.knowledge import KnowledgeCrawlTask, KnowledgeReview
from app.models.user import SysUser
from app.schemas.common import ok
from app.services import kb_lint, kb_review

router = APIRouter()


# ------------------------------------------------------------
# 请求体
# ------------------------------------------------------------
class CreateTaskIn(BaseModel):
    source_url: str = Field(min_length=1, max_length=1024)
    source_name: str | None = Field(default=None, max_length=255)
    title: str | None = Field(default=None, max_length=255)
    text: str | None = None
    run_ingest: bool = True


class ReviewNoteIn(BaseModel):
    note: str | None = None


# ------------------------------------------------------------
# 序列化
# ------------------------------------------------------------
def _iso(value: date | datetime | None) -> str | None:
    """日期/时间转 ISO 字符串（前端 types.ts 约定为 string）。"""
    return value.isoformat() if value is not None else None


def task_out(task: KnowledgeCrawlTask) -> dict:
    """KnowledgeTask 结构（见 frontend/src/types.ts）。"""
    return {
        "id": task.id,
        "source_url": task.source_url,
        "source_name": task.source_name,
        "task_status": task.task_status,
        "conflict_alert": task.conflict_alert,
        "crawl_result": task.crawl_result,
        "created_at": _iso(task.created_at),
    }


def review_out(review: KnowledgeReview, *, with_diff: bool = False) -> dict:
    """KnowledgeReview 结构（with_diff=False 时不返回 diff_text）。"""
    data = {
        "id": review.id,
        "task_id": review.task_id,
        "source_url": review.source_url,
        "source_name": review.source_name,
        "title": review.title,
        "summary": review.summary,
        "pending_dir": review.pending_dir,
        "page_count": review.page_count,
        "status": review.status,
        "reviewer": review.reviewer,
        "review_note": review.review_note,
        "reviewed_at": _iso(review.reviewed_at),
        "created_at": _iso(review.created_at),
    }
    if with_diff:
        data["diff_text"] = review.diff_text
    return data


def _reviewer_name(user: SysUser) -> str:
    return (user.nickname or user.username or f"u{user.id}")[:64]


def _mark_task_failed(db: Session, task_id: int, message: str) -> None:
    """摄取失败：回滚未完成事务后把任务置为 4（驳回）并记录错误。"""
    db.rollback()
    task = db.get(KnowledgeCrawlTask, task_id)
    if task is None:
        return
    task.task_status = 4
    task.crawl_result = (message or "摄取失败")[:2000]
    db.commit()


# ------------------------------------------------------------
# 采集任务
# ------------------------------------------------------------
@router.get("/knowledge/tasks")
def list_tasks(
    status: int | None = Query(None, description="0待执行 1采集中 2待人工审核 3已生效 4驳回"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """采集任务分页列表。"""
    stmt = select(KnowledgeCrawlTask).where(KnowledgeCrawlTask.is_deleted == 0)
    if status is not None:
        stmt = stmt.where(KnowledgeCrawlTask.task_status == status)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(KnowledgeCrawlTask.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return ok({"list": [task_out(t) for t in rows], "total": total})


@router.post("/knowledge/tasks")
def create_task(
    payload: CreateTaskIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """新建采集任务；``run_ingest=True`` 时同步执行 LLM 摄取并生成待审变更。"""
    source_url = (payload.source_url or "").strip()
    if not source_url:
        raise HTTPException(status_code=400, detail="source_url 不能为空")

    task = KnowledgeCrawlTask(
        source_url=source_url,
        source_name=(payload.source_name or "").strip() or None,
        task_status=0,
        conflict_alert=0,
        created_by=user.username,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    if not payload.run_ingest:
        return ok({"task": task_out(task), "review": None}, message="采集任务已创建")

    try:
        review = kb_review.create_review(
            db,
            source_url=source_url,
            source_name=payload.source_name,
            title=payload.title,
            text=payload.text,
            task_id=task.id,
            created_by=user.username,
        )
    except HTTPException as exc:
        _mark_task_failed(db, task.id, str(exc.detail))
        raise HTTPException(status_code=503, detail=str(exc.detail)) from exc
    except Exception as exc:  # 兜底：任何摄取异常都落到任务状态 4
        _mark_task_failed(db, task.id, f"LLM 摄取失败：{exc}")
        raise HTTPException(status_code=503, detail=f"LLM 摄取失败：{exc}") from exc

    task.task_status = 2  # 待人工审核
    task.crawl_result = review.summary
    task.conflict_alert = 0
    db.commit()
    db.refresh(task)
    return ok(
        {"task": task_out(task), "review": review_out(review, with_diff=True)},
        message="摄取完成，待人工审核",
    )


# ------------------------------------------------------------
# 待审变更（人工审核 diff）
# ------------------------------------------------------------
@router.get("/knowledge/reviews")
def list_reviews(
    status: int | None = Query(None, description="0待审核 1已通过 2已驳回"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """待审变更分页列表（不返回 diff_text，避免响应过大）。"""
    stmt = select(KnowledgeReview).where(KnowledgeReview.is_deleted == 0)
    if status is not None:
        stmt = stmt.where(KnowledgeReview.status == status)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(KnowledgeReview.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return ok({"list": [review_out(r) for r in rows], "total": total})


def _get_review(db: Session, review_id: int) -> KnowledgeReview:
    review = db.get(KnowledgeReview, review_id)
    if review is None or review.is_deleted:
        raise HTTPException(status_code=404, detail="审核记录不存在")
    return review


@router.get("/knowledge/reviews/{review_id}")
def get_review(
    review_id: int,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """待审变更详情（含 diff_text 全文）。"""
    return ok(review_out(_get_review(db, review_id), with_diff=True))


@router.post("/knowledge/reviews/{review_id}/approve")
def approve_review(
    review_id: int,
    payload: ReviewNoteIn | None = None,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """审核通过：快照合入 wiki/，追加 log.md 并补齐 index.md 条目。"""
    review = _get_review(db, review_id)
    note = payload.note if payload else None
    review = kb_review.approve_review(db, review, reviewer=_reviewer_name(user), note=note)
    return ok(review_out(review, with_diff=True), message="审核通过，页面已生效")


@router.post("/knowledge/reviews/{review_id}/reject")
def reject_review(
    review_id: int,
    payload: ReviewNoteIn | None = None,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """审核驳回：理由必填，快照移入 .rejected/ 保留审计轨迹。"""
    review = _get_review(db, review_id)
    note = payload.note if payload else None
    review = kb_review.reject_review(db, review, reviewer=_reviewer_name(user), note=note)
    return ok(review_out(review, with_diff=True), message="已驳回")


# ------------------------------------------------------------
# 史实校验 Lint
# ------------------------------------------------------------
@router.post("/knowledge/lint")
def run_lint(
    with_llm: bool = Query(True, description="是否执行 LLM 语义检查"),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """执行知识库 Lint（同步，允许耗时 30~90s），返回 LintReport。"""
    report = kb_lint.lint_wiki(db, with_llm=with_llm)
    return ok(report, message="Lint 完成")


__all__ = ["router"]
