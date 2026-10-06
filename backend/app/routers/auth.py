"""认证路由：注册 / 登录 / 当前用户 / 修改密码。

密码使用 PBKDF2-SHA256，令牌为 HS256 JWT（见 app.core.security）。
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    ROLE_LEARNER,
    ROLE_NAMES,
    create_access_token,
    hash_password,
    require_user,
    verify_password,
)
from app.database import get_db
from app.models.user import SysUser
from app.schemas.common import ok

router = APIRouter()

USERNAME_MIN = 3


class RegisterIn(BaseModel):
    username: str = Field(min_length=USERNAME_MIN, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    nickname: str | None = Field(default=None, max_length=64)


class LoginIn(BaseModel):
    username: str
    password: str


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=128)


def user_out(user: SysUser) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "nickname": user.nickname,
        "role": user.role,
        "role_name": ROLE_NAMES.get(user.role, "未知"),
        "enable": user.enable,
        "last_login_at": user.last_login_at,
    }


def _issue(user: SysUser) -> dict:
    token, expires_in = create_access_token(
        str(user.id), user.role, {"username": user.username}
    )
    return {"token": token, "token_type": "Bearer", "expires_in": expires_in, "user": user_out(user)}


@router.post("/register")
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    """注册研学学习者账号（不允许自助注册管理员/讲师）。"""
    exists = db.execute(
        select(SysUser).where(
            SysUser.username == payload.username, SysUser.is_deleted == 0
        )
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该账号已存在")
    user = SysUser(
        username=payload.username.strip(),
        password_hash=hash_password(payload.password),
        nickname=(payload.nickname or payload.username).strip(),
        role=ROLE_LEARNER,
        enable=1,
        last_login_at=datetime.now(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return ok(_issue(user), message="注册成功")


@router.post("/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    """账号密码登录，返回 JWT。"""
    user = db.execute(
        select(SysUser).where(
            SysUser.username == payload.username.strip(), SysUser.is_deleted == 0
        )
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号或密码错误")
    if user.enable != 1:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已停用，请联系管理员")
    user.last_login_at = datetime.now()
    db.commit()
    db.refresh(user)
    return ok(_issue(user), message="登录成功")


@router.get("/me")
def me(user: SysUser = Depends(require_user)):
    """当前登录用户信息（前端刷新后恢复登录态）。"""
    return ok(user_out(user))


@router.post("/change-password")
def change_password(
    payload: ChangePasswordIn,
    user: SysUser = Depends(require_user),
    db: Session = Depends(get_db),
):
    """修改自己的密码。"""
    if not verify_password(payload.old_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="原密码不正确")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return ok({"changed": True}, message="密码已更新")


@router.post("/logout")
def logout(user: SysUser = Depends(require_user)):
    """登出（JWT 无状态，前端清除本地令牌即可；此处提供统一出口）。"""
    return ok({"logged_out": True})


# 角色字典（前端注册/后台用户管理下拉使用）
@router.get("/roles")
def roles():
    return ok([{"value": r, "label": n} for r, n in ROLE_NAMES.items()])


__all__ = ["router", "user_out"]
