"""认证与密码安全工具（纯标准库实现，无第三方依赖）。

环境无外网 pip 源，故不使用 passlib / python-jose：
- 密码哈希：PBKDF2-HMAC-SHA256 + 随机盐，存储格式 ``pbkdf2_sha256$rounds$salt$hash``
- 访问令牌：JWT（HS256），签名密钥来自 ``settings.secret_key``
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import SysUser

PBKDF2_ROUNDS = 120_000
PBKDF2_PREFIX = "pbkdf2_sha256"

# 用户角色（对应 PRD 三类角色）
ROLE_ADMIN = 1
ROLE_LECTURER = 2
ROLE_LEARNER = 3
ROLE_NAMES = {ROLE_ADMIN: "管理员", ROLE_LECTURER: "讲师", ROLE_LEARNER: "研学学习者"}


# ------------------------------------------------------------
# 密码
# ------------------------------------------------------------
def hash_password(password: str) -> str:
    """生成密码哈希。"""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS
    )
    return f"{PBKDF2_PREFIX}${PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    """校验密码哈希（恒定时间比较）。"""
    if not stored:
        return False
    try:
        prefix, rounds, salt, digest = stored.split("$")
        if prefix != PBKDF2_PREFIX:
            return False
        calc = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(rounds)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc.hex(), digest)


# ------------------------------------------------------------
# JWT (HS256)
# ------------------------------------------------------------
def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def _sign(msg: bytes) -> bytes:
    return hmac.new(settings.secret_key.encode("utf-8"), msg, hashlib.sha256).digest()


def create_access_token(
    subject: str, role: int, extra: dict | None = None
) -> tuple[str, int]:
    """签发访问令牌，返回 ``(token, 有效期秒数)``。"""
    expires_in = settings.access_token_expire_minutes * 60
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict = {"sub": str(subject), "role": role, "iat": now, "exp": now + expires_in}
    if extra:
        payload.update(extra)
    segments = ".".join(
        [
            _b64e(json.dumps(header, separators=(",", ":")).encode("utf-8")),
            _b64e(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")),
        ]
    )
    return f"{segments}.{_b64e(_sign(segments.encode('ascii')))}", expires_in


def decode_access_token(token: str) -> dict:
    """校验并解析令牌，失败抛 401。"""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态无效，请重新登录"
    )
    try:
        header_b64, payload_b64, signature = token.split(".")
    except ValueError:
        raise unauthorized
    expected = _b64e(_sign(f"{header_b64}.{payload_b64}".encode("ascii")))
    if not hmac.compare_digest(expected, signature):
        raise unauthorized
    try:
        payload = json.loads(_b64d(payload_b64).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise unauthorized
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌已过期，请重新登录")
    return payload


def _extract_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return authorization.strip() or None


def _load_user(db: Session, payload: dict) -> SysUser | None:
    try:
        uid = int(payload.get("sub", 0))
    except (TypeError, ValueError):
        return None
    return db.execute(
        select(SysUser).where(SysUser.id == uid, SysUser.is_deleted == 0)
    ).scalar_one_or_none()


# ------------------------------------------------------------
# FastAPI 依赖
# ------------------------------------------------------------
def current_user_optional(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> SysUser | None:
    """解析可选登录态：无令牌返回 None，令牌无效抛 401。"""
    token = _extract_token(authorization)
    if not token:
        return None
    user = _load_user(db, decode_access_token(token))
    if user is None or user.enable != 1:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号不存在或已停用")
    return user


def require_user(user: SysUser | None = Depends(current_user_optional)) -> SysUser:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
    return user


def require_admin(user: SysUser = Depends(require_user)) -> SysUser:
    if user.role != ROLE_ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return user


def require_staff(user: SysUser = Depends(require_user)) -> SysUser:
    """管理员或讲师（统计类查看权限）。"""
    if user.role not in (ROLE_ADMIN, ROLE_LECTURER):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员或讲师权限")
    return user


def resolve_user_key(user: SysUser | None, fallback: str | None = None) -> str:
    """答题/进度场景的用户标识：登录用户 ``u{id}``，否则用前端传入的游客标识。

    PRD 要求答题模块具备基础防刷新作弊能力，因此匿名校验使用客户端持久化标识，
    登录后统一收敛到账号维度。
    """
    if user is not None:
        return f"u{user.id}"
    key = (fallback or "").strip()
    return key[:128] if key else "guest-anonymous"
