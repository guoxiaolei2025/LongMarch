from sqlalchemy import BigInteger, ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import AuditMixin, MinimalTimestampMixin


class ResourceAsset(Base, AuditMixin):
    """素材资源（resource_asset）：统一管理图片/音频/视频。"""

    __tablename__ = "resource_asset"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    asset_type: Mapped[int] = mapped_column(SmallInteger, nullable=False, comment="1图片 2音频 3视频")
    asset_url: Mapped[str] = mapped_column(String(1024), nullable=False, comment="素材访问地址")
    asset_name: Mapped[str | None] = mapped_column(String(255), comment="素材名称")
    copyright_desc: Mapped[str | None] = mapped_column(Text, comment="版权说明，来源标注")
    audit_status: Mapped[int] = mapped_column(SmallInteger, nullable=False, comment="0待审核 1审核通过 2驳回")
    file_size: Mapped[int | None] = mapped_column(BigInteger, comment="文件大小byte")
    duration: Mapped[int | None] = mapped_column(Integer, comment="音视频时长，单位秒")
    # 双语标题与说明（视频片段/图片在战斗详情中按语言展示）
    name_zh: Mapped[str | None] = mapped_column(String(255), comment="中文标题")
    name_en: Mapped[str | None] = mapped_column(String(255), comment="英文标题")
    desc_zh: Mapped[str | None] = mapped_column(Text, comment="中文说明")
    desc_en: Mapped[str | None] = mapped_column(Text, comment="英文说明")
    # 双语字幕（WebVTT 文件地址，视频素材使用）
    subtitle_zh_url: Mapped[str | None] = mapped_column(String(512), comment="中文字幕地址")
    subtitle_en_url: Mapped[str | None] = mapped_column(String(512), comment="英文字幕地址")


class BattleResourceRel(Base, MinimalTimestampMixin):
    """战斗素材关联（battle_resource_rel）。"""

    __tablename__ = "battle_resource_rel"
    __table_args__ = (UniqueConstraint("battle_id", "asset_id", "rel_type", name="uk_battle_asset"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    battle_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("long_march_battle.id"), nullable=False)
    asset_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("resource_asset.id"), nullable=False)
    rel_type: Mapped[int] = mapped_column(SmallInteger, nullable=False, comment="1历史图片 2战斗讲解音频 3影视片段视频")
    sort: Mapped[int] = mapped_column(Integer, default=0, comment="排序")
