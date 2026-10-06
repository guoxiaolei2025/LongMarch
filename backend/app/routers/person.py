from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.battle import LongMarchBattle
from app.models.node import LongMarchNode, LongMarchNodeLang
from app.models.person import LongMarchPerson, LongMarchPersonBattleRel, LongMarchPersonLang
from app.schemas.common import ok

router = APIRouter()

# 职务/部队/籍贯中英映射
DUTY_EN = {
    '中共中央政治局常委、前敌总指挥': 'Standing Committee Member, CCP Politburo',
    '红军总政委': 'General Political Commissar',
    '红军总司令': 'Commander-in-Chief of the Red Army',
    '红三军团军团长': '3rd Army Corps Commander',
    '红军总参谋长、先遣队司令': 'Chief of Staff / Vanguard Commander',
    '红一军团政治委员': '1st Army Corps Commissar',
    '红军前敌总指挥部参谋长': 'Front Command Chief of Staff',
    '中共中央总书记（遵义会议后负总责）': 'General Secretary, CCP Central Committee',
    '红军总政治部主任': 'Director, General Political Department',
    '红一军团军团长': '1st Army Corps Commander',
    '总指挥': 'Commander-in-Chief',
    '总政委': 'Political Commissar',
    '司令员': 'Commander',
    '政治委员': 'Political Commissar',
    '军长': 'Army Commander',
    '政委': 'Commissar',
    '军团长': 'Army Corps Commander',
    '参谋长': 'Chief of Staff',
}
TROOP_EN = {
    '红一方面军': 'First Front Army',
    '红二方面军': 'Second Front Army',
    '红四方面军': 'Fourth Front Army',
    '中央红军': 'Central Red Army',
    '红三军团': '3rd Army Corps',
    '红一军团': '1st Army Corps',
    '红五军团': '5th Army Corps',
    '红九军团': '9th Army Corps',
    '红军总司令部': 'Red Army HQ',
    '军委纵队': 'Military Commission Column',
}
NATIVE_EN = {
    '湖南湘潭': 'Xiangtan, Hunan',
    '江苏淮安': "Huai'an, Jiangsu",
    '四川仪陇': 'Yilong, Sichuan',
    '四川开县（今重庆开州）': 'Kai County, Sichuan (now Kaizhou, Chongqing)',
    '重庆江津': 'Jiangjin, Chongqing',
    '广东梅县': 'Mei County, Guangdong',
    '江苏南汇（今上海）': 'Nanhui, Jiangsu (now Shanghai)',
    '安徽泾县': 'Jing County, Anhui',
    '湖北黄冈': 'Huanggang, Hubei',
}

def tr_duty(v, lang):
    if lang == 'en-US' and v:
        return DUTY_EN.get(v, v)
    return v

def tr_troop(v, lang):
    if lang == 'en-US' and v:
        return TROOP_EN.get(v, v)
    return v

def tr_native(v, lang):
    if lang == 'en-US' and v:
        return NATIVE_EN.get(v, v)
    return v


@router.get("/list")
def list_persons(
    lang: str = Query("zh-CN"),
    # keyword / troop / duty 为通用列表筛选参数（当前前端未使用：人物仅 10 位，
    # 按产品要求取消了人物专题的筛选/搜索界面；如需恢复筛选 UI，可直接复用这些参数）
    keyword: str | None = Query(None, description="姓名关键词"),
    troop: str | None = Query(None, description="所属部队筛选"),
    duty: str | None = Query(None, description="职务筛选"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """人物列表：分页 / 筛选 / 搜索。"""
    stmt = (
        select(LongMarchPerson, LongMarchPersonLang)
        .join(
            LongMarchPersonLang,
            (LongMarchPersonLang.person_id == LongMarchPerson.id)
            & (LongMarchPersonLang.lang_code == lang),
        )
        .where(LongMarchPerson.is_deleted == 0, LongMarchPerson.enable == 1)
    )
    if troop:
        stmt = stmt.where(LongMarchPerson.troop == troop)
    if duty:
        stmt = stmt.where(LongMarchPerson.duty == duty)
    if keyword:
        stmt = stmt.where(LongMarchPersonLang.person_name.like(f"%{keyword}%"))

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()

    items = [
        {
            "id": p.id,
            "name": pl.person_name,
            "avatar_url": p.avatar_url,
            "duty": tr_duty(p.duty, lang),
            "troop": tr_troop(p.troop, lang),
            "birth_date": p.birth_date,
        }
        for p, pl in rows
    ]
    return ok({"list": items, "total": total})


@router.get("/{person_id}")
def get_person_detail(
    person_id: int,
    lang: str = Query("zh-CN"),
    db: Session = Depends(get_db),
):
    """人物详情。"""
    person = db.execute(
        select(LongMarchPerson).where(
            LongMarchPerson.id == person_id,
            LongMarchPerson.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if person is None:
        raise HTTPException(status_code=404, detail="person not found")

    detail = db.execute(
        select(LongMarchPersonLang).where(
            LongMarchPersonLang.person_id == person_id,
            LongMarchPersonLang.lang_code == lang,
            LongMarchPersonLang.is_deleted == 0,
        )
    ).scalar_one_or_none()

    # 关联战斗（人物详情 → 战斗跳转入口）
    related = db.execute(
        select(LongMarchBattle.id, LongMarchBattle.node_id, LongMarchNodeLang.node_name)
        .join(LongMarchPersonBattleRel, LongMarchPersonBattleRel.battle_id == LongMarchBattle.id)
        .join(LongMarchNode, LongMarchNode.id == LongMarchBattle.node_id)
        .join(
            LongMarchNodeLang,
            (LongMarchNodeLang.node_id == LongMarchNode.id)
            & (LongMarchNodeLang.lang_code == lang),
        )
        .where(
            LongMarchPersonBattleRel.person_id == person_id,
            LongMarchPersonBattleRel.is_deleted == 0,
            LongMarchBattle.is_deleted == 0,
        )
        .order_by(LongMarchNode.node_sort)
    ).all()

    return ok(
        {
            "id": person.id,
            "avatar_url": person.avatar_url,
            "birth_date": person.birth_date,
            "native_place": tr_native(person.native_place, lang),
            "duty": tr_duty(person.duty, lang),
            "troop": tr_troop(person.troop, lang),
            "name": detail.person_name if detail else None,
            "life_brief": detail.life_brief if detail else None,
            "march_story": detail.march_story if detail else None,
            "history_evaluation": detail.history_evaluation if detail else None,
            "battles": [
                {"id": bid, "node_id": node_id, "name": node_name}
                for bid, node_id, node_name in related
            ],
        }
    )
