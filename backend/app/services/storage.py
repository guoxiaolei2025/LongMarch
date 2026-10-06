"""素材存储抽象：本地静态目录 / OSS 扩展点。

当前实现（``settings.storage_backend == "local"``）把素材写入 ``backend/static/<subdir>/``，
并以 ``/static/<subdir>/<name>`` 形式对外提供访问地址；文件名使用 uuid4 重命名，
仅保留白名单内的扩展名，从根本上规避目录穿越与同名覆盖。

``settings.storage_backend == "oss"`` 时直接抛错，保留 PRD「公网部署接入 OSS」的扩展点：
将来实现时只需在本模块补齐上传/删除分支，调用方（admin 上传接口）无需改动。

本模块同时被 battle.py 复用（把 ``/static/...`` 资源地址解析回本地文件路径）。
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from app.config import settings

# 静态资源根目录：backend/static
STATIC_ROOT = Path(__file__).resolve().parent.parent.parent / "static"

# 允许落盘的扩展名白名单（小写，含点）
EXT_WHITELIST: set[str] = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg",
    ".mp3", ".wav", ".m4a", ".aac", ".ogg",
    ".mp4", ".webm", ".mov",
    ".vtt", ".srt",
    ".pdf", ".txt", ".md", ".json", ".csv",
    ".docx", ".xlsx", ".pptx",
}

# 未在白名单中的类型统一落为 .bin（不阻断上传，但不允许执行/伪装类型）
FALLBACK_EXT = ".bin"


def _safe_subdir(subdir: str) -> str:
    """清洗子目录名：只保留字母数字下划线连字符，防止目录穿越。"""
    cleaned = re.sub(r"[^A-Za-z0-9_\-]", "", (subdir or "").strip())
    return cleaned or "uploads"


def _safe_ext(filename: str) -> str:
    """从原始文件名提取白名单扩展名。"""
    ext = Path(filename or "").suffix.lower()
    ext = re.sub(r"[^a-z0-9.]", "", ext)
    return ext if ext in EXT_WHITELIST else FALLBACK_EXT


def local_path(url: str) -> Path | None:
    """把 ``/static/...`` 资源地址解析为本地绝对路径。

    非 ``/static/`` 前缀（如未来 OSS 公网地址）或越界路径返回 ``None``。
    """
    if not url:
        return None
    rel = url.strip()
    if rel.startswith("/static/"):
        rel = rel[len("/static/"):]
    elif rel.startswith("static/"):
        rel = rel[len("static/"):]
    else:
        return None
    rel = rel.split("?", 1)[0]
    try:
        candidate = (STATIC_ROOT / rel).resolve()
        root = STATIC_ROOT.resolve()
    except OSError:
        return None
    if candidate != root and not candidate.is_relative_to(root):
        return None  # 目录穿越，拒绝
    return candidate


def save_bytes(filename: str, data: bytes, *, subdir: str = "uploads") -> dict:
    """保存二进制素材，返回 ``{"url", "path", "size"}``。

    - ``local``：写入 ``backend/static/<subdir>/<uuid4><ext>``；
    - ``oss``：抛 ``RuntimeError``（扩展点，尚未接入凭证与 bucket）。

    参数：
        filename: 原始文件名，仅用于推断扩展名（会被清洗并校验白名单）。
        data: 文件二进制内容。
        subdir: 静态目录下的子目录名（会被清洗），默认 ``uploads``。
    """
    if not data:
        raise ValueError("上传内容为空")
    if len(data) > settings.upload_max_bytes:
        raise ValueError("文件超过大小限制")

    if settings.storage_backend == "oss":
        raise RuntimeError("OSS 对象存储未接入：请配置 OSS 凭证与 bucket 后启用")
    if settings.storage_backend != "local":
        raise RuntimeError(f"未知存储后端：{settings.storage_backend}")

    safe_sub = _safe_subdir(subdir)
    target_dir = STATIC_ROOT / safe_sub
    target_dir.mkdir(parents=True, exist_ok=True)

    name = f"{uuid.uuid4().hex}{_safe_ext(filename)}"
    path = target_dir / name
    path.write_bytes(data)
    return {"url": f"/static/{safe_sub}/{name}", "path": str(path), "size": len(data)}


def delete_bytes(rel_path: str) -> bool:
    """删除本地静态素材；成功返回 True，文件不存在或路径越界返回 False。

    ``rel_path`` 支持 ``/static/uploads/x.png`` 形式的访问地址，
    也支持 ``uploads/x.png`` 形式的静态目录相对路径。
    """
    if not rel_path:
        return False
    if rel_path.startswith("/static/") or rel_path.startswith("static/"):
        path = local_path(rel_path)
    else:
        root = STATIC_ROOT.resolve()
        try:
            candidate = (STATIC_ROOT / rel_path).resolve()
        except OSError:
            return False
        path = candidate if candidate.is_relative_to(root) else None
    if path is None or not path.is_file():
        return False
    try:
        path.unlink()
    except OSError:
        return False
    return True
