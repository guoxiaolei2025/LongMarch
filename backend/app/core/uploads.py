"""上传文件校验：文件头（魔数）+ 图片尺寸上限，纯标准库实现（不引入 Pillow）。

为什么不用 Pillow：后端 venv 未安装 Pillow（图片批处理走独立的捆绑运行时），
这里只需读取文件头判断真实类型与宽高，几十行即可，避免为一次校验增加依赖。
"""

from __future__ import annotations

import struct

# 允许的扩展名（与 admin.EXT_ASSET_TYPE 对齐）
ALLOWED_EXTS = {
    "jpg", "jpeg", "png", "gif", "webp", "bmp",     # 图片
    "mp3", "wav", "m4a", "ogg",                      # 音频
    "mp4", "webm",                                   # 视频
    "vtt", "srt",                                    # 字幕
}

# 图片尺寸上限
MAX_IMAGE_SIDE = 8000
MAX_IMAGE_PIXELS = 40_000_000


def verify_magic(ext: str, data: bytes) -> bool:
    """按文件头判断内容是否与扩展名相符。未知扩展名一律拒绝。"""
    if ext in ("jpg", "jpeg"):
        return data[:3] == b"\xff\xd8\xff"
    if ext == "png":
        return data[:8] == b"\x89PNG\r\n\x1a\n"
    if ext == "gif":
        return data[:6] in (b"GIF87a", b"GIF89a")
    if ext == "webp":
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if ext == "bmp":
        return data[:2] == b"BM"
    if ext == "wav":
        return data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if ext == "mp4":
        return data[4:8] == b"ftyp"
    if ext == "m4a":
        return data[4:8] == b"ftyp" or data[:4] == b"RIFF"
    if ext == "mp3":
        return data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)
    if ext == "ogg":
        return data[:4] == b"OggS"
    if ext == "webm":
        return data[:4] == b"\x1a\x45\xdf\xa3"
    if ext in ("vtt", "srt"):
        head = data[:64].lstrip(b"\xef\xbb\xbf").lstrip()
        return head[:6] == b"WEBVTT" or head[:1].isdigit() or head[:3] == b"1\r\n"
    return False


def image_size(data: bytes, ext: str) -> tuple[int, int] | None:
    """读取图片宽高（失败返回 None）。支持 jpg/png/gif/webp/bmp。"""
    try:
        if ext == "png" and data[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", data[16:24])
        if ext in ("jpg", "jpeg") and data[:2] == b"\xff\xd8":
            i = 2
            n = len(data)
            while i < n - 9:
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7 or marker == 0x01:
                    i += 2
                    continue
                seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
                # SOF0..SOF15（排除 C4/C8/CC）
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                    return w, h
                i += 2 + seg_len
            return None
        if ext == "gif" and data[:6] in (b"GIF87a", b"GIF89a"):
            w, h = struct.unpack("<HH", data[6:10])
            return w, h
        if ext == "bmp" and data[:2] == b"BM":
            w, h = struct.unpack("<ii", data[18:26])
            return abs(w), abs(h)
        if ext == "webp" and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            chunk = data[12:16]
            if chunk == b"VP8X":
                w = 1 + int.from_bytes(data[24:27], "little")
                h = 1 + int.from_bytes(data[27:30], "little")
                return w, h
            if chunk == b"VP8 ":
                w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
                h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
                return w, h
            if chunk == b"VP8L":
                bits = int.from_bytes(data[21:25], "little")
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        return None
    except (struct.error, IndexError):
        return None


def validate_upload(ext: str, data: bytes) -> str | None:
    """校验上传内容。返回错误信息（中文），通过则返回 None。"""
    if ext not in ALLOWED_EXTS:
        allowed = "、".join(sorted(ALLOWED_EXTS))
        return f"不支持的文件类型 .{ext}（允许：{allowed}）"
    if not verify_magic(ext, data):
        return f"文件内容与扩展名 .{ext} 不符（已按文件头校验）"
    if ext in ("jpg", "jpeg", "png", "gif", "webp", "bmp"):
        size = image_size(data, ext)
        if size is None:
            return "图片已损坏或格式不受支持（无法读取宽高）"
        w, h = size
        if w <= 0 or h <= 0:
            return "图片尺寸非法"
        if max(w, h) > MAX_IMAGE_SIDE or w * h > MAX_IMAGE_PIXELS:
            return f"图片尺寸过大（{w}×{h}，上限 {MAX_IMAGE_SIDE}px / {MAX_IMAGE_PIXELS // 1_000_000} 百万像素）"
    return None
