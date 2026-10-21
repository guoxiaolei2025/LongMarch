"""TTS 音频缓存服务：音色映射、缓存键、合成落盘与 LRU 清理。

设计要点：
- 缓存目录固定为 ``backend/static/audio``，文件名由 ``cache_key`` 生成（同文本+音色+语言复用同一文件）；
- 合成采用「先写临时文件 → ``os.replace`` 原子替换」，避免并发或中断产生半截 MP3；
- LRU 依据文件访问时间 ``st_atime``（Windows 上取不到时回退 ``st_mtime``）：命中缓存会
  ``os.utime`` 刷新访问时间，清理时最旧优先删除，并强制至少保留 1 个文件。

本模块被 ``app/routers/tts.py``（在线 TTS）与 ``app/routers/battle.py``（诗词/讲解音轨）共用。
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from pathlib import Path

import edge_tts

from app.config import settings

logger = logging.getLogger("longmarch.tts")

# 本地音频缓存目录（长期复用）：backend/static/audio
AUDIO_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "audio"
AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# 音色映射：语言 → voice_type → Edge TTS 音色名
#
# 三个使用场景（前端「系统设置 → 音色」按场景分别设置男/女声）：
#   - 战斗讲解  narrator（女） / narrator_male（男）
#   - 诗词朗诵  poem_female（女） / poem（男，默认，音色更沉稳）
#   - 人物朗读  narrator（女） / narrator_male（男）
VOICE_MAP: dict[str, dict[str, str]] = {
    "zh-CN": {
        "narrator": "zh-CN-XiaoxiaoNeural",        # 女声讲解 / 女声朗读
        "narrator_male": "zh-CN-YunjianNeural",    # 男声讲解 / 男声朗读
        "poem": "zh-CN-YunjianNeural",             # 男声诗词朗诵
        "poem_female": "zh-CN-XiaoxiaoNeural",     # 女声诗词朗诵
    },
    "en-US": {
        "narrator": "en-US-AriaNeural",
        "narrator_male": "en-US-GuyNeural",
        "poem": "en-US-GuyNeural",
        "poem_female": "en-US-AriaNeural",
    },
}


def cache_key(text: str, voice_type: str, lang: str) -> str:
    """生成缓存文件名：``{voice_type}_{lang}_{md5前12位}.mp3``。"""
    h = hashlib.md5(f"{voice_type}|{lang}|{text}".encode("utf-8")).hexdigest()[:12]
    return f"{voice_type}_{lang}_{h}.mp3"


def resolve_voice(voice_type: str, lang: str) -> str:
    """把 voice_type 解析为 Edge TTS 音色名。

    - ``narrator`` / ``narrator_male`` / ``poem`` / ``poem_female`` 走 VOICE_MAP；
    - 直接传入完整音色名（含 ``Neural``）时原样使用，便于临时试听与后台调试；
    - 其他未知值回退该语言的 narrator。
    """
    voices = VOICE_MAP.get(lang, VOICE_MAP["zh-CN"])
    if voice_type in voices:
        return voices[voice_type]
    if voice_type and voice_type.endswith("Neural"):
        return voice_type
    return voices["narrator"]


def touch_access(path: Path) -> None:
    """刷新文件访问时间（LRU 排序依据）。"""
    try:
        os.utime(path)
    except OSError:
        pass


def _friendly_error(exc: BaseException) -> RuntimeError:
    """把 edge-tts 的典型故障翻译成可操作的中文提示。

    原始异常不丢弃：写进日志（``logger.exception``）并作为 ``__cause__`` 保留。
    """
    msg = f"{type(exc).__name__}: {exc}"
    if "403" in msg or "WSServerHandshakeError" in msg:
        # 最常见：微软 Edge 朗读服务拒绝旧版鉴权参数（历史上多次随服务端变更出现）
        return RuntimeError(
            "语音服务鉴权被拒绝（HTTP 403）：edge-tts 版本过旧或出口 IP 被微软风控拦截。"
            "请先升级依赖（pip install -U edge-tts）后重启后端；升级无效时请更换网络出口。"
        )
    if "Timeout" in msg or "Cannot connect" in msg or "Name or service not known" in msg:
        return RuntimeError(
            f"语音服务连接失败（{msg.splitlines()[0]}）：请检查本机能否访问 speech.platform.bing.com:443"
        )
    return RuntimeError(f"语音合成失败：{msg}")


async def synth_to_cache(
    text: str,
    voice_type: str = "narrator",
    lang: str = "zh-CN",
    rate: str = "-5%",
) -> tuple[str, bool]:
    """合成语音并写入缓存目录。

    返回 ``(文件名, 是否命中缓存)``；命中时直接复用已有文件并刷新访问时间。
    合成失败（含空结果）会抛异常，不留下半截文件。
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("待合成文本为空")

    fname = cache_key(text, voice_type, lang)
    fpath = AUDIO_CACHE_DIR / fname
    if fpath.exists() and fpath.stat().st_size > 0:
        touch_access(fpath)
        return fname, True

    voice = resolve_voice(voice_type, lang)
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)

    # 先写同目录临时文件，成功后原子替换，避免半截文件被当作有效缓存
    tmp = AUDIO_CACHE_DIR / f".{fname}.{os.getpid()}.tmp"
    try:
        try:
            with open(tmp, "wb") as fp:
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        fp.write(chunk["data"])
        except Exception as exc:
            # 完整堆栈（含 edge-tts 原始异常）落日志，再把典型故障翻译成可操作提示抛给上层
            logger.exception(
                "edge-tts 合成失败：voice=%s lang=%s 文本长度=%d 缓存文件=%s",
                voice,
                lang,
                len(text),
                fname,
            )
            raise _friendly_error(exc) from exc

        if tmp.stat().st_size == 0:
            logger.error("edge-tts 合成结果为空：voice=%s lang=%s 文本长度=%d", voice, lang, len(text))
            raise RuntimeError("TTS 合成结果为空")
        os.replace(tmp, fpath)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return fname, False


def _access_ts(path: Path) -> float:
    """取文件访问时间用于 LRU；取不到时回退修改时间/当前时间。"""
    try:
        st = path.stat()
        return st.st_atime or st.st_mtime
    except OSError:
        return time.time()


def cache_stats() -> dict:
    """缓存统计：文件数 / 占用字节 / 上限。"""
    files = [p for p in AUDIO_CACHE_DIR.glob("*.mp3") if p.is_file()]
    total = 0
    for p in files:
        try:
            total += p.stat().st_size
        except OSError:
            continue
    return {"files": len(files), "bytes": total, "max_files": settings.tts_cache_max_files}


def cleanup_cache(max_files: int | None = None) -> dict:
    """按 LRU 清理缓存，返回 ``{removed, kept, bytes_freed}``。

    - ``max_files`` 缺省取 ``settings.tts_cache_max_files``；
    - 至少保留 1 个文件（``max_files`` 小于 1 按 1 处理）；
    - 删除失败的文件跳过并计入 kept。
    """
    limit = settings.tts_cache_max_files if max_files is None else int(max_files)
    limit = max(1, limit)

    files = [p for p in AUDIO_CACHE_DIR.glob("*.mp3") if p.is_file()]
    files.sort(key=_access_ts)  # 最旧（访问时间最早）优先删除

    removed = 0
    bytes_freed = 0
    kept = 0
    excess = len(files) - limit
    for path in files[:max(0, excess)]:
        try:
            size = path.stat().st_size
            path.unlink()
        except OSError:
            kept += 1  # 被占用/无权限：跳过，视为保留
            continue
        removed += 1
        bytes_freed += size
    kept += len(files) - max(0, excess)
    return {"removed": removed, "kept": kept, "bytes_freed": bytes_freed}
