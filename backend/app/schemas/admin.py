"""管理员后台请求体模型（/api/admin）。

响应统一走 ``app.schemas.common.ok``，因此这里只定义入参模型；
字段名与 ``frontend/src/types.ts`` 中的 AdminXxx 类型保持一致。
除创建类接口外，字段一律可选（PUT/PATCH 只更新传入字段）。
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ------------------------------------------------------------
# 用户管理
# ------------------------------------------------------------
class UserCreateIn(BaseModel):
    """新建账号：默认研学学习者角色。"""

    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    nickname: str | None = Field(default=None, max_length=64)
    role: int | None = None


class UserUpdateIn(BaseModel):
    """修改账号：昵称 / 角色 / 启停 / 重置密码（均可缺省）。"""

    nickname: str | None = Field(default=None, max_length=64)
    role: int | None = None
    enable: int | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)


# ------------------------------------------------------------
# 系统配置
# ------------------------------------------------------------
class ConfigItemIn(BaseModel):
    cfg_key: str = Field(min_length=1, max_length=64)
    cfg_value: str | None = None
    remark: str | None = Field(default=None, max_length=255)


class ConfigSaveIn(BaseModel):
    items: list[ConfigItemIn] = Field(default_factory=list)


# ------------------------------------------------------------
# 战斗节点（A03）
# ------------------------------------------------------------
class NodeIn(BaseModel):
    """点位扁平字段（中英双语文本分别写入 long_march_node_lang）。"""

    node_type: int | None = None
    node_sort: int | None = None
    longitude: float | None = None
    latitude: float | None = None
    icon_key: str | None = Field(default=None, max_length=64)
    enable: int | None = None
    name_zh: str | None = Field(default=None, max_length=255)
    name_en: str | None = Field(default=None, max_length=255)
    brief_zh: str | None = None
    brief_en: str | None = None


class BattleLangIn(BaseModel):
    """单语言战斗详情文本。"""

    story_summary: str | None = None
    battle_process: str | None = None
    battle_significance: str | None = None


class BattleIn(BaseModel):
    """战斗详情（langs 形如 {"zh-CN": {...}, "en-US": {...}}）。"""

    enemy_troop_num: str | None = Field(default=None, max_length=128)
    our_troop_num: str | None = Field(default=None, max_length=128)
    enemy_equipment: str | None = None
    our_equipment: str | None = None
    battle_start_date: str | None = None
    battle_end_date: str | None = None
    enable: int | None = None
    langs: dict[str, BattleLangIn] | None = None


# ------------------------------------------------------------
# 人物（A04）
# ------------------------------------------------------------
class PersonIn(BaseModel):
    """人物扁平字段（中英双语文本写入 long_march_person_lang）。"""

    avatar_url: str | None = Field(default=None, max_length=512)
    birth_date: str | None = Field(default=None, max_length=64)
    native_place: str | None = Field(default=None, max_length=255)
    duty: str | None = Field(default=None, max_length=128)
    troop: str | None = Field(default=None, max_length=255)
    enable: int | None = None
    name_zh: str | None = Field(default=None, max_length=255)
    name_en: str | None = Field(default=None, max_length=255)
    life_brief_zh: str | None = None
    life_brief_en: str | None = None
    march_story_zh: str | None = None
    march_story_en: str | None = None
    history_evaluation_zh: str | None = None
    history_evaluation_en: str | None = None


# ------------------------------------------------------------
# 题库（A05）
# ------------------------------------------------------------
class QuestionOptionIn(BaseModel):
    """管理员可见的选项（含 is_correct）。"""

    key: str = Field(default="A", max_length=1)
    text: str = ""
    is_correct: int | None = 0


class QuestionIn(BaseModel):
    """题目扁平字段：题干/解析按语言分列，options 按语言分组。"""

    question_type: int | None = None
    battle_id: int | None = None
    person_id: int | None = None
    difficulty: int | None = None
    audit_status: int | None = None
    title_zh: str | None = None
    title_en: str | None = None
    explain_zh: str | None = None
    explain_en: str | None = None
    options_zh: list[QuestionOptionIn] | None = None
    options_en: list[QuestionOptionIn] | None = None


class AuditIn(BaseModel):
    audit_status: int


class GenerateQuestionIn(BaseModel):
    """LLM 出题参数：史料来源为战斗或人物。"""

    battle_id: int | None = None
    person_id: int | None = None
    count: int = Field(default=3, ge=1, le=20)
    lang: str = "zh-CN"


# ------------------------------------------------------------
# 素材资源库（A06）
# ------------------------------------------------------------
class AssetIn(BaseModel):
    asset_type: int | None = None
    asset_url: str | None = Field(default=None, max_length=1024)
    asset_name: str | None = Field(default=None, max_length=255)
    name_zh: str | None = Field(default=None, max_length=255)
    name_en: str | None = Field(default=None, max_length=255)
    desc_zh: str | None = None
    desc_en: str | None = None
    subtitle_zh_url: str | None = Field(default=None, max_length=512)
    subtitle_en_url: str | None = Field(default=None, max_length=512)
    copyright_desc: str | None = None
    audit_status: int | None = None
    file_size: int | None = None
    duration: int | None = None


class UploadIn(BaseModel):
    """base64 JSON 通道上传（避免引入 python-multipart 依赖）。"""

    filename: str = Field(min_length=1, max_length=255)
    content_base64: str
    asset_type: int | None = None
    asset_name: str | None = Field(default=None, max_length=255)
    name_zh: str | None = Field(default=None, max_length=255)
    name_en: str | None = Field(default=None, max_length=255)
    desc_zh: str | None = None
    desc_en: str | None = None
    copyright_desc: str | None = None
