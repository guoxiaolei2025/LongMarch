from sqlalchemy import BigInteger, String
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import AuditMixin


class SysConfig(Base, AuditMixin):
    """系统配置（sys_config）：基础配置 + 多语言文本维护（A09）。"""

    __tablename__ = "sys_config"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cfg_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    cfg_value: Mapped[str | None] = mapped_column(LONGTEXT)
    remark: Mapped[str | None] = mapped_column(String(255))
