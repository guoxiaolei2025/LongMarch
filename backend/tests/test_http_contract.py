"""接口级测试：健康检查、安全响应头、文档页 CSP 例外（进程内 TestClient，无需外部服务）。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from fastapi.testclient import TestClient

    from app.main import app
except Exception as exc:  # pragma: no cover - 依赖缺失时跳过
    raise unittest.SkipTest(f"TestClient 不可用：{exc}")


class HttpContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

    def test_root(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("docs", r.json())

    def test_security_headers(self):
        r = self.client.get("/health")
        h = {k.lower(): v for k, v in r.headers.items()}
        self.assertEqual(h.get("x-content-type-options"), "nosniff")
        self.assertEqual(h.get("x-frame-options"), "DENY")
        self.assertIn("frame-ancestors", h.get("content-security-policy", ""))
        self.assertTrue(h.get("x-request-id"))

    def test_docs_without_csp(self):
        r = self.client.get("/docs")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("content-security-policy", {k.lower() for k in r.headers})

    def test_openapi(self):
        r = self.client.get("/openapi.json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("/api/map/nodes", r.json()["paths"])


if __name__ == "__main__":
    unittest.main()
