from datetime import datetime

from sqlalchemy import BigInteger, DateTime, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import LightTimestampMixin


class SysAdmin(Base, LightTimestampMixin):
    """后台管理员（sys_admin）。"""

    __tablename__ = "sys_admin"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    real_name: Mapped[str | None] = mapped_column(String(64))
    role: Mapped[int] = mapped_column(SmallInteger, nullable=False, comment="1超级管理员 2素材审核管理员")
    enable: Mapped[int] = mapped_column(SmallInteger, default=1)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)
