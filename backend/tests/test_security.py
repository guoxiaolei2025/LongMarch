"""单元测试：密码哈希与 JWT（标准库实现，不依赖第三方）。"""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.core import security as sec  # noqa: E402


class PasswordHashTest(unittest.TestCase):
    def test_hash_format(self):
        h = sec.hash_password("S3cret!")
        self.assertTrue(h.startswith(sec.PBKDF2_PREFIX + "$"))
        self.assertEqual(len(h.split("$")), 4)

    def test_verify_ok_and_fail(self):
        h = sec.hash_password("S3cret!")
        self.assertTrue(sec.verify_password("S3cret!", h))
        self.assertFalse(sec.verify_password("s3cret!", h))
        self.assertFalse(sec.verify_password("", h))

    def test_verify_tolerates_bad_stored(self):
        self.assertFalse(sec.verify_password("x", None))
        self.assertFalse(sec.verify_password("x", "garbage"))
        self.assertFalse(sec.verify_password("x", "pbkdf2_sha256$abc$def$ghi"))

    def test_salt_is_random(self):
        self.assertNotEqual(sec.hash_password("same"), sec.hash_password("same"))


class JwtTest(unittest.TestCase):
    def assert_rejected(self, token: str) -> None:
        """解码失败时 security 模块抛 401（不是返回 None）。"""
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as ctx:
            sec.decode_access_token(token)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_roundtrip(self):
        token, expires_in = sec.create_access_token("u1", 1)
        self.assertGreater(expires_in, 0)
        payload = sec.decode_access_token(token)
        self.assertEqual(payload["sub"], "u1")
        self.assertEqual(payload["role"], 1)

    def test_extra_claims(self):
        token, _ = sec.create_access_token("u1", 2, extra={"username": "teacher"})
        payload = sec.decode_access_token(token)
        self.assertEqual(payload["username"], "teacher")

    def test_default_expiry_is_12h(self):
        self.assertEqual(settings.access_token_expire_minutes, 720)

    def test_tampered_token_rejected(self):
        token, _ = sec.create_access_token("u1", 1)
        bad = token[:-2] + ("aa" if token[-2:] != "aa" else "bb")
        self.assert_rejected(bad)

    def test_malformed_token_rejected(self):
        self.assert_rejected("not-a-jwt")

    def test_expired_token_rejected(self):
        original = settings.access_token_expire_minutes
        try:
            settings.access_token_expire_minutes = -1  # exp = 签发时刻 − 60s
            token, _ = sec.create_access_token("u1", 1)
        finally:
            settings.access_token_expire_minutes = original
        self.assert_rejected(token)


if __name__ == "__main__":
    unittest.main()
