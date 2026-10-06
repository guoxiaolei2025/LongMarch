from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import AuditMixin


class KnowledgeCrawlTask(Base, AuditMixin):
    """LLM 知识库采集任务（knowledge_crawl_task）。"""

    __tablename__ = "knowledge_crawl_task"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False, comment="权威史料来源地址")
    source_name: Mapped[str | None] = mapped_column(String(255), comment="来源名称：党史网/学习强国等")
    task_status: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, comment="0待执行 1采集中 2待人工审核 3已生效 4驳回"
    )
    conflict_alert: Mapped[int] = mapped_column(
        SmallInteger, default=0, comment="0无冲突 1发现史实冲突，需要人工复核"
    )
    crawl_result: Mapped[str | None] = mapped_column(Text, comment="LLM 摄取后生成的 wiki 页面摘要/变更说明")


class KnowledgeReview(Base, AuditMixin):
    """知识库摄取待审核变更（knowledge_review）。

    摄取流程：raw 史料 → LLM 生成/更新页面 → 快照写入 pending 目录并生成 diff
    → 管理员审核（通过则合入 wiki/，驳回则丢弃）→ 状态流转。
    """

    __tablename__ = "knowledge_review"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("knowledge_crawl_task.id"), comment="关联采集任务"
    )
    source_url: Mapped[str | None] = mapped_column(String(1024))
    source_name: Mapped[str | None] = mapped_column(String(255))
    title: Mapped[str | None] = mapped_column(String(255))
    summary: Mapped[str | None] = mapped_column(Text, comment="变更摘要")
    diff_text: Mapped[str | None] = mapped_column(LONGTEXT, comment="unified diff 文本")
    pending_dir: Mapped[str | None] = mapped_column(String(255), comment="待审快照目录")
    page_count: Mapped[int] = mapped_column(Integer, default=0, comment="涉及页面数")
    status: Mapped[int] = mapped_column(
        SmallInteger, default=0, comment="0待审核 1已通过 2已驳回"
    )
    reviewer: Mapped[str | None] = mapped_column(String(64))
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
