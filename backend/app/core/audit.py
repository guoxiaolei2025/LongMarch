"""后台写操作审计（P1 项）：记录 admin 侧 POST/PUT/DELETE 的调用轨迹。

实现方式：一个轻量中间件，从 ``Authorization`` 头解出用户（JWT 已验签口径一致），
把「谁 / 何时 / 方法 / 路径 / 状态码 / IP」写入 ``sys_audit_log``。
不侵入各个后台路由，新增后台接口自动被覆盖。

表结构见 ``sql/migration_v3.sql``。
"""

from __future__ import annotations

import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.database import SessionLocal

logger = logging.getLogger("longmarch.audit")

# 只审计后台的写操作与知识库审核动作
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _admin_user_from_auth(authorization: str | None) -> tuple[str, int | None] | None:
    """从 Authorization 解出 (subject, role)。无效令牌返回 None（匿名请求不记审计）。"""
    if not authorization:
        return None
    from app.core.security import _extract_token, decode_access_token  # 内部工具，保持单一实现

    token = _extract_token(authorization)
    if not token:
        return None
    try:
        payload = decode_access_token(token)
    except Exception:  # noqa: BLE001 - 令牌无效时按匿名处理
        return None
    sub = payload.get("sub")
    role = payload.get("role")
    if sub is None:
        return None
    return str(sub), int(role) if isinstance(role, int) else None


def _write_audit(subject: str, role: int | None, method: str, path: str, status: int, ip: str) -> None:
    from sqlalchemy import text

    db = SessionLocal()
    try:
        db.execute(
            text(
                "insert into sys_audit_log (user_sub, user_role, method, path, status_code, client_ip, created_at) "
                "values (:s, :r, :m, :p, :st, :ip, now())"
            ),
            {"s": subject, "r": role, "m": method, "p": path, "st": status, "ip": ip},
        )
        db.commit()
    except Exception:  # noqa: BLE001 - 审计失败不能影响业务
        db.rollback()
        logger.warning("审计日志写入失败：%s %s", method, path, exc_info=True)
    finally:
        db.close()


class AuditLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        path = request.url.path
        is_admin_write = path.startswith("/api/admin") and request.method in _WRITE_METHODS
        if not is_admin_write:
            return await call_next(request)

        who = _admin_user_from_auth(request.headers.get("authorization"))
        response = await call_next(request)
        if who is not None:
            forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
            ip = forwarded or (request.client.host if request.client else "unknown")
            _write_audit(who[0], who[1], request.method, path, response.status_code, ip)
        return response
