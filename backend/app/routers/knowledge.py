"""知识库接口（用户端问答 + 素材摄取 + 采集触发）。

审核红线（《知识库 Schema 约定》§8）：所有页面变更必须经管理员审核后生效，
因此 ``/ingest`` 不再直接写入 ``wiki/``，而是提交到待审区（后台 A07 审核 diff）。
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.common import ok
from app.services.crawler import run_crawl
from app.services.knowledge_wiki import wiki_query

router = APIRouter()


class QueryIn(BaseModel):
    question: str
    lang: str = "zh-CN"


class IngestIn(BaseModel):
    topic: str = Field(default="手动素材", description="主题/分类提示（写入待审标题）")
    title: str
    content: str = Field(min_length=1, description="史料正文")
    source: str = "manual"


@router.post("/query")
def knowledge_query(payload: QueryIn):
    """史实问答：读 index 定位页面 → 钻取全文 → 综合回答（附引用页面）。

    注意：返回结构为 ``{answer, citations}``（历史约定，未使用统一包装）。
    """
    return wiki_query(payload.question, payload.lang)


@router.post("/ingest")
def add_material(payload: IngestIn, db: Session = Depends(get_db)):
    """手动提交素材 → 生成 **待人工审核** 的 wiki 页面变更（不直接生效）。

    - 源文本落盘 ``knowledge-base/raw/ingest/``，并追加 ``crawl_log.md``；
    - LLM 依据 SCHEMA.md 生成/更新页面快照与 unified diff；
    - 管理员在后台 A07 审核通过后才合入 ``wiki/``（驳回则丢弃并保留审计轨迹）。
    """
    from app.services.kb_review import create_review  # 延迟导入，避免循环依赖

    review = create_review(
        db,
        source_name=payload.source,
        title=payload.title or payload.topic,
        text=payload.content,
    )
    return ok(
        {
            "status": "pending_review",
            "review_id": review.id,
            "page_count": review.page_count,
            "pending_dir": review.pending_dir,
            "summary": review.summary,
            "note": "已提交人工审核：请在管理后台 A07 审核 diff，通过后才会合入知识库",
        }
    )


@router.post("/crawl")
def trigger_crawl():
    """触发一次自动采集（同步执行，返回抓取结果明细）。"""
    return {"results": run_crawl()}
