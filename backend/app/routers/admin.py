"""管理员后台路由（/api/admin）。

覆盖模块：
- 仪表盘统计（require_staff）
- 用户管理 / 系统配置（A09）
- 战斗节点与战斗详情（A03）
- 人物管理（A04）
- 题库管理与 LLM 出题初稿（A05）
- 素材资源库与上传（A06）
- 学习数据统计（A08，require_staff）

约定：成功返回 ``ok(data)``；失败抛 ``HTTPException(状态码, 中文提示)``；
列表接口统一返回 ``{"list": [...], "total": n}``。
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.uploads import validate_upload
from app.services.storage import StorageError, save_bytes
from app.core.security import (
    ROLE_ADMIN,
    ROLE_LEARNER,
    ROLE_NAMES,
    hash_password,
    require_admin,
    require_staff,
)
from app.database import get_db
from app.models.asset import ResourceAsset
from app.models.battle import LongMarchBattle, LongMarchBattleLang
from app.models.config import SysConfig
from app.models.exam import (
    ExamQuestion,
    ExamQuestionLang,
    ExamQuestionOption,
    UserExamRecord,
)
from app.models.knowledge import KnowledgeCrawlTask, KnowledgeReview
from app.models.node import LongMarchNode, LongMarchNodeLang
from app.models.person import LongMarchPerson, LongMarchPersonLang
from app.models.user import ExamCertificate, SysUser
from app.routers.auth import user_out
from app.schemas.admin import (
    AssetIn,
    AuditIn,
    BattleIn,
    ConfigSaveIn,
    GenerateQuestionIn,
    NodeIn,
    PersonIn,
    QuestionIn,
    UploadIn,
    UserCreateIn,
    UserUpdateIn,
)
from app.schemas.common import ok
from app.services.llm import llm_client

router = APIRouter()

# 语言编码（与前端 lang 参数一致）
LANG_ZH = "zh-CN"
LANG_EN = "en-US"
LANGS = (LANG_ZH, LANG_EN)

# 上传扩展名 → 素材类型：1图片 2音频 3视频
EXT_ASSET_TYPE = {
    "jpg": 1,
    "jpeg": 1,
    "png": 1,
    "webp": 1,
    "gif": 1,
    "mp3": 2,
    "wav": 2,
    "m4a": 2,
    "mp4": 3,
    "webm": 3,
}

# 上传落盘目录：backend/static/uploads
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "static" / "uploads"

# data URL 前缀（如 data:image/png;base64,）
_DATA_URL_RE = re.compile(r"^data:[^;,]*;base64,", re.I)

# LLM 出题系统提示：严禁编造史料
GENERATE_SYSTEM = (
    "你是红军长征史料的命题助手。只能依据用户提供的史料原文出题："
    "史料未涉及的时间、地点、人物、数字、结论一律不得出现在题干、选项与解析中；"
    "严禁编造史料、严禁引入史料之外的外部知识。"
    "输出必须是 JSON 数组（不要 markdown 代码块、不要任何解释文字），每个元素形如："
    '{"question_type":1,"difficulty":1,"title":"题干","explain":"解析",'
    '"options":[{"key":"A","text":"选项内容","is_correct":1}]}。'
    "question_type：1单选 2多选 3判断；difficulty：1-3；"
    "单选题与判断题有且仅有一个 is_correct=1，多选题至少两个 is_correct=1；"
    "选项 3-4 个，key 依次为 A/B/C/D。"
)


# ============================================================
# 通用小工具
# ============================================================
def _count(db: Session, model, *conds) -> int:
    """统计表行数（可带过滤条件）。"""
    return int(db.execute(select(func.count()).select_from(model).where(*conds)).scalar_one())


def _to_int(value, default: int = 0) -> int:
    """宽松转 int（LLM 返回值可能是字符串/布尔）。"""
    if isinstance(value, bool):
        return 1 if value else 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _parse_date(value) -> date | None:
    """解析日期：空串/None → None；支持 YYYY-MM-DD 与 ISO 时间。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"日期格式不正确：{value}（应为 YYYY-MM-DD）",
            )


def _iso(value: date | datetime | None) -> str | None:
    """日期/时间转 ISO 字符串。"""
    return value.isoformat() if value is not None else None


# ============================================================
# 1. 仪表盘
# ============================================================
@router.get("/dashboard")
def dashboard(
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_staff),
):
    """后台首页统计卡片（管理员 / 讲师可见）。"""
    return ok(
        {
            "nodes": _count(db, LongMarchNode, LongMarchNode.is_deleted == 0),
            "battles": _count(db, LongMarchBattle, LongMarchBattle.is_deleted == 0),
            "persons": _count(db, LongMarchPerson, LongMarchPerson.is_deleted == 0),
            "questions": _count(db, ExamQuestion, ExamQuestion.is_deleted == 0),
            "pending_questions": _count(
                db,
                ExamQuestion,
                ExamQuestion.is_deleted == 0,
                ExamQuestion.audit_status != 1,
            ),
            "assets": _count(db, ResourceAsset, ResourceAsset.is_deleted == 0),
            "pending_assets": _count(
                db,
                ResourceAsset,
                ResourceAsset.is_deleted == 0,
                ResourceAsset.audit_status == 0,
            ),
            "reviews": _count(db, KnowledgeReview, KnowledgeReview.is_deleted == 0),
            "pending_reviews": _count(
                db,
                KnowledgeReview,
                KnowledgeReview.is_deleted == 0,
                KnowledgeReview.status == 0,
            ),
            "crawl_tasks": _count(db, KnowledgeCrawlTask, KnowledgeCrawlTask.is_deleted == 0),
            # user_exam_record 为纯流水表，无 is_deleted 字段
            "exam_attempts": _count(db, UserExamRecord),
            "certificates": _count(db, ExamCertificate, ExamCertificate.is_deleted == 0),
            "users": _count(db, SysUser, SysUser.is_deleted == 0),
        }
    )


# ============================================================
# 2. 用户管理（A09）
# ============================================================
def _get_user_or_404(db: Session, user_id: int) -> SysUser:
    row = db.execute(
        select(SysUser).where(SysUser.id == user_id, SysUser.is_deleted == 0)
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="账号不存在")
    return row


def _user_with_time(user: SysUser) -> dict:
    """复用 auth.user_out，并附带创建时间。"""
    data = user_out(user)
    data["created_at"] = user.created_at
    return data


def _enabled_admin_count(db: Session, exclude_id: int | None = None) -> int:
    """统计启用状态的管理员数量（可排除某个账号，用于「最后一个管理员」保护）。"""
    conds = [
        SysUser.is_deleted == 0,
        SysUser.role == ROLE_ADMIN,
        SysUser.enable == 1,
    ]
    if exclude_id is not None:
        conds.append(SysUser.id != exclude_id)
    return _count(db, SysUser, *conds)


@router.get("/users")
def list_users(
    keyword: str | None = Query(None, description="账号 / 昵称关键词"),
    role: int | None = Query(None, description="角色：1管理员 2讲师 3研学学习者"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """账号列表：分页 / 关键词 / 角色筛选。"""
    stmt = select(SysUser).where(SysUser.is_deleted == 0)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(or_(SysUser.username.like(kw), SysUser.nickname.like(kw)))
    if role:
        stmt = stmt.where(SysUser.role == role)

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    rows = (
        db.execute(stmt.order_by(SysUser.id).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )
    return ok({"list": [_user_with_time(u) for u in rows], "total": total})


@router.post("/users")
def create_user(
    payload: UserCreateIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """新建账号（默认研学学习者角色）。"""
    role = payload.role if payload.role is not None else ROLE_LEARNER
    if role not in ROLE_NAMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="角色取值非法（1管理员 2讲师 3研学学习者）",
        )
    username = payload.username.strip()
    # 用户名在库中是全表唯一索引（含已逻辑删除行），故不加 is_deleted 过滤
    exists = db.execute(
        select(SysUser).where(SysUser.username == username)
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该账号已存在")

    row = SysUser(
        username=username,
        password_hash=hash_password(payload.password),
        nickname=(payload.nickname or username).strip(),
        role=role,
        enable=1,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return ok(_user_with_time(row), message="账号已创建")


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdateIn,
    db: Session = Depends(get_db),
    current: SysUser = Depends(require_admin),
):
    """修改账号信息（仅更新传入字段）。"""
    target = _get_user_or_404(db, user_id)
    fields = payload.model_dump(exclude_unset=True)

    if fields.get("role") is not None and fields["role"] not in ROLE_NAMES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="角色取值非法（1管理员 2讲师 3研学学习者）",
        )
    if fields.get("enable") is not None and fields["enable"] not in (0, 1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="启停状态取值非法（0停用 1启用）",
        )

    new_role = fields.get("role", target.role)
    new_enable = fields.get("enable", target.enable)

    # 安全约束一：系统必须保留至少一个启用的管理员
    if target.role == ROLE_ADMIN and target.enable == 1 and (
        new_role != ROLE_ADMIN or new_enable != 1
    ):
        if _enabled_admin_count(db, exclude_id=target.id) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="系统必须保留至少一个启用的管理员账号，禁止降级或停用",
            )
    # 安全约束二：不允许停用自己的账号
    if target.id == current.id and new_enable != 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="不能停用当前登录的管理员账号",
        )

    if "nickname" in fields:
        target.nickname = fields["nickname"]
    if "role" in fields and fields["role"] is not None:
        target.role = fields["role"]
    if "enable" in fields and fields["enable"] is not None:
        target.enable = fields["enable"]
    if fields.get("password"):
        target.password_hash = hash_password(fields["password"])

    db.commit()
    db.refresh(target)
    return ok(_user_with_time(target), message="账号已更新")


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """逻辑删除账号（同样保护最后一个启用的管理员）。"""
    target = _get_user_or_404(db, user_id)
    if target.role == ROLE_ADMIN and target.enable == 1:
        if _enabled_admin_count(db, exclude_id=target.id) == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="系统必须保留至少一个启用的管理员账号，禁止删除",
            )
    target.is_deleted = 1
    db.commit()
    return ok({"deleted": True}, message="账号已删除")


# ============================================================
# 3. 系统配置（A09）
# ============================================================
@router.get("/config")
def list_config(
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """系统配置列表。"""
    rows = (
        db.execute(
            select(SysConfig).where(SysConfig.is_deleted == 0).order_by(SysConfig.id)
        )
        .scalars()
        .all()
    )
    return ok(
        [
            {"cfg_key": r.cfg_key, "cfg_value": r.cfg_value, "remark": r.remark}
            for r in rows
        ]
    )


@router.put("/config")
def save_config(
    payload: ConfigSaveIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """按 cfg_key upsert 保存配置。"""
    updated = 0
    for item in payload.items:
        key = (item.cfg_key or "").strip()
        if not key:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="配置项 key 不能为空")
        row = db.execute(
            select(SysConfig).where(SysConfig.cfg_key == key)
        ).scalar_one_or_none()
        if row is None:
            row = SysConfig(
                cfg_key=key,
                cfg_value=item.cfg_value,
                remark=item.remark,
                created_by=user.username,
            )
            db.add(row)
        else:
            row.cfg_value = item.cfg_value
            if item.remark is not None:
                row.remark = item.remark
            row.is_deleted = 0
        updated += 1
    db.commit()
    return ok({"updated": updated}, message="配置已保存")


# ============================================================
# 4. 战斗节点管理（A03）
# ============================================================
def _get_node_or_404(db: Session, node_id: int) -> LongMarchNode:
    row = db.execute(
        select(LongMarchNode).where(
            LongMarchNode.id == node_id, LongMarchNode.is_deleted == 0
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="点位不存在")
    return row


def _node_langs(db: Session, node_ids: list[int]) -> dict[int, dict[str, LongMarchNodeLang]]:
    """批量取点位多语言文本：{node_id: {lang_code: row}}。"""
    if not node_ids:
        return {}
    rows = (
        db.execute(
            select(LongMarchNodeLang).where(
                LongMarchNodeLang.node_id.in_(node_ids),
                LongMarchNodeLang.is_deleted == 0,
            )
        )
        .scalars()
        .all()
    )
    result: dict[int, dict[str, LongMarchNodeLang]] = {}
    for r in rows:
        result.setdefault(r.node_id, {})[r.lang_code] = r
    return result


def _node_out(node: LongMarchNode, langs: dict[str, LongMarchNodeLang]) -> dict:
    zh = langs.get(LANG_ZH)
    en = langs.get(LANG_EN)
    return {
        "id": node.id,
        "node_type": node.node_type,
        "node_sort": node.node_sort,
        "longitude": float(node.longitude) if node.longitude is not None else None,
        "latitude": float(node.latitude) if node.latitude is not None else None,
        "icon_key": node.icon_key,
        "enable": node.enable,
        "name_zh": zh.node_name if zh else None,
        "name_en": en.node_name if en else None,
        "brief_zh": zh.brief_desc if zh else None,
        "brief_en": en.brief_desc if en else None,
    }


def _upsert_node_lang(
    db: Session,
    node_id: int,
    lang_code: str,
    name: str | None,
    brief: str | None,
    name_provided: bool,
    brief_provided: bool,
    require_name: bool = False,
) -> None:
    """写入点位多语言文本：不存在则新建，存在则只更新传入字段。"""
    row = db.execute(
        select(LongMarchNodeLang).where(
            LongMarchNodeLang.node_id == node_id,
            LongMarchNodeLang.lang_code == lang_code,
        )
    ).scalar_one_or_none()
    if row is None:
        if not (name or "").strip():
            if require_name and (name_provided or brief_provided):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="首次填写该语言内容时，点位名称不能为空",
                )
            return
        row = LongMarchNodeLang(
            node_id=node_id,
            lang_code=lang_code,
            node_name=name.strip(),
            brief_desc=brief,
        )
        db.add(row)
        return
    row.is_deleted = 0
    if name_provided and name is not None:
        row.node_name = name.strip()
    if brief_provided:
        row.brief_desc = brief


@router.get("/nodes")
def list_nodes(
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """点位列表（含禁用数据），按 node_sort 排序。"""
    nodes = (
        db.execute(
            select(LongMarchNode)
            .where(LongMarchNode.is_deleted == 0)
            .order_by(LongMarchNode.node_sort, LongMarchNode.id)
        )
        .scalars()
        .all()
    )
    lang_map = _node_langs(db, [n.id for n in nodes])
    return ok([_node_out(n, lang_map.get(n.id, {})) for n in nodes])


@router.post("/nodes")
def create_node(
    payload: NodeIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """新建点位（同时写入中英双语文本）。"""
    if not (payload.name_zh or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="点位中文名称不能为空")
    if payload.node_type is None or payload.node_sort is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="节点类型与排序不能为空"
        )
    if payload.longitude is None or payload.latitude is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="经纬度不能为空")

    node = LongMarchNode(
        node_type=payload.node_type,
        node_sort=payload.node_sort,
        longitude=Decimal(str(payload.longitude)),
        latitude=Decimal(str(payload.latitude)),
        icon_key=payload.icon_key,
        enable=1 if payload.enable is None else payload.enable,
        created_by=user.username,
    )
    db.add(node)
    db.flush()

    _upsert_node_lang(db, node.id, LANG_ZH, payload.name_zh, payload.brief_zh, True, True)
    if (payload.name_en or "").strip():
        _upsert_node_lang(db, node.id, LANG_EN, payload.name_en, payload.brief_en, True, True)

    db.commit()
    db.refresh(node)
    return ok(_node_out(node, _node_langs(db, [node.id]).get(node.id, {})), message="点位已创建")


@router.put("/nodes/{node_id}")
def update_node(
    node_id: int,
    payload: NodeIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """更新点位（仅更新传入字段）。"""
    node = _get_node_or_404(db, node_id)
    fields = payload.model_dump(exclude_unset=True)

    for key in ("node_type", "node_sort", "icon_key", "enable"):
        if key in fields and fields[key] is not None:
            setattr(node, key, fields[key])
    if fields.get("longitude") is not None:
        node.longitude = Decimal(str(fields["longitude"]))
    if fields.get("latitude") is not None:
        node.latitude = Decimal(str(fields["latitude"]))
    node.updated_by = user.username

    _upsert_node_lang(
        db,
        node.id,
        LANG_ZH,
        fields.get("name_zh"),
        fields.get("brief_zh"),
        "name_zh" in fields,
        "brief_zh" in fields,
        require_name=True,
    )
    _upsert_node_lang(
        db,
        node.id,
        LANG_EN,
        fields.get("name_en"),
        fields.get("brief_en"),
        "name_en" in fields,
        "brief_en" in fields,
    )

    db.commit()
    db.refresh(node)
    return ok(_node_out(node, _node_langs(db, [node.id]).get(node.id, {})), message="点位已更新")


@router.delete("/nodes/{node_id}")
def delete_node(
    node_id: int,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """逻辑删除点位（存在关联战斗时禁止删除）。"""
    node = _get_node_or_404(db, node_id)
    battle_count = _count(
        db, LongMarchBattle, LongMarchBattle.node_id == node_id, LongMarchBattle.is_deleted == 0
    )
    if battle_count > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该点位下存在战斗详情，请先删除战斗详情",
        )
    node.is_deleted = 1
    # 多语言文本随主表一并逻辑删除
    for row in (
        db.execute(
            select(LongMarchNodeLang).where(
                LongMarchNodeLang.node_id == node_id, LongMarchNodeLang.is_deleted == 0
            )
        )
        .scalars()
        .all()
    ):
        row.is_deleted = 1
    db.commit()
    return ok({"deleted": True}, message="点位已删除")


# ============================================================
# 5. 战斗详情（A03）
# ============================================================
def _empty_battle(node_id: int) -> dict:
    """尚未创建战斗详情时的空壳（前端可直接编辑）。"""
    return {
        "node_id": node_id,
        "enemy_troop_num": None,
        "our_troop_num": None,
        "enemy_equipment": None,
        "our_equipment": None,
        "battle_start_date": None,
        "battle_end_date": None,
        "enable": 1,
        "langs": {
            code: {"story_summary": "", "battle_process": "", "battle_significance": ""}
            for code in LANGS
        },
    }


def _battle_langs(db: Session, battle_id: int) -> dict[str, LongMarchBattleLang]:
    rows = (
        db.execute(
            select(LongMarchBattleLang).where(
                LongMarchBattleLang.battle_id == battle_id,
                LongMarchBattleLang.is_deleted == 0,
            )
        )
        .scalars()
        .all()
    )
    return {r.lang_code: r for r in rows}


def _battle_lang_out(row: LongMarchBattleLang | None) -> dict:
    return {
        "story_summary": row.story_summary if row else "",
        "battle_process": row.battle_process if row else "",
        "battle_significance": row.battle_significance if row else "",
    }


def _battle_out(battle: LongMarchBattle, langs: dict[str, LongMarchBattleLang]) -> dict:
    out = {
        "node_id": battle.node_id,
        "enemy_troop_num": battle.enemy_troop_num,
        "our_troop_num": battle.our_troop_num,
        "enemy_equipment": battle.enemy_equipment,
        "our_equipment": battle.our_equipment,
        "battle_start_date": _iso(battle.battle_start_date),
        "battle_end_date": _iso(battle.battle_end_date),
        "enable": battle.enable,
        "langs": {},
    }
    for code, row in langs.items():
        out["langs"][code] = _battle_lang_out(row)
    # 保证中文/英文两个 key 始终存在，前端可直接绑定表单
    for code in LANGS:
        out["langs"].setdefault(code, _battle_lang_out(None))
    return out


def _upsert_battle_lang(
    db: Session, battle_id: int, lang_code: str, values: dict
) -> None:
    """写入战斗多语言详情：不存在则新建，存在则只更新传入字段。"""
    row = db.execute(
        select(LongMarchBattleLang).where(
            LongMarchBattleLang.battle_id == battle_id,
            LongMarchBattleLang.lang_code == lang_code,
        )
    ).scalar_one_or_none()
    if row is None:
        row = LongMarchBattleLang(
            battle_id=battle_id,
            lang_code=lang_code,
            story_summary=values.get("story_summary") or "",
            battle_process=values.get("battle_process") or "",
            battle_significance=values.get("battle_significance") or "",
        )
        db.add(row)
        return
    row.is_deleted = 0
    for field in ("story_summary", "battle_process", "battle_significance"):
        if field in values and values[field] is not None:
            setattr(row, field, values[field])


@router.get("/battles/{node_id}")
def get_battle(
    node_id: int,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """读取某个点位的战斗详情（未创建时返回空壳）。"""
    _get_node_or_404(db, node_id)
    battle = db.execute(
        select(LongMarchBattle).where(
            LongMarchBattle.node_id == node_id, LongMarchBattle.is_deleted == 0
        )
    ).scalar_one_or_none()
    if battle is None:
        return ok(_empty_battle(node_id))
    return ok(_battle_out(battle, _battle_langs(db, battle.id)))


@router.put("/battles/{node_id}")
def save_battle(
    node_id: int,
    payload: BattleIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """保存战斗详情：不存在则创建 long_march_battle，langs 按语言 upsert。"""
    node = _get_node_or_404(db, node_id)
    battle = db.execute(
        select(LongMarchBattle).where(
            LongMarchBattle.node_id == node_id, LongMarchBattle.is_deleted == 0
        )
    ).scalar_one_or_none()
    if battle is None:
        battle = LongMarchBattle(
            node_id=node_id,
            enable=1,
            created_by=user.username,
        )
        db.add(battle)
        db.flush()

    fields = payload.model_dump(exclude_unset=True)
    for key in ("enemy_troop_num", "our_troop_num", "enemy_equipment", "our_equipment"):
        if key in fields:
            setattr(battle, key, fields[key])
    if "battle_start_date" in fields:
        battle.battle_start_date = _parse_date(fields["battle_start_date"])
    if "battle_end_date" in fields:
        battle.battle_end_date = _parse_date(fields["battle_end_date"])
    if fields.get("enable") is not None:
        battle.enable = fields["enable"]
    battle.updated_by = user.username

    for lang_code, lang_payload in (payload.langs or {}).items():
        if not lang_code:
            continue
        _upsert_battle_lang(
            db, battle.id, lang_code, lang_payload.model_dump(exclude_unset=True)
        )

    # 该点位若原本禁用，保存详情时同步启用（PRD：有详情的战斗点位需可见）
    node.updated_by = user.username

    db.commit()
    db.refresh(battle)
    return ok(_battle_out(battle, _battle_langs(db, battle.id)), message="战斗详情已保存")


# ============================================================
# 6. 人物管理（A04）
# ============================================================
def _get_person_or_404(db: Session, person_id: int) -> LongMarchPerson:
    row = db.execute(
        select(LongMarchPerson).where(
            LongMarchPerson.id == person_id, LongMarchPerson.is_deleted == 0
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="人物不存在")
    return row


def _person_langs(
    db: Session, person_ids: list[int]
) -> dict[int, dict[str, LongMarchPersonLang]]:
    """批量取人物多语言文本：{person_id: {lang_code: row}}。"""
    if not person_ids:
        return {}
    rows = (
        db.execute(
            select(LongMarchPersonLang).where(
                LongMarchPersonLang.person_id.in_(person_ids),
                LongMarchPersonLang.is_deleted == 0,
            )
        )
        .scalars()
        .all()
    )
    result: dict[int, dict[str, LongMarchPersonLang]] = {}
    for r in rows:
        result.setdefault(r.person_id, {})[r.lang_code] = r
    return result


def _person_out(person: LongMarchPerson, langs: dict[str, LongMarchPersonLang]) -> dict:
    zh = langs.get(LANG_ZH)
    en = langs.get(LANG_EN)
    return {
        "id": person.id,
        "avatar_url": person.avatar_url,
        "birth_date": person.birth_date,
        "native_place": person.native_place,
        "duty": person.duty,
        "troop": person.troop,
        "enable": person.enable,
        "name_zh": zh.person_name if zh else None,
        "name_en": en.person_name if en else None,
        "life_brief_zh": zh.life_brief if zh else None,
        "life_brief_en": en.life_brief if en else None,
        "march_story_zh": zh.march_story if zh else None,
        "march_story_en": en.march_story if en else None,
        "history_evaluation_zh": zh.history_evaluation if zh else None,
        "history_evaluation_en": en.history_evaluation if en else None,
    }


def _upsert_person_lang(
    db: Session,
    person_id: int,
    lang_code: str,
    name: str | None,
    values: dict,
    name_provided: bool,
) -> None:
    """写入人物多语言文本：不存在则新建（需姓名），存在则只更新传入字段。"""
    row = db.execute(
        select(LongMarchPersonLang).where(
            LongMarchPersonLang.person_id == person_id,
            LongMarchPersonLang.lang_code == lang_code,
        )
    ).scalar_one_or_none()
    if row is None:
        if not (name or "").strip():
            if values:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="首次填写该语言内容时，人物姓名不能为空",
                )
            return
        row = LongMarchPersonLang(
            person_id=person_id,
            lang_code=lang_code,
            person_name=name.strip(),
            life_brief=values.get("life_brief"),
            march_story=values.get("march_story"),
            history_evaluation=values.get("history_evaluation"),
        )
        db.add(row)
        return
    row.is_deleted = 0
    if name_provided and name is not None:
        row.person_name = name.strip()
    for field in ("life_brief", "march_story", "history_evaluation"):
        if field in values and values[field] is not None:
            setattr(row, field, values[field])


def _person_lang_values(fields: dict, lang_code: str) -> dict:
    """从扁平字段中提取某语言的文本字段。"""
    suffix = "zh" if lang_code == LANG_ZH else "en"
    return {
        key: fields.get(f"{key}_{suffix}")
        for key in ("life_brief", "march_story", "history_evaluation")
        if f"{key}_{suffix}" in fields
    }


@router.get("/persons")
def list_persons(
    keyword: str | None = Query(None, description="姓名关键词（中英文均可）"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """人物列表（含禁用数据），keyword 匹配中英文姓名。"""
    stmt = select(LongMarchPerson).where(LongMarchPerson.is_deleted == 0)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        matched = (
            select(LongMarchPersonLang.id)
            .where(
                LongMarchPersonLang.person_id == LongMarchPerson.id,
                LongMarchPersonLang.is_deleted == 0,
                LongMarchPersonLang.person_name.like(kw),
            )
            .exists()
        )
        stmt = stmt.where(matched)

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    rows = (
        db.execute(stmt.order_by(LongMarchPerson.id).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )
    lang_map = _person_langs(db, [p.id for p in rows])
    return ok(
        {"list": [_person_out(p, lang_map.get(p.id, {})) for p in rows], "total": total}
    )


@router.post("/persons")
def create_person(
    payload: PersonIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """新建人物（同时写入中英双语文本）。"""
    if not (payload.name_zh or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="人物中文姓名不能为空")

    person = LongMarchPerson(
        avatar_url=payload.avatar_url,
        birth_date=payload.birth_date,
        native_place=payload.native_place,
        duty=payload.duty,
        troop=payload.troop,
        enable=1 if payload.enable is None else payload.enable,
        created_by=user.username,
    )
    db.add(person)
    db.flush()

    fields = payload.model_dump(exclude_unset=True)
    _upsert_person_lang(
        db,
        person.id,
        LANG_ZH,
        payload.name_zh,
        _person_lang_values(fields, LANG_ZH),
        True,
    )
    if (payload.name_en or "").strip():
        _upsert_person_lang(
            db,
            person.id,
            LANG_EN,
            payload.name_en,
            _person_lang_values(fields, LANG_EN),
            True,
        )

    db.commit()
    db.refresh(person)
    return ok(
        _person_out(person, _person_langs(db, [person.id]).get(person.id, {})),
        message="人物已创建",
    )


@router.put("/persons/{person_id}")
def update_person(
    person_id: int,
    payload: PersonIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """更新人物（仅更新传入字段）。"""
    person = _get_person_or_404(db, person_id)
    fields = payload.model_dump(exclude_unset=True)

    for key in ("avatar_url", "birth_date", "native_place", "duty", "troop"):
        if key in fields:
            setattr(person, key, fields[key])
    if fields.get("enable") is not None:
        person.enable = fields["enable"]
    person.updated_by = user.username

    _upsert_person_lang(
        db,
        person.id,
        LANG_ZH,
        fields.get("name_zh"),
        _person_lang_values(fields, LANG_ZH),
        "name_zh" in fields,
    )
    _upsert_person_lang(
        db,
        person.id,
        LANG_EN,
        fields.get("name_en"),
        _person_lang_values(fields, LANG_EN),
        "name_en" in fields,
    )

    db.commit()
    db.refresh(person)
    return ok(
        _person_out(person, _person_langs(db, [person.id]).get(person.id, {})),
        message="人物已更新",
    )


@router.delete("/persons/{person_id}")
def delete_person(
    person_id: int,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """逻辑删除人物及其多语言文本。"""
    person = _get_person_or_404(db, person_id)
    person.is_deleted = 1
    for row in (
        db.execute(
            select(LongMarchPersonLang).where(
                LongMarchPersonLang.person_id == person_id,
                LongMarchPersonLang.is_deleted == 0,
            )
        )
        .scalars()
        .all()
    ):
        row.is_deleted = 1
    db.commit()
    return ok({"deleted": True}, message="人物已删除")


# ============================================================
# 7. 题库管理（A05）
# ============================================================
def _get_question_or_404(db: Session, question_id: int) -> ExamQuestion:
    row = db.execute(
        select(ExamQuestion).where(
            ExamQuestion.id == question_id, ExamQuestion.is_deleted == 0
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题目不存在")
    return row


def _question_langs(
    db: Session, question_ids: list[int]
) -> dict[int, dict[str, ExamQuestionLang]]:
    if not question_ids:
        return {}
    rows = (
        db.execute(
            select(ExamQuestionLang).where(
                ExamQuestionLang.question_id.in_(question_ids),
                ExamQuestionLang.is_deleted == 0,
            )
        )
        .scalars()
        .all()
    )
    result: dict[int, dict[str, ExamQuestionLang]] = {}
    for r in rows:
        result.setdefault(r.question_id, {})[r.lang_code] = r
    return result


def _question_options(
    db: Session, question_ids: list[int]
) -> dict[int, dict[str, list[dict]]]:
    """批量取选项（管理员视图保留 is_correct）。"""
    if not question_ids:
        return {}
    rows = (
        db.execute(
            select(ExamQuestionOption)
            .where(
                ExamQuestionOption.question_id.in_(question_ids),
                ExamQuestionOption.is_deleted == 0,
            )
            .order_by(ExamQuestionOption.sort, ExamQuestionOption.option_key)
        )
        .scalars()
        .all()
    )
    result: dict[int, dict[str, list[dict]]] = {}
    for r in rows:
        result.setdefault(r.question_id, {}).setdefault(r.lang_code, []).append(
            {
                "key": r.option_key,
                "text": r.option_text,
                "is_correct": int(r.is_correct or 0),
            }
        )
    return result


def _question_out(
    question: ExamQuestion,
    langs: dict[str, ExamQuestionLang],
    options: dict[str, list[dict]],
) -> dict:
    zh = langs.get(LANG_ZH)
    en = langs.get(LANG_EN)
    return {
        "id": question.id,
        "question_type": question.question_type,
        "battle_id": question.battle_id,
        "person_id": question.person_id,
        "difficulty": question.difficulty,
        "audit_status": question.audit_status,
        "title_zh": zh.question_title if zh else "",
        "title_en": en.question_title if en else None,
        "explain_zh": zh.answer_explain if zh else None,
        "explain_en": en.answer_explain if en else None,
        "options_zh": options.get(LANG_ZH, []),
        "options_en": options.get(LANG_EN, []),
    }


def _question_detail(db: Session, question: ExamQuestion) -> dict:
    """单题组装（含中英题干与选项）。"""
    langs = _question_langs(db, [question.id]).get(question.id, {})
    options = _question_options(db, [question.id]).get(question.id, {})
    return _question_out(question, langs, options)


def _upsert_question_lang(
    db: Session,
    question_id: int,
    lang_code: str,
    title: str | None,
    explain: str | None,
    title_provided: bool,
    explain_provided: bool,
) -> None:
    """写入题目多语言文本：不存在则新建（需题干），存在则只更新传入字段。"""
    row = db.execute(
        select(ExamQuestionLang).where(
            ExamQuestionLang.question_id == question_id,
            ExamQuestionLang.lang_code == lang_code,
        )
    ).scalar_one_or_none()
    if row is None:
        if not (title or "").strip():
            if title_provided or explain_provided:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="首次填写该语言内容时，题干不能为空",
                )
            return
        db.add(
            ExamQuestionLang(
                question_id=question_id,
                lang_code=lang_code,
                question_title=title.strip(),
                answer_explain=explain,
            )
        )
        return
    row.is_deleted = 0
    if title_provided and title is not None:
        row.question_title = title.strip()
    if explain_provided:
        row.answer_explain = explain


def _replace_options(
    db: Session, question_id: int, lang_code: str, options: list
) -> None:
    """重建某语言的选项（先删后插，保持排序）。"""
    for row in (
        db.execute(
            select(ExamQuestionOption).where(
                ExamQuestionOption.question_id == question_id,
                ExamQuestionOption.lang_code == lang_code,
            )
        )
        .scalars()
        .all()
    ):
        db.delete(row)
    db.flush()
    for index, opt in enumerate(options):
        data = opt.model_dump() if hasattr(opt, "model_dump") else dict(opt)
        key = str(data.get("key") or chr(65 + index))[:1].upper() or chr(65 + index)
        db.add(
            ExamQuestionOption(
                question_id=question_id,
                lang_code=lang_code,
                option_key=key,
                option_text=str(data.get("text") or ""),
                is_correct=1 if _to_int(data.get("is_correct")) == 1 else 0,
                sort=index,
            )
        )


@router.get("/questions")
def list_questions(
    lang: str = Query(LANG_ZH, description="关键词检索所用语言：zh-CN / en-US"),
    keyword: str | None = Query(None, description="题干关键词"),
    audit_status: int | None = Query(None, description="0待审核 1已审核 2驳回"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """题目列表（管理员视图：含 is_correct 与待审核题目）。"""
    stmt = select(ExamQuestion).where(ExamQuestion.is_deleted == 0)
    if audit_status is not None:
        stmt = stmt.where(ExamQuestion.audit_status == audit_status)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        matched = (
            select(ExamQuestionLang.id)
            .where(
                ExamQuestionLang.question_id == ExamQuestion.id,
                ExamQuestionLang.lang_code == lang,
                ExamQuestionLang.is_deleted == 0,
                ExamQuestionLang.question_title.like(kw),
            )
            .exists()
        )
        stmt = stmt.where(matched)

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    rows = (
        db.execute(stmt.order_by(ExamQuestion.id.desc()).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )
    ids = [q.id for q in rows]
    lang_map = _question_langs(db, ids)
    option_map = _question_options(db, ids)
    return ok(
        {
            "list": [
                _question_out(q, lang_map.get(q.id, {}), option_map.get(q.id, {}))
                for q in rows
            ],
            "total": total,
        }
    )


@router.post("/questions/generate")
def generate_questions(
    payload: GenerateQuestionIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """LLM 出题初稿：只依据库内真实史料，不写库，返回待人工复核的草稿。"""
    if payload.battle_id is None and payload.person_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请提供 battle_id（关联战斗）或 person_id（关联人物）作为出题依据",
        )
    lang = payload.lang if payload.lang in LANGS else LANG_ZH

    if payload.battle_id is not None:
        material = _battle_material(db, payload.battle_id, lang)
    else:
        material = _person_material(db, payload.person_id, lang)

    if not material.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="未找到可用于出题的史料文本，请先补全史料内容",
        )

    user_prompt = (
        f"出题数量：{payload.count}\n"
        f"出题语言：{lang}\n"
        "以下为可用史料原文（唯一出题依据）：\n"
        f"{material}\n\n"
        f"请严格依据上述史料生成 {payload.count} 道题目，只输出 JSON 数组。"
    )

    try:
        result = llm_client.chat(GENERATE_SYSTEM, user_prompt, max_tokens=2000)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM 未配置或生成失败：{exc}",
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM 未配置或生成失败：{exc}",
        )

    items = _parse_generated_questions(
        result.content, lang, payload.battle_id, payload.person_id
    )
    if not items:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM 未配置或生成失败：未解析出任何题目",
        )
    return ok(
        {"items": items, "note": "LLM 生成初稿，必须人工复核后入库"},
        message="生成完成",
    )


def _battle_material(db: Session, battle_id: int, lang: str) -> str:
    """读取战斗真实史料文本（优先目标语言，缺失回退中文）。"""
    battle = db.execute(
        select(LongMarchBattle).where(
            LongMarchBattle.id == battle_id, LongMarchBattle.is_deleted == 0
        )
    ).scalar_one_or_none()
    if battle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="关联战斗不存在")
    rows = (
        db.execute(
            select(LongMarchBattleLang).where(
                LongMarchBattleLang.battle_id == battle_id,
                LongMarchBattleLang.is_deleted == 0,
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="该战斗暂无史料文本，无法出题"
        )
    by_code = {r.lang_code: r for r in rows}
    row = by_code.get(lang) or by_code.get(LANG_ZH) or rows[0]
    parts = [
        ("【战斗故事梗概】", row.story_summary),
        ("【战斗详细过程】", row.battle_process),
        ("【历史作用与意义】", row.battle_significance),
    ]
    return "\n".join(f"{title}{text}" for title, text in parts if (text or "").strip())


def _person_material(db: Session, person_id: int, lang: str) -> str:
    """读取人物真实史料文本（优先目标语言，缺失回退中文）。"""
    person = db.execute(
        select(LongMarchPerson).where(
            LongMarchPerson.id == person_id, LongMarchPerson.is_deleted == 0
        )
    ).scalar_one_or_none()
    if person is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="关联人物不存在")
    rows = (
        db.execute(
            select(LongMarchPersonLang).where(
                LongMarchPersonLang.person_id == person_id,
                LongMarchPersonLang.is_deleted == 0,
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="该人物暂无史料文本，无法出题"
        )
    by_code = {r.lang_code: r for r in rows}
    row = by_code.get(lang) or by_code.get(LANG_ZH) or rows[0]
    parts = [
        ("【姓名】", row.person_name),
        ("【生平简介】", row.life_brief),
        ("【长征期间事迹】", row.march_story),
        ("【历史评价】", row.history_evaluation),
    ]
    return "\n".join(f"{title}{text}" for title, text in parts if (text or "").strip())


def _parse_generated_questions(
    content: str, lang: str, battle_id: int | None, person_id: int | None
) -> list[dict]:
    """解析 LLM 出题结果（容忍 ```json 代码块与前后解释文字）。"""
    text = (content or "").strip()
    block = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if block:
        text = block.group(1).strip()

    data = None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # 兜底：抓取最外层 JSON 数组
        array = re.search(r"\[.*\]", text, re.S)
        if array:
            try:
                data = json.loads(array.group(0))
            except json.JSONDecodeError:
                data = None
    if not isinstance(data, list):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM 未配置或生成失败：返回内容无法解析为题目 JSON 数组",
        )

    items: list[dict] = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()
        if not title:
            continue
        options: list[dict] = []
        for index, opt in enumerate(raw.get("options") or []):
            if not isinstance(opt, dict):
                continue
            key = str(opt.get("key") or chr(65 + index)).strip()[:1].upper() or chr(65 + index)
            options.append(
                {
                    "key": key,
                    "text": str(opt.get("text") or ""),
                    "is_correct": 1 if _to_int(opt.get("is_correct")) == 1 else 0,
                }
            )
        explain = raw.get("explain")
        explain = str(explain).strip() if explain is not None else None
        is_zh = lang == LANG_ZH
        items.append(
            {
                "question_type": _to_int(raw.get("question_type"), 1) or 1,
                "battle_id": battle_id,
                "person_id": person_id,
                "difficulty": _to_int(raw.get("difficulty"), 1) or 1,
                "title_zh": title if is_zh else "",
                "title_en": None if is_zh else title,
                "explain_zh": (explain or None) if is_zh else None,
                "explain_en": None if is_zh else (explain or None),
                "options_zh": options if is_zh else [],
                "options_en": [] if is_zh else options,
            }
        )
    return items


@router.post("/questions")
def create_question(
    payload: QuestionIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """新建题目（含中英题干/解析与选项）。"""
    fields = payload.model_dump(exclude_unset=True)
    if not (fields.get("title_zh") or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="中文题干不能为空")

    question = ExamQuestion(
        question_type=fields.get("question_type") or 1,
        battle_id=fields.get("battle_id"),
        person_id=fields.get("person_id"),
        difficulty=fields.get("difficulty") or 1,
        audit_status=fields.get("audit_status") if fields.get("audit_status") is not None else 0,
        created_by=user.username,
    )
    db.add(question)
    db.flush()

    _upsert_question_lang(
        db, question.id, LANG_ZH, fields.get("title_zh"), fields.get("explain_zh"), True, True
    )
    _upsert_question_lang(
        db,
        question.id,
        LANG_EN,
        fields.get("title_en"),
        fields.get("explain_en"),
        "title_en" in fields,
        "explain_en" in fields,
    )
    if fields.get("options_zh") is not None:
        _replace_options(db, question.id, LANG_ZH, fields["options_zh"])
    if fields.get("options_en") is not None:
        _replace_options(db, question.id, LANG_EN, fields["options_en"])

    db.commit()
    db.refresh(question)
    return ok(_question_detail(db, question), message="题目已创建")


@router.put("/questions/{question_id}")
def update_question(
    question_id: int,
    payload: QuestionIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """更新题目（仅更新传入字段，options 先删后插）。"""
    question = _get_question_or_404(db, question_id)
    fields = payload.model_dump(exclude_unset=True)

    for key in ("question_type", "battle_id", "person_id", "difficulty", "audit_status"):
        if key in fields and fields[key] is not None:
            setattr(question, key, fields[key])

    _upsert_question_lang(
        db,
        question.id,
        LANG_ZH,
        fields.get("title_zh"),
        fields.get("explain_zh"),
        "title_zh" in fields,
        "explain_zh" in fields,
    )
    _upsert_question_lang(
        db,
        question.id,
        LANG_EN,
        fields.get("title_en"),
        fields.get("explain_en"),
        "title_en" in fields,
        "explain_en" in fields,
    )
    if fields.get("options_zh") is not None:
        _replace_options(db, question.id, LANG_ZH, fields["options_zh"])
    if fields.get("options_en") is not None:
        _replace_options(db, question.id, LANG_EN, fields["options_en"])

    db.commit()
    db.refresh(question)
    return ok(_question_detail(db, question), message="题目已更新")


@router.patch("/questions/{question_id}/audit")
def audit_question(
    question_id: int,
    payload: AuditIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """题目审核：0待审核 1已审核 2驳回。"""
    if payload.audit_status not in (0, 1, 2):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="审核状态取值非法（0待审核 1已审核 2驳回）",
        )
    question = _get_question_or_404(db, question_id)
    question.audit_status = payload.audit_status
    db.commit()
    db.refresh(question)
    return ok(_question_detail(db, question), message="审核状态已更新")


@router.delete("/questions/{question_id}")
def delete_question(
    question_id: int,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """逻辑删除题目及其文本/选项。"""
    question = _get_question_or_404(db, question_id)
    question.is_deleted = 1
    for row in (
        db.execute(
            select(ExamQuestionLang).where(ExamQuestionLang.question_id == question_id)
        )
        .scalars()
        .all()
    ):
        row.is_deleted = 1
    for row in (
        db.execute(
            select(ExamQuestionOption).where(ExamQuestionOption.question_id == question_id)
        )
        .scalars()
        .all()
    ):
        row.is_deleted = 1
    db.commit()
    return ok({"deleted": True}, message="题目已删除")


# ============================================================
# 8. 素材资源库（A06）
# ============================================================
def _get_asset_or_404(db: Session, asset_id: int) -> ResourceAsset:
    row = db.execute(
        select(ResourceAsset).where(
            ResourceAsset.id == asset_id, ResourceAsset.is_deleted == 0
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="素材不存在")
    return row


def _asset_out(asset: ResourceAsset) -> dict:
    return {
        "id": asset.id,
        "asset_type": asset.asset_type,
        "asset_url": asset.asset_url,
        "asset_name": asset.asset_name,
        "name_zh": asset.name_zh,
        "name_en": asset.name_en,
        "desc_zh": asset.desc_zh,
        "desc_en": asset.desc_en,
        "subtitle_zh_url": asset.subtitle_zh_url,
        "subtitle_en_url": asset.subtitle_en_url,
        "copyright_desc": asset.copyright_desc,
        "audit_status": asset.audit_status,
        "file_size": asset.file_size,
        "duration": asset.duration,
        "created_at": asset.created_at,
    }


@router.get("/assets")
def list_assets(
    asset_type: int | None = Query(None, description="1图片 2音频 3视频"),
    audit_status: int | None = Query(None, description="0待审核 1已审核 2驳回"),
    keyword: str | None = Query(None, description="素材名称关键词"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """素材列表：类型 / 审核状态 / 关键词筛选。"""
    stmt = select(ResourceAsset).where(ResourceAsset.is_deleted == 0)
    if asset_type is not None:
        stmt = stmt.where(ResourceAsset.asset_type == asset_type)
    if audit_status is not None:
        stmt = stmt.where(ResourceAsset.audit_status == audit_status)
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                ResourceAsset.asset_name.like(kw),
                ResourceAsset.name_zh.like(kw),
                ResourceAsset.name_en.like(kw),
            )
        )

    total = int(db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one())
    rows = (
        db.execute(
            stmt.order_by(ResourceAsset.id.desc()).offset((page - 1) * page_size).limit(page_size)
        )
        .scalars()
        .all()
    )
    return ok({"list": [_asset_out(a) for a in rows], "total": total})


@router.post("/assets")
def create_asset(
    payload: AssetIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """新建素材记录（素材文件可先上传后登记，或直接登记外链）。"""
    if not (payload.asset_url or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="素材地址不能为空")
    asset_type = payload.asset_type if payload.asset_type is not None else 1
    if asset_type not in (1, 2, 3):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="素材类型取值非法（1图片 2音频 3视频）"
        )
    asset = ResourceAsset(
        asset_type=asset_type,
        asset_url=payload.asset_url.strip(),
        asset_name=payload.asset_name,
        name_zh=payload.name_zh,
        name_en=payload.name_en,
        desc_zh=payload.desc_zh,
        desc_en=payload.desc_en,
        subtitle_zh_url=payload.subtitle_zh_url,
        subtitle_en_url=payload.subtitle_en_url,
        copyright_desc=payload.copyright_desc,
        audit_status=payload.audit_status if payload.audit_status is not None else 0,
        file_size=payload.file_size,
        duration=payload.duration,
        created_by=user.username,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return ok(_asset_out(asset), message="素材已创建")


@router.put("/assets/{asset_id}")
def update_asset(
    asset_id: int,
    payload: AssetIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """更新素材（仅更新传入字段）。"""
    asset = _get_asset_or_404(db, asset_id)
    fields = payload.model_dump(exclude_unset=True)
    for key in (
        "asset_type",
        "asset_url",
        "asset_name",
        "name_zh",
        "name_en",
        "desc_zh",
        "desc_en",
        "subtitle_zh_url",
        "subtitle_en_url",
        "copyright_desc",
        "audit_status",
        "file_size",
        "duration",
    ):
        if key in fields and fields[key] is not None:
            setattr(asset, key, fields[key])
    db.commit()
    db.refresh(asset)
    return ok(_asset_out(asset), message="素材已更新")


@router.patch("/assets/{asset_id}/audit")
def audit_asset(
    asset_id: int,
    payload: AuditIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """素材审核：0待审核 1审核通过 2驳回。"""
    if payload.audit_status not in (0, 1, 2):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="审核状态取值非法（0待审核 1审核通过 2驳回）",
        )
    asset = _get_asset_or_404(db, asset_id)
    asset.audit_status = payload.audit_status
    db.commit()
    db.refresh(asset)
    return ok(_asset_out(asset), message="审核状态已更新")


@router.delete("/assets/{asset_id}")
def delete_asset(
    asset_id: int,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """逻辑删除素材。"""
    asset = _get_asset_or_404(db, asset_id)
    asset.is_deleted = 1
    db.commit()
    return ok({"deleted": True}, message="素材已删除")


@router.post("/upload")
def upload_asset(
    payload: UploadIn,
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_admin),
):
    """base64 上传素材：落盘到 static/uploads 并登记资源记录（默认待审核）。"""
    raw = _DATA_URL_RE.sub("", (payload.content_base64 or "").strip())
    raw = re.sub(r"\s+", "", raw)
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传内容为空")
    try:
        content = base64.b64decode(raw + "=" * (-len(raw) % 4))
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="base64 内容解析失败")

    if len(content) > settings.upload_max_bytes:
        limit = settings.upload_max_bytes
        readable = f"{limit // 1024} KB" if limit >= 1024 else f"{limit} 字节"
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"文件过大，最大允许 {readable}",
        )

    filename = Path(payload.filename.strip()).name
    ext = Path(filename).suffix.lower().lstrip(".") or "bin"
    # 内容校验：扩展名白名单 + 文件头魔数 + 图片尺寸上限（详见 app/core/uploads.py）
    problem = validate_upload(ext, content)
    if problem:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=problem)
    asset_type = payload.asset_type if payload.asset_type is not None else EXT_ASSET_TYPE.get(ext, 1)
    if asset_type not in (1, 2, 3):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="素材类型取值非法（1图片 2音频 3视频）"
        )

    # 存储后端抽象：local 落盘 static/uploads；oss 走对象存储（多实例共享，P1-11）
    try:
        saved = save_bytes(filename or f"upload.{ext}", content, subdir="uploads")
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    stored_url: str = saved["url"]

    asset = ResourceAsset(
        asset_type=asset_type,
        asset_url=stored_url,
        asset_name=payload.asset_name or filename or Path(stored_url).name,
        name_zh=payload.name_zh,
        name_en=payload.name_en,
        desc_zh=payload.desc_zh,
        desc_en=payload.desc_en,
        copyright_desc=payload.copyright_desc,
        audit_status=0,
        file_size=len(content),
        created_by=user.username,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return ok(_asset_out(asset), message="上传成功，等待审核")


# ============================================================
# 9. 学习数据统计（A08）
# ============================================================
@router.get("/stats/exam")
def exam_stats(
    top: int = Query(10, ge=1, le=50, description="高频错题返回条数"),
    db: Session = Depends(get_db),
    user: SysUser = Depends(require_staff),
):
    """答题数据统计：总量 / 正确率 / 高频错题 / 分题型正确率。"""
    attempts = _count(db, UserExamRecord)
    users = int(
        db.execute(select(func.count(func.distinct(UserExamRecord.user_id)))).scalar_one()
    )
    questions = _count(db, ExamQuestion, ExamQuestion.is_deleted == 0)
    right_total = _count(db, UserExamRecord, UserExamRecord.is_right == 1)
    accuracy = round(right_total * 100.0 / attempts, 2) if attempts else 0.0

    # 高频错题：按 question_id 统计错答次数倒序
    wrong_rows = db.execute(
        select(UserExamRecord.question_id, func.count().label("wrong_count"))
        .where(UserExamRecord.is_right == 0)
        .group_by(UserExamRecord.question_id)
        .order_by(func.count().desc(), UserExamRecord.question_id)
        .limit(top)
    ).all()
    wrong_ids = [int(qid) for qid, _ in wrong_rows]

    titles: dict[int, str] = {}
    answered_map: dict[int, int] = {}
    if wrong_ids:
        for qid, title in db.execute(
            select(ExamQuestionLang.question_id, ExamQuestionLang.question_title).where(
                ExamQuestionLang.question_id.in_(wrong_ids),
                ExamQuestionLang.lang_code == LANG_ZH,
                ExamQuestionLang.is_deleted == 0,
            )
        ).all():
            titles[int(qid)] = title or ""
        for qid, cnt in db.execute(
            select(UserExamRecord.question_id, func.count())
            .where(UserExamRecord.question_id.in_(wrong_ids))
            .group_by(UserExamRecord.question_id)
        ).all():
            answered_map[int(qid)] = int(cnt)

    high_frequency_wrong = [
        {
            "question_id": int(qid),
            "title": titles.get(int(qid), "")[:100],
            "wrong_count": int(wrong_count),
            "answered": answered_map.get(int(qid), 0),
        }
        for qid, wrong_count in wrong_rows
    ]

    # 分题型统计
    by_type_rows = db.execute(
        select(
            ExamQuestion.question_type,
            func.count().label("answered"),
            func.sum(case((UserExamRecord.is_right == 1, 1), else_=0)).label("right"),
        )
        .select_from(UserExamRecord)
        .join(ExamQuestion, ExamQuestion.id == UserExamRecord.question_id)
        .group_by(ExamQuestion.question_type)
        .order_by(ExamQuestion.question_type)
    ).all()

    return ok(
        {
            "attempts": attempts,
            "users": users,
            "questions": questions,
            "accuracy": accuracy,
            "high_frequency_wrong": high_frequency_wrong,
            "by_type": [
                {
                    "question_type": int(qtype),
                    "answered": int(answered or 0),
                    "right": int(right_cnt or 0),
                }
                for qtype, answered, right_cnt in by_type_rows
            ],
        }
    )
