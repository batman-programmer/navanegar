"""Opt-in smoke test for the API image. Only touches one fresh synthetic object."""
from contextlib import closing
from pathlib import Path
import os
import tempfile
from uuid import uuid4

import object_store


def anonymous_status(store, name):
    # Probe the exact public URL without SDK signing, cookies, netrc or redirects.
    from urllib.parse import urlsplit
    import requests
    host = urlsplit(store.client.meta.endpoint_url).hostname
    url = f"https://{store.bucket}.{host}/{object_store.key(name)}"
    with requests.Session() as session:
        session.trust_env = False
        with session.get(url, stream=True,
                         allow_redirects=False, timeout=(5, 10)) as response:
            return response.status_code


def check(store, anonymous=anonymous_status):
    if not store:
        raise RuntimeError("Storage disabled")
    name = str(uuid4())
    marker = os.urandom(64)
    boundary = 8 * 1024**2
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / name
        with path.open("wb") as stream:
            stream.seek(boundary - 32)
            stream.write(marker)
        try:
            store.put(path, boundary + 32)
            response = store.get(name, f"bytes={boundary-32}-{boundary+31}")
            with closing(response["Body"]) as body:
                if response["ContentLength"] != 64 or body.read(65) != marker:
                    raise RuntimeError("Invalid range response")
            if anonymous(store, name) not in (401, 403, 404):
                raise PermissionError("Anonymous access not denied")
        finally:
            store.client.delete_object(Bucket=store.bucket, Key=object_store.key(name))


if __name__ == "__main__":
    try:
        check(object_store.configured(os.environ))
    except Exception as exc:
        raise SystemExit("S3 check failed: " + type(exc).__name__) from None
    print("S3 OK: multipart, range, anonymous access denied, delete accepted")
