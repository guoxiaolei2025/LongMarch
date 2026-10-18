"""单元测试：进程内限流器。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.rate_limit import BUCKET_API, BUCKET_LOGIN, TokenBucketLimiter  # noqa: E402


class LimiterTest(unittest.TestCase):
    def make(self):
        return TokenBucketLimiter({BUCKET_LOGIN: 3, BUCKET_API: 5})

    def test_allows_within_limit(self):
        lim = self.make()
        for i in range(3):
            ok, _ = lim.allow("1.2.3.4", BUCKET_LOGIN)
            self.assertTrue(ok, f"第 {i + 1} 次应放行")

    def test_blocks_over_limit(self):
        lim = self.make()
        for _ in range(3):
            lim.allow("1.2.3.4", BUCKET_LOGIN)
        ok, retry = lim.allow("1.2.3.4", BUCKET_LOGIN)
        self.assertFalse(ok)
        self.assertGreater(retry, 0)

    def test_isolated_by_ip(self):
        lim = self.make()
        for _ in range(3):
            lim.allow("1.1.1.1", BUCKET_LOGIN)
        ok, _ = lim.allow("2.2.2.2", BUCKET_LOGIN)
        self.assertTrue(ok)

    def test_isolated_by_bucket(self):
        lim = self.make()
        for _ in range(5):
            lim.allow("1.1.1.1", BUCKET_API)
        ok, _ = lim.allow("1.1.1.1", BUCKET_LOGIN)
        self.assertTrue(ok, "API 桶耗尽不应影响登录桶")

    def test_unknown_bucket_always_allowed(self):
        lim = self.make()
        for _ in range(50):
            ok, _ = lim.allow("1.1.1.1", "nonexistent")
            self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
