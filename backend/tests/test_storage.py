"""单元测试：SigV4 签名（AWS 官方示例向量）+ 存储抽象（local / oss 配置校验）。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.services import storage  # noqa: E402

# AWS S3 文档「Example: GET Object」示例向量
AWS_EXAMPLE = {
    "method": "GET",
    "url": "https://examplebucket.s3.amazonaws.com/test.txt",
    "region": "us-east-1",
    "service": "s3",
    "access_key": "AKIAIOSFODNN7EXAMPLE",
    "secret_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    "amz_date": "20130524T000000Z",
    "extra_headers": {"range": "bytes=0-9"},
    "expected_signature": "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41",
}


class SigV4Test(unittest.TestCase):
    def test_matches_aws_documented_example(self):
        headers = storage.sign_v4(
            method=AWS_EXAMPLE["method"],
            url=AWS_EXAMPLE["url"],
            region=AWS_EXAMPLE["region"],
            service=AWS_EXAMPLE["service"],
            access_key=AWS_EXAMPLE["access_key"],
            secret_key=AWS_EXAMPLE["secret_key"],
            amz_date=AWS_EXAMPLE["amz_date"],
            extra_headers=AWS_EXAMPLE["extra_headers"],
        )
        self.assertIn(f"Signature={AWS_EXAMPLE['expected_signature']}", headers["Authorization"])
        self.assertIn("SignedHeaders=host;range;x-amz-content-sha256;x-amz-date", headers["Authorization"])
        self.assertEqual(
            headers["x-amz-content-sha256"],
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )

    def test_signature_changes_with_payload(self):
        kwargs = dict(
            method="PUT",
            url="https://examplebucket.s3.amazonaws.com/k.png",
            region="cn-hangzhou",
            service="s3",
            access_key="AK",
            secret_key="SK",
            amz_date="20130524T000000Z",
        )
        a = storage.sign_v4(payload=b"aaa", **kwargs)
        b = storage.sign_v4(payload=b"bbb", **kwargs)
        self.assertNotEqual(a["Authorization"], b["Authorization"])

    def test_object_url_includes_prefix_and_bucket(self):
        original = (settings.oss_endpoint, settings.oss_bucket, settings.oss_path_prefix)
        try:
            settings.oss_endpoint = "https://oss-cn-hangzhou.aliyuncs.com"
            settings.oss_bucket = "my-bucket"
            settings.oss_path_prefix = "long-march"
            url, key = storage.oss_object_url("uploads/a.png")
            self.assertEqual(key, "long-march/uploads/a.png")
            self.assertEqual(
                url, "https://my-bucket.oss-cn-hangzhou.aliyuncs.com/long-march/uploads/a.png"
            )
        finally:
            settings.oss_endpoint, settings.oss_bucket, settings.oss_path_prefix = original

    def test_oss_missing_config_raises(self):
        original = settings.oss_endpoint
        try:
            settings.oss_endpoint = ""
            with self.assertRaises(storage.StorageError):
                storage.oss_object_url("x.png")
        finally:
            settings.oss_endpoint = original


class LocalStorageTest(unittest.TestCase):
    def test_local_save_and_resolve(self):
        original = settings.storage_backend
        try:
            settings.storage_backend = "local"
            res = storage.save_bytes("unit-test.txt", b"hello", subdir="unittest_tmp")
            self.assertTrue(res["url"].startswith("/static/unittest_tmp/"))
            self.assertTrue(Path(res["path"]).exists())
            self.assertEqual(storage.local_path(res["url"]), Path(res["path"]))
            Path(res["path"]).unlink()
            Path(res["path"]).parent.rmdir()
        finally:
            settings.storage_backend = original

    def test_storage_mode(self):
        original = settings.storage_backend
        try:
            settings.storage_backend = "local"
            self.assertEqual(storage.storage_mode(), "local")
            settings.storage_backend = "oss"
            self.assertEqual(storage.storage_mode(), "oss")
        finally:
            settings.storage_backend = original


if __name__ == "__main__":
    unittest.main()
