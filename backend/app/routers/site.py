"""站点公开配置：供前台读取站点名称/页脚/证书标题等（无需登录）。

数据来自 sys_config（A09 系统设置页维护），缺失时使用内置默认值。
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.config import SysConfig
from app.schemas.common import ok

router = APIRouter()

DEFAULTS: dict[str, str] = {
    "site.name.zh": "红军长征足迹数字展",
    "site.name.en": "Long March Digital Exhibition",
    "site.footer.zh": "史料来源：中央党史和文献研究院、中国军网（解放军报）等权威公开史料",
    "site.footer.en": "Sources: authoritative public materials from Party history and PLA official media",
    "exam.pass_score": "80",
    "exam.certificate.title.zh": "红军长征研学电子证书",
    "exam.certificate.title.en": "Long March Study E-Certificate",
}


def load_config(db: Session) -> dict[str, str]:
    """读取全部系统配置（带默认值兜底）。"""
    rows = db.execute(
        select(SysConfig).where(SysConfig.is_deleted == 0)
    ).scalars().all()
    values = dict(DEFAULTS)
    for row in rows:
        if row.cfg_value is not None:
            values[row.cfg_key] = row.cfg_value
    return values


@router.get("/config")
def public_config(db: Session = Depends(get_db)):
    """站点公开配置（前台使用）。"""
    values = load_config(db)
    try:
        pass_score = int(values.get("exam.pass_score", "80"))
    except (TypeError, ValueError):
        pass_score = 80
    return ok(
        {
            "name_zh": values["site.name.zh"],
            "name_en": values["site.name.en"],
            "footer_zh": values["site.footer.zh"],
            "footer_en": values["site.footer.en"],
            "pass_score": pass_score,
            "cert_title_zh": values["exam.certificate.title.zh"],
            "cert_title_en": values["exam.certificate.title.en"],
        }
    )
