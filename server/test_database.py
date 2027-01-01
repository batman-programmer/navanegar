import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import database
import migrate
import storage as s


class Adapter(unittest.TestCase):
    def test_placeholders(self):
        self.assertEqual(database.placeholders("WHERE x=? AND y LIKE 'google-%'"),
                     "WHERE x=%s AND y LIKE 'google-%%'")
        self.assertEqual(database.placeholders("a=:q OR b=:q LIMIT 1 OFFSET :offset"),
                     "a=%(q)s OR b=%(q)s LIMIT 1 OFFSET %(offset)s")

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

    @unittest.skipIf(s.POSTGRES,"SQLite source checks")
    def test_source(self):
        with tempfile.TemporaryDirectory() as root, patch.object(s,"ROOT",Path(root)):
            s.init()
            with closing(sqlite3.connect(s.ROOT/"local.db")) as src:
                migrate.check_source(src)
                src.rollback()
                s.reserve(s.account(s.login("09000000001"))["id"],"voice","fa")
                self.assertRaises(RuntimeError,migrate.check_source,src)
                src.rollback()
            (s.ROOT/"postgres.active").touch()
            self.assertRaises(RuntimeError,s.init)


    @unittest.skipIf(s.POSTGRES,"SQLite transfer fixture")
    def test_import_mapping(self):
        # Exercise column mapping locally. Real PostgreSQL DDL is tested in CI.
        with tempfile.TemporaryDirectory() as root, patch.object(s,"ROOT",Path(root)):
            s.init()
            owner=s.account(s.login("09100000001"))["id"]
            s.purchase(owner,"basic","checkout")
            with s.db() as src, closing(sqlite3.connect(":memory:")) as target:
                for ddl, in src.execute("SELECT sql FROM sqlite_master WHERE type='table'"):
                    target.execute(ddl)
                target.execute("CREATE TABLE challenges(id TEXT PRIMARY KEY)")
                target.execute("CREATE TABLE migrations(name TEXT PRIMARY KEY)")
                class Target:
                    def execute(self,sql,args=()):
                        if "information_schema.columns" in sql:
                            return target.execute("SELECT name FROM pragma_table_info(?)",args)
                        if sql.startswith("ALTER TABLE events"):
                            return
                        return target.execute(sql,args)
                    def executemany(self,sql,rows):
                        target.executemany(sql,rows)
                counts=migrate.transfer(src,Target())
                self.assertEqual(counts["users"],1)
                self.assertEqual(target.execute("SELECT left_ms FROM users").fetchone()[0],10800000)
                self.assertEqual(target.execute("SELECT amount FROM payments").fetchone()[0],99000)
                self.assertEqual(target.execute("SELECT count(*) FROM sessions").fetchone()[0],0)
                self.assertRaises(RuntimeError,migrate.transfer,src,Target())
