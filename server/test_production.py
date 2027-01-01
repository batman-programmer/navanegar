"""Production HTTP behavior against a disposable test database only."""
import os
import unittest
from unittest.mock import patch
from check_postgres import require_test_database
require_test_database()

from fastapi.testclient import TestClient
import database

# Capture only the throwaway CI connection. Production settings stay fail-closed.
isolated = database.config()
host = "nava-negar.ir"
origin = "https://" + host
os.environ.update(APP_ENV="production", PUBLIC_HOST=host, PGSSLMODE="verify-full",
                  KAVENEGAR_KEY="fixture", KAVENEGAR_TEMPLATE="fixture",
                  SMTP_HOST="smtp.invalid", SMTP_FROM="test@example.invalid")
os.environ.pop("PG_TEST")
with patch.object(database,"config",return_value=isolated):
    import api

class Production(unittest.TestCase):
    def setUp(self):
        self.headers={"X-Real-IP":"192.0.2.1","X-Forwarded-Proto":"https",
                      "Origin":origin,"X-Nevis":"1"}
        self.client=TestClient(api.app,base_url=origin,headers=self.headers)

    def test_proxy_only(self):
        self.assertEqual(self.client.get("/api/ready").json()["environment"],"production")
        for bad in [{"Host":"evil.example"},{"X-Forwarded-Proto":"http"},{"X-Real-IP":"bad"}]:
            self.assertEqual(self.client.get("/api/me",headers=bad).status_code,403)
        self.assertEqual(self.client.post("/api/logout",headers={"Origin":"http://"+host},json={}).status_code,403)
        self.assertIn("Secure",self.client.post("/api/logout",json={}).headers["set-cookie"])

    def test_no_demo(self):
        info=self.client.get("/api/me").json()
        for k in ("demo","dev_sms","legacy"):
            self.assertFalse(info[k])
        for path in ("/api/login","/api/demo-pay"):
            self.assertIn(self.client.post(path,json={}).status_code,(404,405))
        token=api.s.login("09122334455")
        self.client.cookies.set("sid",token)
        path="/api/projects/"+api.s.uid()+"/start"
        with patch.object(api.p,"enqueue") as add:
            r=self.client.post(path,json=dict(cursor=0,left=600000,full=True,cost=1000))
            self.assertEqual(r.status_code,409)
            self.assertIn("پرداخت آنلاین",r.json()["detail"])
            add.assert_not_called()
        with api.s.db(read=True) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM payments").fetchone()[0],0)

    def test_google_origin(self):
        from urllib.parse import urlparse,parse_qs
        with patch.object(api.google_login,"enabled",return_value=True):
            login=self.client.post("/api/google/start",json={})
        self.assertIn("Secure",login.headers["set-cookie"])
        self.assertEqual(parse_qs(urlparse(login.json()["url"]).query)["redirect_uri"],[origin+"/api/google/callback"])
