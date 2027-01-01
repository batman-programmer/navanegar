import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, MagicMock
from uuid import uuid4

import object_store as media


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.name = str(uuid4())
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.client = Mock()
        self.store = media.Store("test-bucket", self.client, None)

    def test_local_default_and_incomplete_config(self):
        self.assertIsNone(media.configured({}))
        for env in [{"S3_BUCKET": "test"}, {"NAV_S3_REQUIRED": "1"},
                    {k: "test" for k in media.FIELDS}]:
            self.assertRaises(RuntimeError, media.configured, env)

    def test_private_keys(self):
        self.assertEqual(media.key(self.name), "navanegar/v1/" + self.name)
        for name in ("../file", self.name + ".wav", self.name + "/x", "audio.mp3"):
            self.assertRaises(ValueError, media.key, name)

    def test_verify_upload(self):
        path = self.root / self.name
        path.write_bytes(b"test")
        self.client.head_object.return_value = {"ContentLength": 4}
        self.store.put(path, 4)
        self.assertEqual(self.client.upload_fileobj.call_args.kwargs["ExtraArgs"]["ACL"], "private")
        self.assertEqual(self.client.upload_fileobj.call_args.args[1:],
                         ("test-bucket", media.key(self.name)))
        self.client.head_object.return_value = {"ContentLength": 2}
        self.assertRaises(OSError, self.store.put, path, 4)
        self.assertTrue(path.exists())
        self.assertRaises(OSError, self.store.put, path, 3)

    def test_smoke_checks_private_access_and_cleans_up(self):
        import check_s3
        from io import BytesIO
        objects = {}
        def upload(f, bucket, key, **kwargs):
            f.seek(-64, 2)
            objects[key] = f.read()
        def get(Bucket, Key, Range):
            self.assertEqual(Range, "bytes=8388576-8388639")
            return {"ContentLength": 64, "Body": BytesIO(objects[Key])}
        self.client.upload_fileobj.side_effect = upload
        self.client.head_object.return_value = {"ContentLength": 8388640}
        self.client.get_object.side_effect = get
        self.client.delete_object.side_effect = lambda Bucket, Key: objects.pop(Key)
        check_s3.check(self.store, lambda *_: 403)
        self.assertFalse(objects)
        self.assertRaises(PermissionError, check_s3.check, self.store, lambda *_: 206)
        self.assertFalse(objects)

    def test_ranges(self):
        for value in ("bytes=4-9", "bytes=-10", "bytes=4-"):
            self.store.get(self.name + ".mp3", value)
            self.assertEqual(self.client.get_object.call_args.kwargs["Range"], value)
        for value in ("bytes=-", "bytes=2-4,9-20", "bytes=1-\r\nX: test"):
            self.assertRaises(media.InvalidRange, self.store.get, self.name, value)

    def test_retry_and_cleanup(self):
        s = MagicMock(ROOT=self.root)
        db = s.db.return_value.__enter__.return_value
        s.now.return_value = 10
        path = self.root / (self.name + ".mp3")
        path.write_bytes(b"sound")
        db.execute.return_value.fetchone.return_value = (path.name, self.name, 20, 100)
        self.client.head_object.return_value = {"ContentLength": 1}
        with self.assertLogs("object_store", level="WARNING"):
            media.transfer_one(self.store, s)
        self.assertTrue(path.exists())
        self.assertIn("retry_at=", db.execute.call_args.args[0])
        self.client.head_object.return_value = {"ContentLength": 5}
        media.transfer_one(self.store, s)
        self.assertFalse(path.exists())
        db.execute.return_value.fetchone.return_value = (path.name, None, None, None)
        media.transfer_one(self.store, s)
        self.client.delete_object.assert_called_once_with(Bucket="test-bucket", Key=media.key(path.name))
        self.assertIn("DELETE FROM media_objects", db.execute.call_args.args[0])
