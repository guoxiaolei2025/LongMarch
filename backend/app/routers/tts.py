"""TTS 语音合成路由（/api/tts）：在线合成 + 缓存管理。

音色映射、缓存键、落盘与 LRU 清理全部复用 ``app.services.tts_cache``：
- ``POST /speak``：文本合成（命中缓存返回文件并标注 ``X-Audio-Cache: hit``；合成失败统一 503，
  详细堆栈见日志 ``longmarch.tts``，落盘于 ``backend/logs/uvicorn.err.log``）；
- ``GET  /cache/stats``：缓存统计（管理员/讲师）；
- ``POST /cache/cleanup``：按 LRU 清理（仅管理员）。

英文校验：``VOICE_MAP["en-US"]`` 提供 narrator=AriaNeural / narrator_male=GuyNeural /
poem=GuyNeural 三档音色，前端切英文后讲解与诗词均可正常合成。
"""

import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.core.security import require_admin, require_staff
from app.schemas.common import ok
from app.services import tts_cache
from app.services.tts_cache import (  # noqa: F401  （VOICE_MAP 供外部核对英文音色）
    AUDIO_CACHE_DIR,
    VOICE_MAP,
    cache_key,
    cache_stats,
    cleanup_cache,
    synth_to_cache,
)

router = APIRouter()


class TTSRequest(BaseModel):
    text: str
    voice_type: str = "narrator"
    lang: str = "zh-CN"


class CleanupIn(BaseModel):
    """缓存清理参数：缺省使用 settings.tts_cache_max_files。"""

    max_files: int | None = None


@router.post("/speak")
async def speak(req: TTSRequest):
    """TTS：POST body 传文本（避免 GET URL 截断），优先读本地缓存。"""
    text = req.text.strip()
    if not text:
        return {"error": "empty text"}

    fname = cache_key(text, req.voice_type, req.lang)
    fpath = AUDIO_CACHE_DIR / fname

    if fpath.exists() and fpath.stat().st_size > 0:
        tts_cache.touch_access(fpath)  # 刷新访问时间，供 LRU 使用
        return FileResponse(fpath, media_type="audio/mpeg", headers={"X-Audio-Cache": "hit"})

    # 未命中：走统一合成服务（原子落盘，避免并发生成半截文件）
    try:
        fname, _hit = await synth_to_cache(text, voice_type=req.voice_type, lang=req.lang)
    except Exception as exc:  # 统一 503，与 battle 路由一致；原因见日志 longmarch.tts
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    data = (AUDIO_CACHE_DIR / fname).read_bytes()

    return StreamingResponse(
        io.BytesIO(data),
        media_type="audio/mpeg",
        headers={"X-Audio-Cache": "miss"},
    )


@router.get("/cache/stats")
def tts_cache_stats(_user=Depends(require_staff)):
    """TTS 缓存统计（管理员/讲师可见）。"""
    return ok(cache_stats())


@router.post("/cache/cleanup")
def tts_cache_cleanup(payload: CleanupIn | None = None, _user=Depends(require_admin)):
    """按 LRU 清理 TTS 缓存（管理员）。

    缺省上限取 settings.tts_cache_max_files；至少保留 1 个文件；
    删除失败的文件跳过并计入 kept。
    """
    payload = payload or CleanupIn()
    return ok(cleanup_cache(payload.max_files))
