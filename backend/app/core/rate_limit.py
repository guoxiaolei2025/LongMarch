"""进程内接口限流（令牌桶，单实例生效）。

设计取舍：
- 本项目为单体部署，未引入 Redis / slowapi，避免额外依赖与运维；
- 多实例部署时应改由网关（Nginx / 云 WAF）限流，本模块可整体关闭（``rate_limit_enabled=false``）；
- 分桶：登录/注册（防爆破）、昂贵接口（TTS/LLM，防刷成本）、其余 API 兜底；

实现：每个 (客户端 IP, 桶名) 维护一个"剩余令牌 + 上次补充时间"，按分钟速率线性补充。
超过上限返回 429 并带 ``Retry-After``。
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("longmarch.ratelimit")

# 桶名 → 每分钟限额（由 settings 在启动时注入）
BUCKET_LOGIN = "login"
BUCKET_EXPENSIVE = "expensive"
BUCKET_API = "api"


@dataclass
class _Bucket:
    tokens: float
    last: float = field(default_factory=time.monotonic)


class TokenBucketLimiter:
    """按 (key, bucket) 计数的令牌桶；线程安全。"""

    def __init__(self, limits: dict[str, int]) -> None:
        self._limits = {k: max(1, int(v)) for k, v in limits.items()}
        self._buckets: dict[tuple[str, str], _Bucket] = {}
        self._lock = threading.Lock()
        self._last_gc = time.monotonic()

    def allow(self, key: str, bucket: str) -> tuple[bool, float]:
        """返回 (是否放行, 建议重试秒数)。"""
        limit = self._limits.get(bucket)
        if not limit:
            return True, 0.0
        now = time.monotonic()
        with self._lock:
            self._gc(now)
            b = self._buckets.get((key, bucket))
            if b is None:
                b = self._buckets[(key, bucket)] = _Bucket(tokens=float(limit))
            # 线性补充：limit 个/60 秒
            elapsed = now - b.last
            if elapsed > 0:
                b.tokens = min(float(limit), b.tokens + elapsed * (limit / 60.0))
                b.last = now
            if b.tokens >= 1.0:
                b.tokens -= 1.0
                return True, 0.0
            return False, round((1.0 - b.tokens) * (60.0 / limit), 1)

    def _gc(self, now: float) -> None:
        """每 5 分钟清理一次空闲桶，避免内存无界增长。"""
        if now - self._last_gc < 300:
            return
        self._last_gc = now
        stale = [k for k, b in self._buckets.items() if now - b.last > 600]
        for k in stale:
            self._buckets.pop(k, None)


def _client_ip(request: Request) -> str:
    """优先取反向代理头，其次取连接对端。"""
    fwd = request.headers.get("x-forwarded-for") or ""
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _bucket_for(path: str) -> str | None:
    """按路径归类到限流桶；静态资源与健康检查不限流。"""
    if path.startswith("/static/") or path in ("/health", "/docs", "/openapi.json", "/"):
        return None
    if path.startswith("/api/auth/login") or path.startswith("/api/auth/register"):
        return BUCKET_LOGIN
    if path.startswith("/api/tts/") or path.startswith("/api/knowledge/query") or path.startswith("/api/knowledge/ingest"):
        return BUCKET_EXPENSIVE
    if path.startswith("/api/"):
        return BUCKET_API
    return None


class RedisWindowLimiter:
    """固定窗口计数限流（Redis INCR + EXPIRE），跨实例共享。

    窗口取 60 秒；key 形如 ``lm:rl:login:1.2.3.4:<分钟序号>``。
    Redis 不可用时自动回退到进程内令牌桶（保证单实例仍可限流）。
    """

    def __init__(self, limits: dict[str, int], redis) -> None:  # noqa: ANN001
        self._limits = {k: max(1, int(v)) for k, v in limits.items()}
        self._redis = redis
        self._fallback = TokenBucketLimiter(limits)

    def allow(self, key: str, bucket: str) -> tuple[bool, float]:
        limit = self._limits.get(bucket)
        if not limit:
            return True, 0.0
        window = 60
        slot = int(time.time() // window)
        redis_key = f"lm:rl:{bucket}:{key}:{slot}"
        try:
            count = self._redis.incr_with_ttl(redis_key, window + 5)
        except Exception:  # noqa: BLE001 - Redis 故障回退进程内
            return self._fallback.allow(key, bucket)
        if count <= limit:
            return True, 0.0
        return False, float(window)


def build_limiter(limits: dict[str, int]):  # noqa: ANN201
    """有 REDIS_URL 且连通 → 分布式限流；否则进程内令牌桶。"""
    from app.config import settings
    from app.core.redis_client import get_redis

    client = get_redis() if settings.redis_url else None
    if client is not None and client.ping():
        logger.info("限流：使用 Redis 分布式固定窗口（%s）", settings.redis_url)
        return RedisWindowLimiter(limits, client)
    if settings.redis_url:
        logger.warning("限流：Redis 不可用，回退进程内令牌桶")
    return TokenBucketLimiter(limits)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """限流中间件：超限返回 429（JSON，与项目 ``ok()`` 响应风格不同，仅错误态使用）。"""

    def __init__(self, app, *, limits: dict[str, int]) -> None:  # noqa: ANN001
        super().__init__(app)
        self.limiter = build_limiter(limits)

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        bucket = _bucket_for(request.url.path)
        if bucket:
            ok, retry_after = self.limiter.allow(_client_ip(request), bucket)
            if not ok:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "请求过于频繁，请稍后再试",
                        "bucket": bucket,
                        "retry_after_seconds": retry_after,
                    },
                    headers={"Retry-After": str(int(retry_after) + 1)},
                )
        return await call_next(request)
