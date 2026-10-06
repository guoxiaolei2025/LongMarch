"""FastAPI 入口：路由装配、静态资源挂载、进程内定时任务。

定时任务（APScheduler，随后端进程启停）：
- 知识库自动采集：每日 03:00；
- TTS 音频缓存清理：**每月 1 日 04:00**（音频为可再生资源，无需高频清理；
  其余时间如需清理请调用后台接口 ``POST /api/tts/cache/cleanup`` 手工执行）。
长期无人值守部署请改用系统级任务计划（见 docs/部署与运维说明），或 DSH 自动化。
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers import (
    admin,
    admin_knowledge,
    auth,
    battle,
    exam,
    knowledge,
    map,
    person,
    site,
    tts,
)
from app.services.crawler import run_crawl

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("longmarch")

# 静态资源目录（TTS 音频缓存、后台后台上传素材）
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)

scheduler = BackgroundScheduler()


def _cleanup_tts_cache() -> None:
    """定时清理 TTS 缓存（失败不影响其它任务）。"""
    try:
        from app.services.tts_cache import cleanup_cache

        logger.info("TTS 缓存清理完成：%s", cleanup_cache())
    except Exception:  # noqa: BLE001 - 定时任务必须吞掉异常，避免调度器中断
        logger.exception("TTS 缓存清理失败")


@asynccontextmanager
async def lifespan(_: FastAPI):
    scheduler.add_job(
        run_crawl, "cron", hour=3, minute=0, id="daily_crawl", replace_existing=True
    )
    # TTS 缓存：每月 1 日 04:00 自动清理一次（其余时间手工清理，见 POST /api/tts/cache/cleanup）
    scheduler.add_job(
        _cleanup_tts_cache,
        "cron",
        day=1,
        hour=4,
        minute=0,
        id="monthly_tts_cache_cleanup",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "定时任务已启动：知识库采集=每日 03:00；TTS 缓存清理=每月 1 日 04:00（其余时间可调用接口手工清理）"
    )
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)
        logger.info("定时任务已停止")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="红军长征足迹数字展系统后端 API（FastAPI 单体）",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------- 路由 ----------
app.include_router(auth.router, prefix="/api/auth", tags=["auth 认证"])
app.include_router(site.router, prefix="/api/site", tags=["site 站点配置"])
app.include_router(map.router, prefix="/api/map", tags=["map 地图"])
app.include_router(battle.router, prefix="/api/battle", tags=["battle 战斗详情"])
app.include_router(person.router, prefix="/api/person", tags=["person 人物专题"])
app.include_router(exam.router, prefix="/api/question", tags=["question 答题研学"])
app.include_router(knowledge.router, prefix="/api/knowledge", tags=["knowledge 知识库"])
app.include_router(tts.router, prefix="/api/tts", tags=["tts 语音合成"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin 管理后台"])
app.include_router(admin_knowledge.router, prefix="/api/admin", tags=["admin 知识库管理"])

# ---------- 静态资源 ----------
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def root():
    return JSONResponse(
        {
            "app": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health",
        }
    )


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "version": settings.app_version}
