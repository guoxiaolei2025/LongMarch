"""集成测试：Redis 客户端 / 分布式限流 / 任务单跑锁（本机无 Redis 时自动跳过）。

隔离性：使用 9 号库（``redis://127.0.0.1:6379/9``），用例键带随机后缀并即时清理。
"""

import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.core.rate_limit import RedisWindowLimiter, TokenBucketLimiter  # noqa: E402
from app.core.redis_client import RedisClient  # noqa: E402
from app.services.task_lock import run_with_lock  # noqa: E402

TEST_REDIS_URL = "redis://127.0.0.1:6379/9"


def redis_or_skip() -> RedisClient:
    client = RedisClient(TEST_REDIS_URL)
    if not client.ping():
        client.close()
        raise unittest.SkipTest("本机未运行 Redis，跳过分布式用例")
    return client


class RedisClientTest(unittest.TestCase):
    def setUp(self):
        self.client = redis_or_skip()
        self.key = f"lm:test:{time.time_ns()}"

    def tearDown(self):
        self.client.delete(self.key)
        self.client.close()

    def test_ping(self):
        self.assertTrue(self.client.ping())

    def test_set_get_delete(self):
        self.assertTrue(self.client.set_nx_px(self.key, "v1", 5000))
        self.assertEqual(self.client.get(self.key), "v1")
        self.assertFalse(self.client.set_nx_px(self.key, "v2", 5000))  # NX：已存在则失败
        self.assertEqual(self.client.get(self.key), "v1")
        self.assertEqual(self.client.delete(self.key), 1)
        self.assertIsNone(self.client.get(self.key))

    def test_incr_with_ttl(self):
        self.assertEqual(self.client.incr_with_ttl(self.key, 60), 1)
        self.assertEqual(self.client.incr_with_ttl(self.key, 60), 2)
        ttl = self.client.ttl(self.key)
        self.assertTrue(0 < ttl <= 60, ttl)


class DistributedLimiterTest(unittest.TestCase):
    def setUp(self):
        self.client = redis_or_skip()

    def tearDown(self):
        self.client.close()

    def test_blocks_over_limit(self):
        limiter = RedisWindowLimiter({"login": 2}, self.client)
        key = f"t{time.time_ns()}"
        self.assertTrue(limiter.allow(key, "login")[0])
        self.assertTrue(limiter.allow(key, "login")[0])
        allowed, retry = limiter.allow(key, "login")
        self.assertFalse(allowed)
        self.assertGreater(retry, 0)

    def test_shared_between_two_clients(self):
        """两个客户端（模拟两个实例）共享同一计数。"""
        other = RedisClient(TEST_REDIS_URL)
        try:
            limiter_a = RedisWindowLimiter({"api": 2}, self.client)
            limiter_b = RedisWindowLimiter({"api": 2}, other)
            key = f"shared{time.time_ns()}"
            self.assertTrue(limiter_a.allow(key, "api")[0])
            self.assertTrue(limiter_b.allow(key, "api")[0])
            self.assertFalse(limiter_a.allow(key, "api")[0])
            self.assertFalse(limiter_b.allow(key, "api")[0])
        finally:
            other.close()

    def test_fallback_when_redis_broken(self):
        class Broken:
            def incr_with_ttl(self, key, ttl):  # noqa: ANN001
                raise RuntimeError("boom")

        limiter = RedisWindowLimiter({"login": 1}, Broken())
        key = f"fallback{time.time_ns()}"
        self.assertTrue(limiter.allow(key, "login")[0])
        self.assertFalse(limiter.allow(key, "login")[0])  # 回退令牌桶仍生效


class TaskLockTest(unittest.TestCase):
    def test_redis_lock_skip_concurrent(self):
        client = redis_or_skip()
        client.close()
        original = settings.redis_url
        settings.redis_url = TEST_REDIS_URL
        try:
            runs, started, release = [], threading.Event(), threading.Event()

            def job():
                runs.append(1)
                started.set()
                release.wait(3)

            name = f"t_job_{time.time_ns()}"
            worker = threading.Thread(target=lambda: run_with_lock(name, job, 30))
            worker.start()
            started.wait(3)
            skipped = run_with_lock(name, job, 30)  # 锁被占用 → 跳过
            release.set()
            worker.join()
            self.assertFalse(skipped)
            self.assertEqual(len(runs), 1)
        finally:
            settings.redis_url = original

    def test_file_lock_fallback_without_redis(self):
        original = settings.redis_url
        settings.redis_url = ""  # 强制走本地文件锁
        try:
            name = f"t_file_{time.time_ns()}"
            runs, started, release = [], threading.Event(), threading.Event()

            def job():
                runs.append(1)
                started.set()
                release.wait(3)

            worker = threading.Thread(target=lambda: run_with_lock(name, job, 30))
            worker.start()
            started.wait(3)
            skipped = run_with_lock(name, job, 30)
            release.set()
            worker.join()
            self.assertFalse(skipped)
            self.assertEqual(len(runs), 1)
        finally:
            settings.redis_url = original


class InProcessLimiterTest(unittest.TestCase):
    def test_token_bucket_still_works(self):
        limiter = TokenBucketLimiter({"api": 1})
        self.assertTrue(limiter.allow("k", "api")[0])
        self.assertFalse(limiter.allow("k", "api")[0])


if __name__ == "__main__":
    unittest.main()
