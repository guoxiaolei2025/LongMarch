from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.mysql import LONGTEXT

from app.database import Base
from app.models.base import AuditMixin, LightTimestampMixin, MinimalTimestampMixin


class ExamQuestion(Base, AuditMixin):
    """研学题目主表（exam_question）。"""

    __tablename__ = "exam_question"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    question_type: Mapped[int] = mapped_column(SmallInteger, nullable=False, comment="1单选 2多选 3判断")
    battle_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("long_march_battle.id"), comment="关联战斗，可选")
    person_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("long_march_person.id"), comment="关联人物，可选")
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=1, comment="难度1-3")
    audit_status: Mapped[int] = mapped_column(SmallInteger, nullable=False, comment="0待审核 1已审核 2驳回")


class ExamQuestionLang(Base, LightTimestampMixin):
    """题目多语言（exam_question_lang）。"""

    __tablename__ = "exam_question_lang"
    __table_args__ = (UniqueConstraint("question_id", "lang_code", name="uk_q_lang"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("exam_question.id"), nullable=False)
    lang_code: Mapped[str] = mapped_column(String(16), nullable=False)
    question_title: Mapped[str] = mapped_column(Text, nullable=False, comment="题干")
    answer_explain: Mapped[str | None] = mapped_column(LONGTEXT, comment="答案解析，可跳转史料")


class ExamQuestionOption(Base, MinimalTimestampMixin):
    """题目选项（exam_question_option）。"""

    __tablename__ = "exam_question_option"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("exam_question.id"), nullable=False)
    lang_code: Mapped[str] = mapped_column(String(16), nullable=False)
    option_key: Mapped[str] = mapped_column(String(1), nullable=False, comment="A/B/C/D")
    option_text: Mapped[str] = mapped_column(Text, nullable=False, comment="选项文本")
    is_correct: Mapped[int] = mapped_column(SmallInteger, default=0, comment="0错误 1正确")
    sort: Mapped[int] = mapped_column(Integer, default=0)


class UserExamRecord(Base):
    """用户答题记录（user_exam_record）。"""

    __tablename__ = "user_exam_record"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, comment="用户标识，游客临时ID")
    question_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("exam_question.id"), nullable=False)
    user_answer: Mapped[str | None] = mapped_column(String(128), comment="用户选择答案")
    is_right: Mapped[int | None] = mapped_column(SmallInteger, comment="是否答对0/1")
    create_time: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now())
