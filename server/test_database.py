import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pg_config as database


class ConnectionPolicy(unittest.TestCase):
    def test_row(self):
        from types import SimpleNamespace
        cursor = SimpleNamespace(description=[SimpleNamespace(name=x) for x in ("id","amount")])
        r = database.row_factory(cursor)(["k",database.Decimal("4000000000")])
        self.assertEqual(dict(r),{"id":"k","amount":4000000000})
        self.assertEqual(r[1],r["amount"])
        self.assertEqual(tuple(r),("k",4000000000))

    def test_tls(self):
        with patch.dict("os.environ",{"PGHOST":"db.example.org","PGSSLMODE":"disable","PG_TEST":"1"}):
            self.assertRaises(RuntimeError,database.config)

    def test_cloud_and_relay(self):
        with tempfile.TemporaryDirectory() as root:
            pw=Path(root)/"pw"
            pw.write_text("test-only\n")
            env=dict(PGHOST="pg.example.org",PGDATABASE="app",PGUSER="user",
                     PGSSLROOTCERT="ca.pem",DB_PASSWORD_FILE=str(pw))
            with patch.dict("os.environ",env,clear=True):
                direct=database.config()
                self.assertEqual(direct["sslmode"],"verify-full")
                self.assertEqual(direct["password"],"test-only")
                with patch.dict("os.environ",{"PG_RELAY":"1"}):
                    relay=database.config()
                    self.assertEqual(relay["hostaddr"],"127.0.0.1")
                    self.assertEqual(relay["port"],15432)
                    self.assertEqual(relay["host"],direct["host"])
                    self.assertEqual(relay["sslmode"],"verify-full")
                pw.write_text("")
                self.assertRaises(RuntimeError,database.config)

    def test_missing_configuration_stops_startup(self):
        with patch.dict("os.environ",{},clear=True):
            self.assertRaises(KeyError,database.config)

    def test_private_development(self):
        with tempfile.TemporaryDirectory() as root:
            pw=Path(root)/"pw"
            pw.write_text("temporary")
            env=dict(PGHOST="postgres",PGDATABASE="navanegar",PGUSER="navanegar_app",
                     PGSSLMODE="disable",DB_PASSWORD_FILE=str(pw),LOCAL_POSTGRES="1")
            with patch.dict("os.environ",env,clear=True):
                self.assertEqual(database.config()["host"],"postgres")
                with patch.dict("os.environ",{"PGHOST":"external.example.org"}):
                    self.assertRaises(RuntimeError,database.config)
