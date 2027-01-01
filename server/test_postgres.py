"""Run with check_postgres.py on a fresh PostgreSQL 17 database."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from check_postgres import require_test_database
require_test_database()

import psycopg
import storage as s


class Postgres(unittest.TestCase):
    def test_shared_queue_and_transaction(self):
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: s.init(),range(2)))
        with s.db(read=True) as d:
            self.assertEqual(d.execute("SELECT current_schema()").fetchone()[0],"navanegar")
            self.assertEqual(d.execute("SELECT count(*) FROM tariffs").fetchone()[0],4)
        owner=s.account(s.login("09123450999"))["id"]
        key=s.reserve(owner,"ضبط فارسی","fa")
        with s.db() as d:
            d.execute("UPDATE jobs SET state='queued' WHERE id=%s",(key,))
        with ThreadPoolExecutor(2) as pool:
            jobs=list(pool.map(lambda _:s.claim(),range(2)))
        self.assertEqual(sum(j is not None for j in jobs),1)
        s.finish(next(j for j in jobs if j),1500,[{"text":"سلام"}])
        self.assertIn("سلام",s.owned(owner,key)["rows_json"])
        with self.assertRaises(RuntimeError):
            with s.db() as d:
                d.execute("UPDATE users SET left_ms=0 WHERE id=%s",(owner,))
                raise RuntimeError("Rollback fixture")
        with s.db(read=True) as d:
            self.assertEqual(d.execute("SELECT left_ms FROM users WHERE id=%s",(owner,)).fetchone()[0],598500)
        with self.assertRaises(psycopg.errors.ReadOnlySqlTransaction):
            with s.db(read=True) as d:
                d.execute("UPDATE users SET left_ms=0 WHERE id=%s",(owner,))
