from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.node import LongMarchNode, LongMarchNodeLang
from app.schemas.common import ok
from app.schemas.map import NodeOut

router = APIRouter()


@router.get("/nodes")
def list_nodes(
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    db: Session = Depends(get_db),
):
    """获取所有地图点位（含名称/简介），按 node_sort 排序。"""
    rows = db.execute(
        select(LongMarchNode, LongMarchNodeLang)
        .join(
            LongMarchNodeLang,
            (LongMarchNodeLang.node_id == LongMarchNode.id)
            & (LongMarchNodeLang.lang_code == lang),
        )
        .where(LongMarchNode.is_deleted == 0, LongMarchNode.enable == 1)
        .order_by(LongMarchNode.node_sort)
    ).all()

    nodes = [
        NodeOut(
            id=n.id,
            node_type=n.node_type,
            node_sort=n.node_sort,
            longitude=n.longitude,
            latitude=n.latitude,
            icon_key=n.icon_key,
            name=ln.node_name,
            brief=ln.brief_desc,
        )
        for n, ln in rows
    ]
    return ok(nodes)
