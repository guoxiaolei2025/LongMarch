"""战斗详情路由（/api/battle）：基础战况 + 历史图片 + 影视片段（双语字幕）+ 关联人物 + 诗词音轨。

素材读取约定：
- 图片：``battle_resource_rel(rel_type=1)`` ⋈ ``resource_asset(audit_status=1, is_deleted=0)``，按 ``sort`` 排序；
- 影视：``rel_type=3`` 同逻辑；数据库无记录时回退到硬编码 ``MOVIE_SNIPPETS``（向后兼容，
  字幕地址按视频地址推导），保证老前端与占位视频仍可用；
- 中英文字段按 ``lang`` 取 ``name_zh|name_en`` / ``desc_zh|desc_en``，缺失回退中文；
- 音轨：诗词用 ``tts_cache.VOICE_MAP[lang]["poem"]``，讲解用 narrator 系列，
  合成结果落在 ``backend/static/audio``，诗词额外 upsert 一条 ``resource_asset(asset_type=2)``。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.asset import BattleResourceRel, ResourceAsset
from app.models.battle import LongMarchBattle, LongMarchBattleLang, LongMarchPoem
from app.models.node import LongMarchNodeLang
from app.models.person import LongMarchPerson, LongMarchPersonBattleRel, LongMarchPersonLang
from app.routers.person import tr_duty, tr_troop
from app.schemas.common import ok
from app.services import tts_cache
from app.services.storage import local_path

router = APIRouter()

# 素材关联类型
REL_IMAGE = 1   # 历史图片
REL_AUDIO = 2   # 战斗讲解音频
REL_VIDEO = 3   # 影视片段视频

# 敌我人数英文翻译（按 node_id）
TROOP_EN = {
    2: {
        "enemy": "Kuomintang forces ~300,000 (4th blockhouse line along Xiang River)",
        "ours": "Central Red Army ~86,000 (at departure); dropped to ~30,000 after crossing",
    },
    3: {
        "enemy": "Qian Army (Hou Zhudan) ~10,000 holding river defenses",
        "ours": "Central Red Army vanguard and main force ~30,000",
    },
    4: {
        "enemy": "Central Army plus Sichuan/Guizhou/Yunnan forces ~400,000 encircling",
        "ours": "Central Red Army ~30,000",
    },
    5: {
        "enemy": "Qian Army (Wang Jialie) and Central Army (Wu Qiwei): 2 divisions + 8 regiments",
        "ours": "1st & 3rd Army Corps ~10,000",
    },
    6: {
        "enemy": "Pursuing enemy forces hundreds of thousands (Yunnan Army, Central Army)",
        "ours": "Central Red Army ~30,000",
    },
    7: {
        "enemy": "Sichuan Army 2 regiments guarding the bridge",
        "ours": "4th Regiment assault team ~1,000 (22 commandos)",
    },
    8: {
        "enemy": "Kuomintang New 14th Division (Lu Dachang) 2 battalions + reinforcements",
        "ours": "1st Army 4th Regiment ~1,000",
    },
}


# 电影片段映射：node_id -> 片段列表（数据库无 rel_type=3 素材时的回退数据）
# 视频文件放在 frontend/public/videos/ 目录下
MOVIE_SNIPPETS = {
    2: [  # 湘江战役
        {
            "title_zh": "《血战湘江》精彩片段",
            "title_en": "Bloody Battle at Xiang River",
            "desc_zh": "1934年11月，中央红军与国民党军在湘江两岸展开殊死血战",
            "desc_en": "Nov 1934, the bloody battle on both banks of Xiang River",
            "url": "/videos/xiangjiang.mp4",
        }
    ],
    4: [  # 四渡赤水
        {
            "title_zh": "《四渡赤水》纪录片片段",
            "title_en": "Four Crossings of Chishui",
            "desc_zh": "毛泽东军事指挥的得意之笔，三万红军摆脱四十万围追堵截",
            "desc_en": "Mao's masterstroke: 30,000 Red Army broke out of 400,000 encirclement",
            "url": "/videos/chishui.mp4",
        }
    ],
    5: [  # 娄山关
        {
            "title_zh": "《雄关漫道》娄山关战斗片段",
            "title_en": "Loushanguan Pass Battle",
            "desc_zh": "娄山关一战，取得长征以来最大胜利",
            "desc_en": "The biggest victory since the Long March began",
            "url": "/videos/loushanguan.mp4",
        }
    ],
    7: [  # 飞夺泸定桥
        {
            "title_zh": "《飞夺泸定桥》经典片段",
            "title_en": "Capturing Luding Bridge",
            "desc_zh": "22名勇士冒着枪林弹雨，攀着13根铁索冲锋",
            "desc_en": "22 commandos stormed 13 iron chains under heavy fire",
            "url": "/videos/ludingqiao.mp4",
        }
    ],
}


# ------------------------------------------------------------
# 请求体
# ------------------------------------------------------------
class PoemAudioIn(BaseModel):
    """诗词音轨合成参数。"""

    lang: str = "zh-CN"
    voice: str | None = None  # voice_type（narrator/poem）或 Edge 完整音色名，缺省用 poem


class NarrateAudioIn(BaseModel):
    """战斗讲解音轨合成参数。"""

    lang: str = "zh-CN"
    voice_type: str | None = None  # 缺省 narrator


# ------------------------------------------------------------
# 内部工具
# ------------------------------------------------------------
def _pick(zh: str | None, en: str | None, lang: str) -> str | None:
    """按语言取中英文字段，缺失时回退中文（英文缺失亦回退中文）。"""
    if lang == "en-US":
        return en or zh
    return zh or en


def _get_battle(db: Session, node_id: int) -> LongMarchBattle:
    """按地图点位取战斗，不存在抛 404。"""
    battle = db.execute(
        select(LongMarchBattle).where(
            LongMarchBattle.node_id == node_id,
            LongMarchBattle.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if battle is None:
        raise HTTPException(status_code=404, detail="未找到该战斗点位")
    return battle


def _get_battle_by_id(db: Session, battle_id: int) -> LongMarchBattle:
    """按战斗主键取战斗（非路线战例没有点位，只能按 id 查）。"""
    battle = db.get(LongMarchBattle, battle_id)
    if battle is None or battle.is_deleted:
        raise HTTPException(status_code=404, detail="未找到该战例")
    return battle


def _display_name(db: Session, battle: LongMarchBattle, lang: str) -> str:
    """战例/战斗展示名：路线战斗取点位名，非路线战例取自带名称。"""
    if battle.node_id is not None:
        return _node_name(db, battle.node_id, lang)
    name = battle.battle_name_en if lang == "en-US" else battle.battle_name_zh
    return name or battle.battle_name_zh or f"战例{battle.id}"


def _get_lang_detail(db: Session, battle_id: int, lang: str) -> LongMarchBattleLang | None:
    """取指定语言详情，缺失时回退中文详情。"""
    detail = db.execute(
        select(LongMarchBattleLang).where(
            LongMarchBattleLang.battle_id == battle_id,
            LongMarchBattleLang.lang_code == lang,
            LongMarchBattleLang.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if detail is None and lang != "zh-CN":
        detail = db.execute(
            select(LongMarchBattleLang).where(
                LongMarchBattleLang.battle_id == battle_id,
                LongMarchBattleLang.lang_code == "zh-CN",
                LongMarchBattleLang.is_deleted == 0,
            )
        ).scalar_one_or_none()
    return detail


def _asset_rows(db: Session, battle_id: int, rel_type: int) -> list[tuple[ResourceAsset, BattleResourceRel]]:
    """取战斗关联的已审核素材（按 sort 排序）。"""
    return list(
        db.execute(
            select(ResourceAsset, BattleResourceRel)
            .join(BattleResourceRel, BattleResourceRel.asset_id == ResourceAsset.id)
            .where(
                BattleResourceRel.battle_id == battle_id,
                BattleResourceRel.rel_type == rel_type,
                BattleResourceRel.is_deleted == 0,
                ResourceAsset.audit_status == 1,
                ResourceAsset.is_deleted == 0,
            )
            .order_by(BattleResourceRel.sort, ResourceAsset.id)
        ).all()
    )


def _load_images(db: Session, battle_id: int, lang: str) -> list[dict]:
    """战斗历史图片列表（BattleImage）。"""
    return [
        {
            "id": asset.id,
            "url": asset.asset_url,
            "name": _pick(asset.name_zh or asset.asset_name, asset.name_en, lang),
            "desc": _pick(asset.desc_zh, asset.desc_en, lang),
            "copyright": asset.copyright_desc,
        }
        for asset, _rel in _asset_rows(db, battle_id, REL_IMAGE)
    ]


def _fallback_movies(node_id: int, lang: str) -> list[dict]:
    """硬编码片段回退：字幕按视频地址推导（/videos/x.mp4 → /subtitles/x.zh.vtt）。"""
    movies: list[dict] = []
    for idx, sn in enumerate(MOVIE_SNIPPETS.get(node_id, [])):
        stem = Path(sn["url"]).stem
        movies.append(
            {
                # 负值 id 与数据库自增 id 区分，避免前端 key 冲突
                "id": -(idx + 1),
                "title": _pick(sn["title_zh"], sn["title_en"], lang) or "",
                "desc": _pick(sn["desc_zh"], sn["desc_en"], lang),
                "url": sn["url"],
                "poster": None,
                "subtitle_zh_url": f"/subtitles/{stem}.zh.vtt",
                "subtitle_en_url": f"/subtitles/{stem}.en.vtt",
            }
        )
    return movies


def _load_movies(db: Session, node_id: int, battle_id: int, lang: str) -> list[dict]:
    """影视片段列表（BattleMovie）：数据库优先，无素材时回退硬编码片段。"""
    rows = _asset_rows(db, battle_id, REL_VIDEO)
    if not rows:
        return _fallback_movies(node_id, lang)
    return [
        {
            "id": asset.id,
            "title": _pick(asset.name_zh or asset.asset_name, asset.name_en, lang) or "",
            "desc": _pick(asset.desc_zh, asset.desc_en, lang),
            "url": asset.asset_url,
            # resource_asset 暂无封面字段（可由前端取首帧），保留字段以对齐前端类型
            "poster": None,
            "subtitle_zh_url": asset.subtitle_zh_url,
            "subtitle_en_url": asset.subtitle_en_url,
        }
        for asset, _rel in rows
    ]


def _person_name_map(db: Session, person_ids: list[int], lang: str) -> dict[int, str]:
    """人物姓名映射：先按目标语言取，缺失回退中文。"""
    if not person_ids:
        return {}
    names: dict[int, str] = {}
    # 先取中文名兜底，再用目标语言覆盖（目标语言缺失时保留中文名）
    for code in ("zh-CN", lang):
        rows = db.execute(
            select(LongMarchPersonLang.person_id, LongMarchPersonLang.person_name).where(
                LongMarchPersonLang.person_id.in_(person_ids),
                LongMarchPersonLang.lang_code == code,
                LongMarchPersonLang.is_deleted == 0,
            )
        ).all()
        for pid, name in rows:
            if name:
                names[pid] = name
    return names


def _load_persons(db: Session, battle_id: int, lang: str) -> list[dict]:
    """关联人物列表（RelatedPerson），职务/部队复用 person.py 的英文翻译。"""
    persons = list(
        db.execute(
            select(LongMarchPerson)
            .join(LongMarchPersonBattleRel, LongMarchPersonBattleRel.person_id == LongMarchPerson.id)
            .where(
                LongMarchPersonBattleRel.battle_id == battle_id,
                LongMarchPersonBattleRel.is_deleted == 0,
                LongMarchPerson.enable == 1,
                LongMarchPerson.is_deleted == 0,
            )
            .order_by(LongMarchPersonBattleRel.id)
        ).scalars().all()
    )
    if not persons:
        return []
    names = _person_name_map(db, [p.id for p in persons], lang)
    return [
        {
            "id": p.id,
            "name": names.get(p.id) or f"人物{p.id}",
            "duty": tr_duty(p.duty, lang),
            "troop": tr_troop(p.troop, lang),
        }
        for p in persons
    ]


def _poem_audio_map(db: Session, poems: list[LongMarchPoem]) -> dict[int, str]:
    """诗词 audio_id → 素材访问地址。"""
    ids = [p.audio_id for p in poems if p.audio_id]
    if not ids:
        return {}
    assets = db.execute(
        select(ResourceAsset).where(
            ResourceAsset.id.in_(ids),
            ResourceAsset.is_deleted == 0,
        )
    ).scalars().all()
    return {a.id: a.asset_url for a in assets}


def _node_name(db: Session, node_id: int, lang: str) -> str:
    """点位名称：目标语言优先，缺失回退中文。"""
    for code in (lang, "zh-CN"):
        row = db.execute(
            select(LongMarchNodeLang).where(
                LongMarchNodeLang.node_id == node_id,
                LongMarchNodeLang.lang_code == code,
                LongMarchNodeLang.is_deleted == 0,
            )
        ).scalar_one_or_none()
        if row is not None and row.node_name:
            return row.node_name
    return f"点位{node_id}"


def _narration_text(db: Session, battle: LongMarchBattle, node_id: int | None, lang: str) -> str:
    """构造与前端一致的讲解文案（英文模式使用英文名称与 en-US 详情）。"""
    detail = _get_lang_detail(db, battle.id, lang)
    name = _display_name(db, battle, lang)
    if lang == "en-US" and node_id is not None and node_id in TROOP_EN:
        our = TROOP_EN[node_id]["ours"]
        enemy = TROOP_EN[node_id]["enemy"]
    else:
        our = battle.our_troop_num or "不详"
        enemy = battle.enemy_troop_num or "不详"

    story = (detail.story_summary if detail else None) or ""
    process = (detail.battle_process if detail else None) or ""
    significance = (detail.battle_significance if detail else None) or ""

    if lang == "en-US":
        return (
            f"{name}. Red Army strength: {our}. Enemy strength: {enemy}. "
            f"{story}. {process}. {significance}"
        )
    return f"{name}。红军兵力{our}，敌军兵力{enemy}。{story}。{process}。{significance}"


# ------------------------------------------------------------
# 子资源端点（需定义在 /{node_id} 之前，语义更清晰）
# ------------------------------------------------------------
@router.get("/{node_id}/images")
def get_battle_images(
    node_id: int,
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    db: Session = Depends(get_db),
):
    """该战斗点的历史图片列表。"""
    battle = _get_battle(db, node_id)
    return ok({"node_id": node_id, "images": _load_images(db, battle.id, lang)})


@router.get("/{node_id}/movies")
def get_battle_movies(
    node_id: int,
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    db: Session = Depends(get_db),
):
    """该战斗点关联的影视片段（数据库优先，无记录时回退硬编码片段）。"""
    battle = _get_battle(db, node_id)
    return ok({"node_id": node_id, "movies": _load_movies(db, node_id, battle.id, lang)})


@router.get("/{node_id}/persons")
def get_battle_persons(
    node_id: int,
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    db: Session = Depends(get_db),
):
    """该战斗点关联的历史人物。"""
    battle = _get_battle(db, node_id)
    return ok({"node_id": node_id, "persons": _load_persons(db, battle.id, lang)})


# ------------------------------------------------------------
# 音轨合成
# ------------------------------------------------------------
@router.post("/poem/{poem_id}/audio")
async def generate_poem_audio(
    poem_id: int,
    payload: PoemAudioIn | None = None,
    db: Session = Depends(get_db),
):
    """生成/获取诗词独立音轨（P1-7）。

    - 已绑定且文件存在的音轨直接复用（``cached=true``，不重复合成）；
    - 否则合成到 ``static/audio``，并 upsert 一条 ``resource_asset(asset_type=2)`` 写回 ``audio_id``。
    """
    payload = payload or PoemAudioIn()
    lang = payload.lang or "zh-CN"

    poem = db.execute(
        select(LongMarchPoem).where(
            LongMarchPoem.id == poem_id,
            LongMarchPoem.is_deleted == 0,
        )
    ).scalar_one_or_none()
    if poem is None:
        raise HTTPException(status_code=404, detail="诗词不存在")

    # 1) 已有音轨且文件真实存在 → 直接复用
    if poem.audio_id:
        asset = db.get(ResourceAsset, poem.audio_id)
        if asset is not None and asset.is_deleted == 0 and asset.asset_url:
            existed = local_path(asset.asset_url)
            if existed is not None and existed.is_file() and existed.stat().st_size > 0:
                return ok({"poem_id": poem.id, "audio_url": asset.asset_url, "cached": True})

    # 2) 合成（诗词默认 poem 音色；voice 可传 voice_type 或完整 Edge 音色名）
    text = f"{poem.poem_title}。{poem.poem_content}"
    voice_type = (payload.voice or "").strip() or "poem"
    try:
        fname, hit = await tts_cache.synth_to_cache(text, voice_type=voice_type, lang=lang)
    except Exception as exc:  # 合成失败统一转 503，避免向前端泄漏堆栈
        raise HTTPException(status_code=503, detail=f"语音合成失败：{exc}") from exc

    audio_url = f"/static/audio/{fname}"
    audio_file = tts_cache.AUDIO_CACHE_DIR / fname
    size = audio_file.stat().st_size if audio_file.exists() else None

    # 3) upsert 素材记录并回写 audio_id
    asset = db.execute(
        select(ResourceAsset).where(ResourceAsset.asset_url == audio_url).order_by(ResourceAsset.id)
    ).scalars().first()
    if asset is None:
        asset = ResourceAsset(
            asset_type=REL_AUDIO,
            asset_url=audio_url,
            asset_name=poem.poem_title,
            name_zh=poem.poem_title,
            audit_status=1,
            file_size=size,
            copyright_desc="edge-tts 自动合成",
        )
        db.add(asset)
    else:
        asset.asset_type = REL_AUDIO
        asset.audit_status = 1
        asset.is_deleted = 0
        asset.file_size = size
        asset.copyright_desc = asset.copyright_desc or "edge-tts 自动合成"
    db.flush()
    poem.audio_id = asset.id
    db.commit()

    return ok({"poem_id": poem.id, "audio_url": audio_url, "cached": bool(hit)})


@router.post("/{node_id}/narrate-audio")
async def generate_narrate_audio(
    node_id: int,
    payload: NarrateAudioIn | None = None,
    db: Session = Depends(get_db),
):
    """生成/获取整段战斗讲解音轨（服务端缓存，与前端讲解文案一致）。"""
    payload = payload or NarrateAudioIn()
    lang = payload.lang or "zh-CN"
    battle = _get_battle(db, node_id)

    text = _narration_text(db, battle, node_id, lang)
    voice_type = (payload.voice_type or "").strip() or "narrator"
    try:
        fname, hit = await tts_cache.synth_to_cache(text, voice_type=voice_type, lang=lang)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"语音合成失败：{exc}") from exc

    return ok(
        {
            "node_id": node_id,
            "audio_url": f"/static/audio/{fname}",
            "cached": bool(hit),
        }
    )


# ------------------------------------------------------------
# 战斗详情（放在最后，避免覆盖上面的子路径）
# ------------------------------------------------------------
def _battle_payload(db: Session, battle: LongMarchBattle, lang: str) -> dict:
    """战斗详情统一载荷（路线战斗与非路线战例共用）。"""
    node_id = battle.node_id
    detail = _get_lang_detail(db, battle.id, lang)

    # 查询关联诗词
    poems = db.execute(
        select(LongMarchPoem).where(
            LongMarchPoem.battle_id == battle.id,
            LongMarchPoem.lang_code == lang,
            LongMarchPoem.enable == 1,
            LongMarchPoem.is_deleted == 0,
        )
    ).scalars().all()
    audio_map = _poem_audio_map(db, list(poems))

    # 敌我人数英文翻译（仅路线战斗有英文映射表）
    if lang == "en-US" and node_id is not None and node_id in TROOP_EN:
        enemy_text = TROOP_EN[node_id]["enemy"]
        ours_text = TROOP_EN[node_id]["ours"]
    else:
        enemy_text = battle.enemy_troop_num
        ours_text = battle.our_troop_num

    return {
        "id": battle.id,
        "node_id": node_id,
        "name": _display_name(db, battle, lang),
        "enemy_troop_num": enemy_text,
        "our_troop_num": ours_text,
        "enemy_equipment": battle.enemy_equipment,
        "our_equipment": battle.our_equipment,
        "battle_start_date": battle.battle_start_date,
        "battle_end_date": battle.battle_end_date,
        "story_summary": detail.story_summary if detail else None,
        "battle_process": detail.battle_process if detail else None,
        "battle_significance": detail.battle_significance if detail else None,
        "poems": [
            {
                "id": p.id,
                "title": p.poem_title,
                "content": p.poem_content,
                "note": p.poem_note,
                "audio_url": audio_map.get(p.audio_id) if p.audio_id else None,
            }
            for p in poems
        ],
        "images": _load_images(db, battle.id, lang),
        "movies": _load_movies(db, node_id, battle.id, lang),
        "related_persons": _load_persons(db, battle.id, lang),
    }


# 注意：/by-id/... 必须声明在 /{node_id} 之前，否则会被后者以 node_id="by-id" 匹配
@router.get("/by-id/{battle_id}")
def get_battle_detail_by_id(
    battle_id: int,
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    db: Session = Depends(get_db),
):
    """按战斗主键获取详情（非路线战例没有点位，前端从人物页跳转时使用）。"""
    return ok(_battle_payload(db, _get_battle_by_id(db, battle_id), lang))


@router.get("/{node_id}")
def get_battle_detail(
    node_id: int,
    lang: str = Query("zh-CN", description="语言编码：zh-CN / en-US"),
    db: Session = Depends(get_db),
):
    """获取战斗完整信息（按地图点位 node_id 查询）。"""
    return ok(_battle_payload(db, _get_battle(db, node_id), lang))

