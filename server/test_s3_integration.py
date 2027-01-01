"""Disposable PostgreSQL, actual API and fake object transport."""
from check_postgres import require_test_database
require_test_database()

import os
import unittest
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
import api
import storage as s
import projects
import object_store as media


class MediaIntegration(unittest.TestCase):
    def test_sdk_configuration(self):
        store = media.configured(dict(S3_BUCKET="sample-media", S3_REGION="ir-central1",
            S3_ENDPOINT="https://s3.ir-central1.arvanstorage.ir",
            S3_ACCESS_KEY="fixture", S3_SECRET_KEY="fixture"))
        self.assertEqual(store.client.meta.region_name, "ir-central1")
        self.assertFalse(store.transfer.use_threads)

    def test_multipart_with_sdk(self):
        import boto3
        from boto3.s3.transfer import TransferConfig
        from moto import mock_aws
        import check_s3
        with mock_aws():
            client = boto3.client("s3", region_name="us-east-1")
            client.create_bucket(Bucket="private-test")
            store = media.Store("private-test", client, TransferConfig(use_threads=False))
            check_s3.check(store)
            self.assertEqual(client.list_objects_v2(Bucket=store.bucket)["KeyCount"], 0)

    def test_api_transfer_and_retention(self):
        bucket = "test-bucket"
        store = media.Store(bucket, Mock(), None)
        self.enterContext(patch.object(api, "store", store))
        self.enterContext(patch.dict(os.environ, S3_BUCKET=bucket))
        a = TestClient(api.app, base_url="http://127.0.0.1:8080")
        b = TestClient(api.app, base_url="http://127.0.0.1:8080")
        a.cookies.set("sid", s.login("09122220001"))
        b.cookies.set("sid", s.login("09122220002"))
        owner = s.account(a.cookies.get("sid"))["id"]
        k = projects.create(owner, "example.wav", "fa", 5)
        projects.append(owner, k, 0, b"12345")
        self.assertFalse(media.transfer_one(store, s))
        with s.db() as d:
            d.execute("UPDATE projects SET state='quote', total=1000 WHERE id=%s", (k,))
        store.client.head_object.return_value = {"ContentLength": 5}
        self.assertTrue(media.transfer_one(store, s))
        self.assertTrue((s.ROOT / k).exists())
        projects.start(owner, k, 0, 600000, False, 0)
        job = s.claim()
        audio = s.ROOT / (job["id"] + ".mp3")
        audio.write_bytes(b"sound")
        s.finish(job, 1000, [{"text":"sample"}])
        url = "/api/jobs/" + job["id"] + "/audio"
        self.assertEqual(a.get(url, headers={"Range":"bytes=1-2"}).content, b"ou")
        self.assertTrue(media.transfer_one(store, s))
        self.assertFalse(audio.exists())
        self.assertEqual(b.get(url).status_code, 404)
        store.client.get_object.assert_not_called()
        body = Mock()
        body.iter_chunks.return_value = iter([b"ou"])
        store.client.get_object.return_value = dict(Body=body, ContentLength=2, ContentRange="bytes 1-2/5")
        response = a.get(url, headers={"Range":"bytes=1-2"})
        self.assertEqual((response.status_code, response.content), (206, b"ou"))
        self.assertEqual(response.headers["content-range"], "bytes 1-2/5")
        body.close.assert_called()
        projects.cleanup()
        self.assertFalse((s.ROOT / k).exists())
        with patch.object(s, "now", return_value=s.now() + projects.KEEP + 1):
            projects.cleanup()
            self.assertIsNone(s.owned(owner, job["id"]))
            self.assertTrue(media.transfer_one(store, s))
            self.assertTrue(media.transfer_one(store, s))
            self.assertFalse(media.transfer_one(store, s))
        self.assertEqual(store.client.delete_object.call_count, 2)
