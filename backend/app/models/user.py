from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    DateTime,
    DECIMAL,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import LightTimestampMixin


class SysUser(Base, LightTimestampMixin):
    """用户账号（sys_user）：管理员 / 讲师 / 研学学习者统一账号体系。"""

    __tablename__ = "sys_user"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    nickname: Mapped[str | None] = mapped_column(String(64))
    role: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=3, comment="1管理员 2讲师 3研学学习者"
    )
    enable: Mapped[int] = mapped_column(SmallInteger, default=1)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)


class UserExamProgress(Base, LightTimestampMixin):
    """用户闯关进度（user_exam_progress）。"""

    __tablename__ = "user_exam_progress"
    __table_args__ = (UniqueConstraint("user_id", "level_key", name="uk_user_level"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="用户标识")
    level_key: Mapped[str] = mapped_column(String(64), nullable=False, comment="关卡标识")
    status: Mapped[int] = mapped_column(
        SmallInteger, default=0, comment="0未解锁 1已解锁 2已通关"
    )
    best_score: Mapped[int] = mapped_column(Integer, default=0, comment="最好成绩（答对题数）")
    total: Mapped[int] = mapped_column(Integer, default=0, comment="关卡题目总数")
    passed_at: Mapped[datetime | None] = mapped_column(DateTime)


class ExamCertificate(Base, LightTimestampMixin):
    """研学电子证书（exam_certificate）。"""

    __tablename__ = "exam_certificate"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cert_no: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    user_name: Mapped[str | None] = mapped_column(String(64))
    lang_code: Mapped[str] = mapped_column(String(16), default="zh-CN")
    mode: Mapped[str] = mapped_column(String(32), default="level", comment="level闯关 practice练习")
    total_score: Mapped[int] = mapped_column(Integer, default=0)
    total_questions: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[Decimal | None] = mapped_column(DECIMAL(5, 2), comment="正确率百分比")
    levels_passed: Mapped[int] = mapped_column(Integer, default=0)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime)
