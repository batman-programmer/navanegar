import unittest
from runtime import production_host,proxy_client

class Policy(unittest.TestCase):
    def setUp(self):
        self.env=dict(APP_ENV="production",PUBLIC_HOST="nava-negar.ir",SMTP_HOST="smtp.invalid",
                      SMTP_FROM="sender@example.invalid",KAVENEGAR_KEY="test",KAVENEGAR_TEMPLATE="test")

    def test_production(self):
        self.assertEqual(production_host(self.env),"nava-negar.ir")
        self.assertIsNone(production_host(dict(APP_ENV="development")))

    def test_unsafe(self):
        for k in ("DEV_MAILBOX","ALLOW_LEGACY_LOGIN","PG_TEST","LOCAL_POSTGRES","CODESPACE_NAME"):
            self.assertRaises(RuntimeError,production_host,{**self.env,k:"1"})
        for k,v in (("APP_ENV",""),("PUBLIC_HOST","https://bad"),("PUBLIC_HOST","localhost"),
                    ("KAVENEGAR_KEY",""),("SMTP_HOST",""),("PGSSLMODE","disable"),("GOOGLE_CLIENT_ID","only")):
            self.assertRaises(RuntimeError,production_host,{**self.env,k:v})

    def test_proxy(self):
        host=self.env["PUBLIC_HOST"]
        headers={"host":host,"x-real-ip":"192.0.2.1","x-forwarded-proto":"https"}
        self.assertEqual(proxy_client(headers,host),"192.0.2.1")
        for key in headers:
            self.assertIsNone(proxy_client({**headers,key:"untrusted"},host))
