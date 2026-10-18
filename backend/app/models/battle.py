from sqlalchemy import BigInteger, Date, ForeignKey, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.mysql import LONGTEXT

from app.database import Base
from app.models.base import FullTimestampMixin, LightTimestampMixin


class LongMarchBattle(Base, FullTimestampMixin):
    """战斗基础信息（long_march_battle）。"""

    __tablename__ = "long_march_battle"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # 关联点位：路线战斗必填；非路线战例（红二/红四/红二十五军等）为空
    node_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("long_march_node.id"),
        nullable=True,
        unique=True,
        comment="关联点位ID（非路线战例为空）",
    )
    battle_name_zh: Mapped[str | None] = mapped_column(
        String(128), comment="战例名称（中文，非路线战例用）"
    )
    battle_name_en: Mapped[str | None] = mapped_column(
        String(128), comment="战例名称（英文）"
    )
    enemy_troop_num: Mapped[str | None] = mapped_column(String(128), comment="敌方人数")
    our_troop_num: Mapped[str | None] = mapped_column(String(128), comment="我方人数")
    enemy_equipment: Mapped[str | None] = mapped_column(Text, comment="敌方装备情况")
    our_equipment: Mapped[str | None] = mapped_column(Text, comment="我方装备情况")
    battle_start_date: Mapped[Date | None] = mapped_column(Date, comment="战斗开始日期")
    battle_end_date: Mapped[Date | None] = mapped_column(Date, comment="战斗结束日期")
    enable: Mapped[int] = mapped_column(default=1)

    battle_langs: Mapped[list["LongMarchBattleLang"]] = relationship(back_populates="battle")


class LongMarchBattleLang(Base, LightTimestampMixin):
    """战斗多语言详情（long_march_battle_lang）。"""

    __tablename__ = "long_march_battle_lang"
    __table_args__ = (UniqueConstraint("battle_id", "lang_code", name="uk_battle_lang"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    battle_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("long_march_battle.id"), nullable=False)
    lang_code: Mapped[str] = mapped_column(String(16), nullable=False)
    story_summary: Mapped[str] = mapped_column(Text, nullable=False, comment="战斗故事梗概")
    battle_process: Mapped[str] = mapped_column(LONGTEXT, nullable=False, comment="战斗详细过程")
    battle_significance: Mapped[str] = mapped_column(LONGTEXT, nullable=False, comment="长征中历史作用与意义")

    battle: Mapped[LongMarchBattle] = relationship(back_populates="battle_langs")


class LongMarchPoem(Base, LightTimestampMixin):
    """长征诗词（long_march_poem）：关联战斗节点与语音素材。"""

    __tablename__ = "long_march_poem"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    battle_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("long_march_battle.id"), comment="关联战斗ID，可为null")
    lang_code: Mapped[str] = mapped_column(String(16), nullable=False)
    poem_title: Mapped[str] = mapped_column(String(255), nullable=False, comment="诗词标题")
    poem_content: Mapped[str] = mapped_column(LONGTEXT, nullable=False, comment="诗词正文")
    poem_note: Mapped[str | None] = mapped_column(Text, comment="注释解读")
    audio_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("resource_asset.id"), comment="关联语音素材ID")
    enable: Mapped[int] = mapped_column(default=1)
