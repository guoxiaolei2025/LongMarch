from datetime import datetime

from sqlalchemy import DateTime, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column


class FullTimestampMixin:
    """全量公共字段：主数据表（node/battle/person）。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )
    created_by: Mapped[str | None] = mapped_column(String(64), comment="创建管理员账号")
    updated_by: Mapped[str | None] = mapped_column(String(64), comment="更新管理员账号")
    is_deleted: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default="0", comment="逻辑删除：0未删除 1已删除"
    )


class AuditMixin:
    """有创建人、无更新人：exam_question / knowledge_crawl_task / resource_asset。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )
    created_by: Mapped[str | None] = mapped_column(String(64), comment="创建管理员账号")
    is_deleted: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default="0", comment="逻辑删除：0未删除 1已删除"
    )


class LightTimestampMixin:
    """轻量公共字段：多语言表 / 诗词 / 管理员。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间"
    )
    is_deleted: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default="0", comment="逻辑删除：0未删除 1已删除"
    )


class MinimalTimestampMixin:
    """最轻公共字段：纯关联表 / 选项表。"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), comment="创建时间"
    )
    is_deleted: Mapped[int] = mapped_column(
        SmallInteger, default=0, server_default="0", comment="逻辑删除：0未删除 1已删除"
    )
