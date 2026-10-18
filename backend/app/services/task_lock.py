"""定时任务单跑锁（多实例化）：同一任务在集群中只允许一个实例执行。

优先级：
1. 配置了 ``REDIS_URL`` 且连通 → Redis ``SET NX PX`` 分布式锁；
2. 否则 → 本地「原子创建文件」锁（单机多进程也安全；崩溃残留按 TTL 视为过期）。

用发：
    run_with_lock("daily_crawl", run_crawl)
返回 True 表示本次执行了任务；False 表示其它实例正在跑（跳过）。
"""

from __future__ import annotations

import logging
import os
import tempfile
import time
import uuid
from pathlib import Path

logger = logging.getLogger("longmarch.tasklock")


def _lock_dir() -> Path:
    path = Path(tempfile.gettempdir()) / "longmarch-locks"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _acquire_file_lock(name: str, ttl_seconds: int) -> Path | None:
    """原子创建锁文件；已存在且未过期返回 None。"""
    path = _lock_dir() / f"{name}.lock"
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        path.write_text(f"{os.getpid()} {time.time():.0f} {uuid.uuid4().hex}", encoding="utf-8")
        return path
    except FileExistsError:
        try:
            age = time.time() - path.stat().st_mtime
        except OSError:
            return None
        if age > ttl_seconds:
            logger.warning("发现过期任务锁 %s（%.0fs），接管执行", name, age)
            try:
                path.unlink()
            except OSError:
                return None
            return _acquire_file_lock(name, ttl_seconds)
        return None


def run_with_lock(name: str, fn, ttl_seconds: int = 3600) -> bool:  # noqa: ANN001
    """带单跑锁执行任务；抢不到锁则跳过。"""
    from app.core.redis_client import RedisUnavailable, get_redis

    client = get_redis()
    if client is not None:
        key = f"lm:job:{name}"
        try:
            if not client.set_nx_px(key, f"{os.getpid()}", ttl_seconds * 1000):
                logger.info("任务 %s 已由其它实例执行，本实例跳过", name)
                return False
            try:
                fn()
            finally:
                client.delete(key)
            return True
        except RedisUnavailable:
            logger.warning("Redis 任务锁不可用，回退本地文件锁：%s", name)

    lock = _acquire_file_lock(name, ttl_seconds)
    if lock is None:
        logger.info("任务 %s 已由其它进程执行，本实例跳过", name)
        return False
    try:
        fn()
        return True
    finally:
        lock.unlink(missing_ok=True)
