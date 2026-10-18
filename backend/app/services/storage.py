"""素材存储抽象：本地静态目录 / OSS 对象存储（S3 兼容，SigV4 签名，无 SDK 依赖）。

当前实现：
- ``settings.storage_backend == "local"``（默认）：素材写入 ``backend/static/<subdir>/``，
  以 ``/static/<subdir>/<name>`` 对外访问；文件名 uuid4 重命名，只保留白名单扩展名，
  从根本上规避目录穿越与同名覆盖。
- ``settings.storage_backend == "oss"``：按 SigV4 签名 PUT 到对象存储，返回
  ``OSS_PUBLIC_BASE/<prefix>/<subdir>/<name>``。多实例部署时各实例共享同一份素材。

签名算法按 AWS 官方示例向量做单测（见 ``backend/tests/test_storage.py``）。

本模块同时被 battle.py 复用（把 ``/static/...`` 资源地址解析回本地文件路径）。
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

from app.config import settings

logger = logging.getLogger("longmarch.storage")

ALGORITHM = "AWS4-HMAC-SHA256"


class StorageError(RuntimeError):
    """存储层错误（配置缺失 / 远端返回非 2xx）。"""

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


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def signing_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    """SigV4 派生签名密钥。"""
    k_date = _hmac(f"AWS4{secret_key}".encode("utf-8"), date_stamp)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    return _hmac(k_service, "aws4_request")


def sign_v4(
    *,
    method: str,
    url: str,
    region: str,
    service: str,
    access_key: str,
    secret_key: str,
    payload: bytes = b"",
    extra_headers: dict[str, str] | None = None,
    amz_date: str | None = None,
) -> dict[str, str]:
    """生成 SigV4 请求头（host / x-amz-date / x-amz-content-sha256 / Authorization）。

    ``amz_date`` 可注入（形如 ``20130524T000000Z``），便于用 AWS 官方示例向量做单测。
    """
    parsed = urlparse(url)
    host = parsed.netloc
    path = parsed.path or "/"
    payload_hash = _sha256_hex(payload)
    if amz_date is None:
        amz_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    date_stamp = amz_date[:8]

    headers: dict[str, str] = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    for key, value in (extra_headers or {}).items():
        headers[key.lower()] = str(value).strip()

    signed_headers = ";".join(sorted(headers))
    canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted(headers))

    canonical_query = ""
    if parsed.query:
        pairs = []
        for part in parsed.query.split("&"):
            if not part:
                continue
            k, _, v = part.partition("=")
            pairs.append((quote(k, safe="-_.~"), quote(v, safe="-_.~")))
        canonical_query = "&".join(f"{k}={v}" for k, v in sorted(pairs))

    canonical_request = "\n".join(
        [method.upper(), quote(path, safe="/-_.~"), canonical_query, canonical_headers, signed_headers, payload_hash]
    )
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join([ALGORITHM, amz_date, scope, _sha256_hex(canonical_request.encode("utf-8"))])
    signature = hmac.new(
        signing_key(secret_key, date_stamp, region, service),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    out = dict(headers)
    out["Authorization"] = (
        f"{ALGORITHM} Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return out


def oss_object_url(key: str) -> tuple[str, str]:
    """返回 (对象访问 URL, 含前缀的对象键)。"""
    prefix = (settings.oss_path_prefix or "").strip("/")
    object_key = f"{prefix}/{key}" if prefix else key
    endpoint = settings.oss_endpoint.strip().rstrip("/")
    if not endpoint or not settings.oss_bucket:
        raise StorageError("OSS 未配置：请设置 OSS_ENDPOINT 与 OSS_BUCKET")
    parsed = urlparse(endpoint)
    if not parsed.netloc:
        raise StorageError(f"OSS_ENDPOINT 格式不正确：{endpoint}")
    scheme = parsed.scheme or "https"
    url = f"{scheme}://{settings.oss_bucket}.{parsed.netloc}/{quote(object_key, safe='/-_.~')}"
    return url, object_key


def _save_oss(safe_sub: str, name: str, data: bytes) -> dict:
    """SigV4 签名 PUT 到对象存储，返回公网访问地址。"""
    if not (settings.oss_access_key_id and settings.oss_access_key_secret):
        raise StorageError("OSS 未配置：请设置 OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET")
    key = f"{safe_sub}/{name}"
    url, object_key = oss_object_url(key)
    headers = sign_v4(
        method="PUT",
        url=url,
        region=settings.oss_region,
        service="s3",
        access_key=settings.oss_access_key_id,
        secret_key=settings.oss_access_key_secret,
        payload=data,
        extra_headers={"content-type": "application/octet-stream"},
    )
    try:
        response = httpx.put(url, content=data, headers=headers, timeout=30)
    except httpx.HTTPError as exc:
        raise StorageError(f"OSS 上传失败：{exc}") from exc
    if response.status_code >= 300:
        raise StorageError(f"OSS 上传失败：HTTP {response.status_code} {response.text[:200]}")
    base = (settings.oss_public_base or f"https://{settings.oss_bucket}.{urlparse(settings.oss_endpoint).netloc}").rstrip("/")
    return {"url": f"{base}/{object_key}", "path": None, "size": len(data)}


def storage_mode() -> str:
    return "oss" if settings.storage_backend == "oss" else "local"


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

    - ``local``：写入 ``backend/static/<subdir>/<uuid4><ext>``，URL 为 ``/static/...``；
    - ``oss``：SigV4 签名 PUT 到对象存储，URL 为 ``OSS_PUBLIC_BASE/<prefix>/<subdir>/<uuid4><ext>``，
      ``path`` 返回 None（多实例下素材不落本地盘）。

    参数：
        filename: 原始文件名，仅用于推断扩展名（会被清洗并校验白名单）。
        data: 文件二进制内容。
        subdir: 静态目录下的子目录名（会被清洗），默认 ``uploads``。
    """
    if not data:
        raise ValueError("上传内容为空")
    if len(data) > settings.upload_max_bytes:
        raise ValueError("文件超过大小限制")

    safe_sub = _safe_subdir(subdir)
    name = f"{uuid.uuid4().hex}{_safe_ext(filename)}"

    if settings.storage_backend == "oss":
        return _save_oss(safe_sub, name, data)
    if settings.storage_backend != "local":
        raise RuntimeError(f"未知存储后端：{settings.storage_backend}")

    target_dir = STATIC_ROOT / safe_sub
    target_dir.mkdir(parents=True, exist_ok=True)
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
