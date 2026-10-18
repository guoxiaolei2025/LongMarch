"""单元测试：上传校验（魔数 / 尺寸 / 扩展名白名单）。"""
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.uploads import ALLOWED_EXTS, image_size, validate_upload  # noqa: E402


def tiny_png(w: int, h: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


def tiny_gif(w: int, h: int) -> bytes:
    return b"GIF89a" + struct.pack("<HH", w, h) + b"\x00" * 8


class UploadValidationTest(unittest.TestCase):
    def test_valid_png_passes(self):
        self.assertIsNone(validate_upload("png", tiny_png(800, 600)))

    def test_png_dimensions(self):
        self.assertEqual(image_size(tiny_png(1024, 768), "png"), (1024, 768))

    def test_gif_dimensions(self):
        self.assertEqual(image_size(tiny_gif(320, 200), "gif"), (320, 200))

    def test_fake_jpg_rejected(self):
        self.assertIsNotNone(validate_upload("jpg", b"this is not an image"))

    def test_mp4_disguised_as_jpg_rejected(self):
        self.assertIsNotNone(validate_upload("jpg", b"\x00\x00\x00\x18ftypmp42"))

    def test_unknown_extra_rejected(self):
        self.assertIsNotNone(validate_upload("exe", b"MZ\x90\x00"))

    def test_oversize_image_rejected(self):
        self.assertIsNotNone(validate_upload("png", tiny_png(9000, 100)))

    def test_zero_size_image_rejected(self):
        self.assertIsNotNone(validate_upload("png", tiny_png(0, 0)))

    def test_allowed_exts_cover_images(self):
        for ext in ("jpg", "jpeg", "png", "gif", "webp", "bmp", "mp4", "mp3", "vtt"):
            self.assertIn(ext, ALLOWED_EXTS)

    def test_mp4_ftyp_accepted(self):
        data = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 32
        self.assertIsNone(validate_upload("mp4", data))


if __name__ == "__main__":
    unittest.main()
