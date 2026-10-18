"""安全响应头 + 请求 ID + 访问日志中间件。

说明：
- CSP 按本项目实际资源需求收敛（同源脚本、内联样式、data:/blob: 图片与音频）；
- ``/docs``、``/openapi.json`` 不套 CSP（Swagger UI 依赖 CDN 脚本）；
- 访问日志带 ``rid``（请求 ID），便于与前端报错、Nginx 日志对齐排查；
- 静态资源不记访问日志（TTS 音频、人物肖像请求量大，避免刷屏）。
"""

from __future__ import annotations

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger("longmarch.access")

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "media-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}

_CSP_EXEMPT_PREFIXES = ("/docs", "/redoc", "/openapi.json")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """统一注入安全响应头。"""

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        if not request.url.path.startswith(_CSP_EXEMPT_PREFIXES):
            response.headers.setdefault("Content-Security-Policy", CSP)
        return response


class RequestContextMiddleware(BaseHTTPMiddleware):
    """生成请求 ID（响应头 ``X-Request-ID``）并记录访问日志。"""

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001 - 记录后继续抛出，交给上层/框架处理
            logger.exception("rid=%s %s %s 未捕获异常", rid, request.method, request.url.path)
            raise
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = rid
        if not request.url.path.startswith("/static/"):
            logger.info(
                'rid=%s %s %s -> %s %.0fms ua="%s"',
                rid,
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
                (request.headers.get("user-agent") or "")[:60],
            )
        return response
