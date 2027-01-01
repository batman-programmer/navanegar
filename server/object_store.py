"""Private Arvan S3 storage. Only the API has network access and credentials."""
import asyncio
import logging
import os
import re
import stat
import time
from uuid import UUID

log = logging.getLogger(__name__)
FIELDS = ("S3_ENDPOINT", "S3_REGION", "S3_BUCKET", "S3_ACCESS_KEY", "S3_SECRET_KEY")


def configured(env):
    if not env.get("NAV_S3_REQUIRED") and not any(k in env for k in FIELDS):
        return None
    if not all(env.get(k, "").strip() for k in FIELDS):
        raise RuntimeError("Incomplete S3 configuration")
    region, bucket = env["S3_REGION"], env["S3_BUCKET"]
    if (not re.fullmatch(r"[a-z0-9-]+", region)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket)
            or env["S3_ENDPOINT"] != f"https://s3.{region}.arvanstorage.ir"):
        raise RuntimeError("Invalid Arvan S3 endpoint, region or bucket")
    import boto3
    from botocore.config import Config
    from boto3.s3.transfer import TransferConfig
    client = boto3.client("s3", region_name=region, endpoint_url=env["S3_ENDPOINT"],
        aws_access_key_id=env["S3_ACCESS_KEY"], aws_secret_access_key=env["S3_SECRET_KEY"],
        config=Config(signature_version="s3v4", connect_timeout=5, read_timeout=45,
                      retries={"total_max_attempts": 3, "mode": "standard"},
                      request_checksum_calculation="when_required",
                      response_checksum_validation="when_required",
                      s3={"addressing_style": "virtual"}))
    return Store(bucket, client, TransferConfig(use_threads=False,
        multipart_chunksize=8 * 1024**2, preferred_transfer_client="classic"))


def key(name):
    raw = name.removesuffix(".mp3")
    if str(UUID(raw)) != raw:
        raise ValueError("Invalid media ID")
    return "navanegar/v1/" + name


class Store:
    def __init__(self, bucket, client, transfer):
        self.bucket, self.client, self.transfer = bucket, client, transfer

    def put(self, path, expected, progress=None):
        target = key(path.name)
        with open(path, "rb", opener=lambda p, flags: os.open(
                p, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))) as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or not info.st_size or (
                    expected is not None and info.st_size != expected):
                raise OSError("Invalid local media")
            self.client.upload_fileobj(f, self.bucket, target,
                ExtraArgs={"ACL": "private", "ContentType": "audio/mpeg" if path.suffix else "application/octet-stream"},
                Config=self.transfer, Callback=progress)
        result = self.client.head_object(Bucket=self.bucket, Key=target)
        if result["ContentLength"] != info.st_size:
            raise OSError("Remote size mismatch")

    def get(self, name, byte_range):
        options = {"Bucket": self.bucket, "Key": key(name)}
        if byte_range:
            if not re.fullmatch(r"bytes=(?:[0-9]{1,18}-[0-9]{0,18}|-[0-9]{1,18})", byte_range):
                raise InvalidRange
            options["Range"] = byte_range
        return self.client.get_object(**options)


class InvalidRange(Exception):
    pass


def local_play(stream, byte_range):
    """Own the open descriptor even if archiving unlinks the path mid-response."""
    from fastapi import HTTPException
    from fastapi.responses import StreamingResponse
    from starlette.background import BackgroundTask
    size = os.fstat(stream.fileno()).st_size
    start, end = 0, size - 1
    headers = {"Accept-Ranges": "bytes"}
    if byte_range:
        match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", byte_range)
        if match:
            first, last = match.groups()
            start = int(first) if first else max(0, size - int(last or 0))
            if first and last:
                end = min(end, int(last))
        if not match or start > end:
            stream.close()
            raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    headers["Content-Length"] = str(end - start + 1)

    def chunks():
        with stream:
            stream.seek(start)
            remaining = end - start + 1
            while remaining:
                data = stream.read(min(remaining, 128 * 1024))
                if not data:
                    break
                remaining -= len(data)
                yield data
    return StreamingResponse(chunks(), status_code=206 if byte_range else 200,
        media_type="audio/mpeg", headers=headers, background=BackgroundTask(stream.close))


def play(store, name, byte_range):
    from fastapi import HTTPException
    from fastapi.responses import StreamingResponse
    from starlette.background import BackgroundTask
    try:
        result = store.get(name, byte_range)
    except Exception as exc:
        if isinstance(exc, InvalidRange) or getattr(exc, "response", {}).get(
                "ResponseMetadata", {}).get("HTTPStatusCode") == 416:
            raise HTTPException(416) from None
        raise HTTPException(503, "پخش صدا موقتاً در دسترس نیست. کمی بعد دوباره تلاش کنید.") from None
    body = result["Body"]
    headers = {"Accept-Ranges": "bytes", "Content-Length": str(result["ContentLength"])}
    if "ContentRange" in result:
        headers["Content-Range"] = result["ContentRange"]
    def chunks():
        try:
            yield from body.iter_chunks(chunk_size=128 * 1024)
        finally:
            body.close()
    return StreamingResponse(chunks(),
        status_code=206 if "ContentRange" in result else 200, headers=headers,
        media_type="audio/mpeg", background=BackgroundTask(body.close))


def transfer_one(store, s):
    # One API process per stack. Never hold the global write lock across S3 I/O.
    with s.db(read=True) as db:
        row = db.execute("""SELECT m.name,p.id,p.size,p.purge_at FROM media_objects m
            LEFT JOIN projects p ON p.id=m.project
            WHERE m.bucket=%s AND m.retry_at<=%s AND (p.id IS NULL OR
                (NOT m.uploaded AND p.state IN ('quote','active','done')
                AND (p.purge_at IS NULL OR p.purge_at>%s)))
            ORDER BY (p.id IS NULL) DESC, m.retry_at, (m.name<>m.project) DESC, p.updated
            LIMIT 1""", (store.bucket, s.now(), s.now())).fetchone()
    if not row:
        return False
    name, project, size, expiry = row
    try:
        if project is None:
            store.client.delete_object(Bucket=store.bucket, Key=key(name))
            with s.db() as db:
                db.execute("DELETE FROM media_objects WHERE name=%s AND bucket=%s",
                           (name, store.bucket))
        else:
            checked = time.monotonic()

            def check_expiry(_):
                nonlocal checked, expiry
                # A conversion may finish or expire during a long multipart transfer.
                if time.monotonic() - checked > 15:
                    with s.db(read=True) as db:
                        current = db.execute("SELECT purge_at FROM projects WHERE id=%s",
                                             (project,)).fetchone()
                    if not current:
                        raise OSError("Project removed")
                    expiry = current[0]
                    checked = time.monotonic()
                if expiry and s.now() >= expiry:
                    raise OSError("Media expired")
            path = s.ROOT / name
            store.put(path, size if name == project else None, check_expiry)
            with s.db() as db:
                db.execute("UPDATE media_objects SET uploaded=TRUE WHERE name=%s AND bucket=%s",
                           (name, store.bucket))
            # Source is still needed locally for the next ASR part.
            if name != project:
                path.unlink(missing_ok=True)
    except Exception as exc:
        log.warning("S3 %s failed (%s), retry scheduled",
                    "upload" if project else "delete", type(exc).__name__)
        with s.db() as db:
            db.execute("UPDATE media_objects SET retry_at=%s WHERE name=%s AND bucket=%s",
                       (s.now() + 15, name, store.bucket))
    return True


async def maintain(store, s):
    while True:
        try:
            if await asyncio.to_thread(transfer_one, store, s):
                continue
        except Exception as exc:
            log.warning("Media queue unavailable (%s)", type(exc).__name__)
        await asyncio.sleep(2)
