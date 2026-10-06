from decimal import Decimal

from pydantic import BaseModel


class NodeOut(BaseModel):
    """地图点位输出（含当前语言名称/简介）。"""

    id: int
    node_type: int
    node_sort: int
    longitude: Decimal
    latitude: Decimal
    icon_key: str | None = None
    name: str | None = None
    brief: str | None = None

    model_config = {"from_attributes": True}
