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
    # 知识库导入人物（33 位）新增的长征时期职务
    '红二方面军政治委员': 'Political Commissar, 2nd Front Army',
    '红二方面军总指挥': 'Commander-in-Chief, 2nd Front Army',
    '红三军团政治委员': 'Political Commissar, 3rd Army Corps',
    '红三军团政治部主任': 'Director, Political Department, 3rd Army Corps',
    '红三军团代理政治部主任': 'Acting Director, Political Department, 3rd Army Corps',
    '红三军团第四师政治委员': 'Political Commissar, 4th Division, 3rd Army Corps',
    '红三军团第五师师长': 'Commander, 5th Division, 3rd Army Corps',
    '红一军团参谋长': 'Chief of Staff, 1st Army Corps',
    '红一军团政治部组织部部长': 'Director, Organization Dept., Political Department, 1st Army Corps',
    '红四方面军副总指挥': 'Deputy Commander, 4th Front Army',
    '红四方面军第三十军政治委员': 'Political Commissar, 30th Army, 4th Front Army',
    '红五军团中央代表': 'CCP Central Committee Representative to the 5th Army Corps',
    '红九军团军团长': 'Commander, 9th Army Corps',
    '红十军团军政委员会主席': 'Chairman, Military & Political Committee, 10th Army Corps',
    '红十五军团副军团长兼参谋长': 'Deputy Commander & Chief of Staff, 15th Army Corps',
    '红二十五军军长': 'Commander, 25th Army',
    '红二十九军军长': 'Commander, 29th Army',
    '红军前敌总指挥部总指挥': 'Commander-in-Chief, Red Army Front Command',
    '红军先遣队参谋长': 'Chief of Staff, Red Army Advance Detachment',
    '中央军委副参谋长兼作战局局长': 'Deputy Chief of Staff, CMC & Director of Operations',
    '中共中央秘书长': 'Secretary-General, CCP Central Committee',
    '中共中央分局委员、中央政府办事处主任': 'Member, CCP Central Committee Branch Bureau; Director, Central Government Office',
    '干部团团长': 'Commander, Cadre Regiment',
    '中央军委干部团上级干部队队长、红三军团参谋长': 'Senior Cadre Detachment Commander, CMC Cadre Regiment; 3rd Army Corps Chief of Staff',
    # 长征重要人物补充（第 8 轮）
    '中共中央总负责人（遵义会议前）': 'General Leader of the CPC Central Committee (before the Zunyi Conference)',
    '共产国际驻中共中央军事顾问': 'Military Adviser of the Comintern to the CPC Central Committee',
    '红军总政治委员': 'General Political Commissar of the Red Army',
    '红四方面军政治委员': 'Political Commissar, Fourth Front Army',
    '红六军团军团长、红二方面军副总指挥': 'Commander, 6th Army Corps; Deputy Commander-in-Chief, 2nd Front Army',
    '红六军团政治委员': 'Political Commissar, 6th Army Corps',
    '红二方面军副政治委员': 'Deputy Political Commissar, 2nd Front Army',
    '红二十五军军长、红十五军团政治委员': 'Commander, 25th Army; Political Commissar, 15th Army Corps',
    '红二十五军政治委员': 'Political Commissar, 25th Army',
    '红五军团军团长': 'Commander, 5th Army Corps',
    '红五军团第三十四师师长': 'Commander, 34th Division, 5th Army Corps',
    '红三军团参谋长': 'Chief of Staff, 3rd Army Corps',
    '红一军团第二师第四团政治委员': 'Political Commissar, 4th Regiment, 2nd Division, 1st Army Corps',
    '红一军团第一师第一团团长': 'Commander, 1st Regiment, 1st Division, 1st Army Corps',
    # 长征重要人物补充·第二批（第 9 轮）
    '红军总政治部副主任、红三军团政治委员': 'Deputy Director, Red Army General Political Department; Political Commissar, 3rd Army Corps',
    '红九军团政治委员': 'Political Commissar, 9th Army Corps',
    '中央军委干部团政治委员': 'Political Commissar, CMC Cadre Regiment',
    '中央政治局候补委员、国家政治保卫局局长': 'Alternate Member, CCP Politburo; Director, State Political Security Bureau',
    '中央政治局候补委员、红九军团中央代表': 'Alternate Member, CCP Politburo; CPC Central Committee Representative to the 9th Army Corps',
    '中央军委第二野战纵队司令员': 'Commander, Second Field Column, Central Military Commission',
    '中华苏维埃共和国教育人民委员部副部长（随军委纵队长征）': 'Deputy Minister of Education, Chinese Soviet Republic (marching with the CMC Column)',
    '干部休养连党总支书记': 'Party General Branch Secretary, Cadre Convalescent Company',
    '红军总供给部部长、没收征发委员会主任': 'Director, Red Army General Supply Department; Chairman, Confiscation Committee',
    '中央政府秘书长兼内务部部长': 'Secretary-General of the Central Government and Minister of Internal Affairs',
    '红军总部直属队政治指导员': 'Political Instructor, Headquarters Directly Subordinate Units',
    '中央工作团成员（随军委第二野战纵队）': 'Member, Central Work Team (with the Second Field Column, CMC)',
    '随中央红军长征（女红军）': 'Marched with the Central Red Army (woman Red Army soldier)',
    '红三军团第四师师长': 'Commander, 4th Division, 3rd Army Corps',
    '红一军团第二师第四团团长': 'Commander, 4th Regiment, 2nd Division, 1st Army Corps',
    '红一军团第一师第一团第一营营长': 'Commander, 1st Battalion, 1st Regiment, 1st Division, 1st Army Corps',
    '红三军团第四师第十团政治委员': 'Political Commissar, 10th Regiment, 4th Division, 3rd Army Corps',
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
    # 知识库导入人物（33 位）新增籍贯
    '湖南湘乡': 'Xiangxiang, Hunan',
    '四川乐至': 'Lezhi, Sichuan',
    '江苏青浦（今上海）': 'Qingpu, Jiangsu (now Shanghai)',
    '四川广安': "Guang'an, Sichuan",
    '江西弋阳': 'Yiyang, Jiangxi',
    '湖南桑植': 'Sangzhi, Hunan',
    '湖南永兴': 'Yongxing, Hunan',
    '湖北红安': "Hong'an, Hubei",
    '湖南宁乡': 'Ningxiang, Hunan',
    '陕西保安（今志丹）': "Bao'an, Shaanxi (now Zhidan)",
    '云南彝良': 'Yiliang, Yunnan',
    '湖南衡山（今衡东）': 'Hengshan, Hunan (now Hengdong)',
    '四川南充': 'Nanchong, Sichuan',
    '河南镇平': 'Zhenping, Henan',
    '湖南湘阴（今属汨罗）': 'Xiangyin, Hunan (now Miluo)',
    '湖南长沙': 'Changsha, Hunan',
    '湖北麻城': 'Macheng, Hubei',
    '湖北黄陂（今属大悟）': 'Huangpi, Hubei (now Dawu)',
    '山西五台': 'Wutai, Shanxi',
    '四川潼南': 'Tongnan, Sichuan',
    '广东文昌（今属海南）': 'Wenchang, Guangdong (now Hainan)',
    '湖南醴陵': 'Liling, Hunan',
    # 长征重要人物补充（第 8 轮）
    '江苏无锡': 'Wuxi, Jiangsu',
    '德国': 'Germany',
    '江西萍乡': 'Pingxiang, Jiangxi',
    '湖北汉阳（今武汉蔡甸）': 'Hanyang, Hubei (now Caidian, Wuhan)',
    '湖南嘉禾': 'Jiahe, Hunan',
    '湖南浏阳': 'Liuyang, Hunan',
    '辽宁金县（今大连金州）': 'Jin County, Liaoning (now Jinzhou, Dalian)',
    '山西解县（今运城）': 'Xie County, Shanxi (now Yuncheng)',
    '湖北黄安（今红安）': "Huang'an, Hubei (now Hong'an)",
    '河北新河': 'Xinhe, Hebei',
    '四川富顺（今自贡大安）': "Fushun, Sichuan (now Da'an, Zigong)",
    '福建长汀': 'Changting, Fujian',
    # 长征重要人物补充·第二批（第 9 轮）
    '湖南华容': 'Huarong, Hunan',
    '广东云浮': 'Yunfu, Guangdong',
    '湖南安福（今临澧）': 'Anfu, Hunan (now Linli)',
    '江西万安': "Wan'an, Jiangxi",
    '湖南湘乡（今双峰）': 'Xiangxiang, Hunan (now Shuangfeng)',
    '河南光山': 'Guangshan, Henan',
    '江西永新': 'Yongxin, Jiangxi',
    '山东曹县': 'Cao County, Shandong',
    '湖北黄梅': 'Huangmei, Hubei',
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
            # 列表也返回籍贯：前端人物专题的搜索需支持按籍贯检索（如「湖南」「江西」）
            "native_place": tr_native(p.native_place, lang),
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
    # 非路线战例（node_id 为空）没有点位名，回退到战例自带名称
    related = db.execute(
        select(
            LongMarchBattle.id,
            LongMarchBattle.node_id,
            LongMarchBattle.battle_name_zh,
            LongMarchBattle.battle_name_en,
            LongMarchNodeLang.node_name,
        )
        .join(LongMarchPersonBattleRel, LongMarchPersonBattleRel.battle_id == LongMarchBattle.id)
        .outerjoin(LongMarchNode, LongMarchNode.id == LongMarchBattle.node_id)
        .outerjoin(
            LongMarchNodeLang,
            (LongMarchNodeLang.node_id == LongMarchNode.id)
            & (LongMarchNodeLang.lang_code == lang),
        )
        .where(
            LongMarchPersonBattleRel.person_id == person_id,
            LongMarchPersonBattleRel.is_deleted == 0,
            LongMarchBattle.is_deleted == 0,
        )
        .order_by(func.coalesce(LongMarchNode.node_sort, 9999), LongMarchBattle.id)
    ).all()

    battles = []
    for bid, node_id, name_zh, name_en, node_name in related:
        own = name_en if (lang == "en-US" and name_en) else name_zh
        battles.append({"id": bid, "node_id": node_id, "name": node_name or own})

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
            "battles": battles,
        }
    )
