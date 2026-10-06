from sqlalchemy import BigInteger, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.mysql import LONGTEXT

from app.database import Base
from app.models.base import FullTimestampMixin, LightTimestampMixin, MinimalTimestampMixin


class LongMarchPerson(Base, FullTimestampMixin):
    """长征人物（long_march_person）。"""

    __tablename__ = "long_march_person"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), comment="人物肖像图片地址")
    birth_date: Mapped[str | None] = mapped_column(String(64), comment="生卒年月")
    native_place: Mapped[str | None] = mapped_column(String(255), comment="籍贯")
    duty: Mapped[str | None] = mapped_column(String(128), comment="职务")
    troop: Mapped[str | None] = mapped_column(String(255), comment="所属部队")
    enable: Mapped[int] = mapped_column(default=1)

    person_langs: Mapped[list["LongMarchPersonLang"]] = relationship(back_populates="person")


class LongMarchPersonLang(Base, LightTimestampMixin):
    """人物多语言文本（long_march_person_lang）。"""

    __tablename__ = "long_march_person_lang"
    __table_args__ = (UniqueConstraint("person_id", "lang_code", name="uk_person_lang"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("long_march_person.id"), nullable=False)
    lang_code: Mapped[str] = mapped_column(String(16), nullable=False)
    person_name: Mapped[str] = mapped_column(String(255), nullable=False)
    life_brief: Mapped[str | None] = mapped_column(LONGTEXT, comment="生平简介")
    march_story: Mapped[str | None] = mapped_column(LONGTEXT, comment="长征期间事迹")
    history_evaluation: Mapped[str | None] = mapped_column(Text, comment="历史评价")

    person: Mapped[LongMarchPerson] = relationship(back_populates="person_langs")


class LongMarchPersonBattleRel(Base, MinimalTimestampMixin):
    """人物-战斗关联（long_march_person_battle_rel）：多对多。"""

    __tablename__ = "long_march_person_battle_rel"
    __table_args__ = (UniqueConstraint("person_id", "battle_id", name="uk_person_battle"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("long_march_person.id"), nullable=False)
    battle_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("long_march_battle.id"), nullable=False)
