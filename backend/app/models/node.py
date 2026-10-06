from decimal import Decimal

from sqlalchemy import BigInteger, DECIMAL, ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import FullTimestampMixin, LightTimestampMixin


class LongMarchNode(Base, FullTimestampMixin):
    """地图点位（long_march_node）：起点 / 战斗 / 终点。"""

    __tablename__ = "long_march_node"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    node_type: Mapped[int] = mapped_column(SmallInteger, nullable=False, comment="节点类型：1起点 2战斗 3终点")
    node_sort: Mapped[int] = mapped_column(Integer, nullable=False, comment="时间顺序，路线动画播放顺序")
    longitude: Mapped[Decimal] = mapped_column(DECIMAL(12, 8), nullable=False, comment="经度")
    latitude: Mapped[Decimal] = mapped_column(DECIMAL(12, 8), nullable=False, comment="纬度")
    icon_key: Mapped[str | None] = mapped_column(String(64), comment="地图点位图标标识")
    enable: Mapped[int] = mapped_column(SmallInteger, default=1, comment="是否启用：0禁用 1启用")

    node_langs: Mapped[list["LongMarchNodeLang"]] = relationship(back_populates="node")


class LongMarchNodeLang(Base, LightTimestampMixin):
    """点位多语言文本（long_march_node_lang）。"""

    __tablename__ = "long_march_node_lang"
    __table_args__ = (UniqueConstraint("node_id", "lang_code", name="uk_node_lang"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    node_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("long_march_node.id"), nullable=False)
    lang_code: Mapped[str] = mapped_column(String(16), nullable=False, comment="语言编码：zh-CN / en-US")
    node_name: Mapped[str] = mapped_column(String(255), nullable=False, comment="点位名称")
    brief_desc: Mapped[str | None] = mapped_column(Text, comment="点位简短简介")

    node: Mapped[LongMarchNode] = relationship(back_populates="node_langs")
