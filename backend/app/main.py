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

from app.config import DEFAULT_DEV_SECRET, settings
from app.core.audit import AuditLogMiddleware
from app.core.http_guard import RequestContextMiddleware, SecurityHeadersMiddleware
from app.core.logging_setup import setup_logging
from app.core.rate_limit import BUCKET_API, BUCKET_EXPENSIVE, BUCKET_LOGIN, RateLimitMiddleware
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
from app.services.task_lock import run_with_lock

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
# 控制台之外再落一份到 backend/logs/uvicorn.err.log（按大小轮转），便于事后排查
LOG_FILE = setup_logging()
logger = logging.getLogger("longmarch")
logger.info("日志文件：%s", LOG_FILE)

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


def _guard_secret_key() -> None:
    """P0 安全守卫：非 debug 模式若仍用开发默认密钥则拒绝启动（防 JWT 伪造）。"""
    if settings.require_secure_secret and not settings.debug and settings.secret_key == DEFAULT_DEV_SECRET:
        raise RuntimeError(
            "检测到 SECRET_KEY 仍为开发默认值。请在 backend/.env 设置随机 SECRET_KEY 后重启："
            '  SECRET_KEY="<至少 32 位随机字符串>"'
        )


def _warn_default_passwords() -> None:
    """启动自检：若仍有账号使用文档默认口令，打印醒目警告（不阻断启动，便于课堂演示环境）。"""
    try:
        from sqlalchemy import text

        from app.database import SessionLocal
        from app.core.security import verify_password

        known = {"admin": "Admin@123456", "teacher": "Admin@123456", "learner": "Learner@123456"}
        db = SessionLocal()
        try:
            rows = db.execute(text("select username, password_hash from sys_user")).fetchall()
        finally:
            db.close()
        weak = [u for u, h in rows if u in known and verify_password(known[u], h)]
        if weak:
            logger.warning(
                "⚠ 以下账号仍在使用文档默认口令，上线前必须修改：%s（可用 scripts/set_passwords.py）",
                "、".join(weak),
            )
    except Exception:  # noqa: BLE001 - 自检失败不影响启动
        logger.debug("默认口令自检跳过（数据库不可用）", exc_info=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    _guard_secret_key()
    _warn_default_passwords()
    if settings.scheduler_mode == "external":
        # 多实例部署：调度交给独立 worker.py，避免 N 个实例重复执行
        logger.info("SCHEDULER_MODE=external：本实例不启动进程内定时任务（由 backend/worker.py 负责）")
    else:
        # 任务外层加"单跑锁"：即使误起了多实例，同一时刻也只有一个实例真正执行
        scheduler.add_job(
            lambda: run_with_lock("daily_crawl", run_crawl, 3600),
            "cron",
            hour=3,
            minute=0,
            id="daily_crawl",
            replace_existing=True,
        )
        # TTS 缓存：每月 1 日 04:00 自动清理一次（其余时间手工清理，见 POST /api/tts/cache/cleanup）
        scheduler.add_job(
            lambda: run_with_lock("tts_cleanup", _cleanup_tts_cache, 1800),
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
        if settings.scheduler_mode != "external":
            scheduler.shutdown(wait=False)
            logger.info("定时任务已停止")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="红军长征足迹数字展系统后端 API（FastAPI 单体）",
    lifespan=lifespan,
)

# 中间件顺序（Starlette：后添加者更外层，即先执行）
# 期望自外向内：CORS → 请求 ID/访问日志 → 安全响应头 → 后台写操作审计 → 限流
if settings.rate_limit_enabled:
    app.add_middleware(
        RateLimitMiddleware,
        limits={
            BUCKET_LOGIN: settings.rate_limit_login_per_min,
            BUCKET_EXPENSIVE: settings.rate_limit_expensive_per_min,
            BUCKET_API: settings.rate_limit_api_per_min,
        },
    )
app.add_middleware(AuditLogMiddleware)
if settings.security_headers_enabled:
    app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestContextMiddleware)
# CORS 放最外层：预检请求先被处理，且不受限流影响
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
