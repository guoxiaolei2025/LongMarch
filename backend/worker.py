"""独立定时任务进程（多实例部署，P1-11）。

为什么单独跑：多实例部署时若每个 API 进程都内置 APScheduler，同一时刻会有 N 个实例
同时执行采集/清理。``SCHEDULER_MODE=external`` 让 API 进程不再启动调度器，改由本进程
（可起 1~N 个副本）统一执行；任务内部再用 Redis 锁保证"同一任务只跑一次"。

启动（在 backend/ 下）：
    .\\.venv\\Scripts\\python.exe worker.py

任务：
- 知识库自动采集：每日 03:00
- TTS 缓存清理：每月 1 日 04:00
"""

from __future__ import annotations

import logging

from apscheduler.schedulers.blocking import BlockingScheduler

from app.config import settings
from app.services.crawler import run_crawl
from app.services.task_lock import run_with_lock
from app.services.tts_cache import cleanup_cache

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
)
logger = logging.getLogger("longmarch.worker")


def daily_crawl() -> None:
    run_with_lock("daily_crawl", run_crawl, ttl_seconds=3600)


def monthly_tts_cleanup() -> None:
    run_with_lock("tts_cleanup", cleanup_cache, ttl_seconds=1800)


def main() -> None:
    if settings.redis_url:
        logger.info("任务锁：Redis（%s）", settings.redis_url)
    else:
        logger.warning("未配置 REDIS_URL：任务锁降级为本地文件锁（仅适用于单机多进程）")

    scheduler = BlockingScheduler()
    scheduler.add_job(daily_crawl, "cron", hour=3, minute=0, id="daily_crawl", replace_existing=True)
    scheduler.add_job(
        monthly_tts_cleanup,
        "cron",
        day=1,
        hour=4,
        minute=0,
        id="monthly_tts_cleanup",
        replace_existing=True,
    )
    logger.info("worker 已启动：采集=每日 03:00；TTS 清理=每月 1 日 04:00（Ctrl+C 退出）")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("worker 已退出")


if __name__ == "__main__":
    main()
