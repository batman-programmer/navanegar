"""Offline one-shot migration. Run with both old services stopped."""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
import storage as s

PERSISTENT = ("users","credentials","payments","jobs","tariffs","locked","offers",
              "recipients","sales","events","staff","projects","parts")
VOLATILE = ("sessions","console","oauth","challenges")

def check_source(src):
    src.execute("BEGIN")
    if src.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise RuntimeError("SQLite integrity check failed")
    tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not set(PERSISTENT) <= tables or tables - set(PERSISTENT + VOLATILE) - {"sqlite_sequence"}:
        raise RuntimeError("Unexpected SQLite schema. Check the installed version.")
    if (src.execute("SELECT 1 FROM jobs WHERE state IN ('running','upload','queued')").fetchone()
        or src.execute("SELECT 1 FROM projects WHERE state IN ('active','scanning','pending')").fetchone()):
        raise RuntimeError("Finish processing queued jobs before migrating")

def transfer(src,d):
    for table in PERSISTENT + VOLATILE:
        if d.execute(f'SELECT 1 FROM "{table}" LIMIT 1').fetchone():
            raise RuntimeError("Target is not empty. Refusing to merge.")
    counts = {}
    for table in PERSISTENT:
        # Use the known target schema, never compose SQL from SQLite metadata.
        cols = [r[0] for r in d.execute("""SELECT column_name FROM information_schema.columns
            WHERE table_schema='navanegar' AND table_name=? AND column_name!='rowid'
            ORDER BY ordinal_position""",(table,))]
        if set(cols) != {r[1] for r in src.execute(f'PRAGMA table_info("{table}")')}:
            raise RuntimeError(f"Column mismatch in {table}")
        names = ",".join('"'+c.replace('"','""')+'"' for c in cols)
        rows = src.execute(f'SELECT {names} FROM "{table}" ORDER BY rowid')
        insert = f'INSERT INTO "{table}" ({names}) VALUES (' + ",".join("?" for _ in cols) + ")"
        n = 0
        while batch := rows.fetchmany(16):
            d.executemany(insert,batch)
            n += len(batch)
        if n != d.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]:
            raise RuntimeError(f"Verification failed in {table}")
        counts[table]=n
    d.execute("UPDATE staff SET challenge=NULL,deadline=NULL,tries=0")
    # ALTER ... RESTART is transactional even for a rehearsal.
    seq = d.execute("SELECT coalesce(max(seq),0)+1 FROM events").fetchone()[0]
    d.execute(f"ALTER TABLE events ALTER COLUMN seq RESTART WITH {int(seq)}")
    d.execute("INSERT INTO migrations(name) VALUES('sqlite-v1')")
    return counts

class Rehearsal(Exception):
    pass

def migrate(apply=False):
    if not s.POSTGRES:
        raise RuntimeError("Set DB_BACKEND=postgres before importing")
    path = (s.ROOT/"local.db").resolve()
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as src:
        check_source(src)
        try:
            with s.db() as d:
                s.pg_schema(d)
                if d.execute("SELECT 1 FROM migrations WHERE name='sqlite-v1'").fetchone():
                    (s.ROOT/"postgres.active").touch(exist_ok=True)
                    print("Already migrated. No changes.")
                    return
                counts = transfer(src,d)
                if not apply:
                    raise Rehearsal
        except Rehearsal:
            print("Rehearsal rolled back.",counts)
        else:
            (s.ROOT/"postgres.active").touch(exist_ok=True)
            print("Committed.",counts)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    try:
        migrate(parser.parse_args().apply)
    except s.Errors as exc:
        # psycopg error details may include values of a failed row.
        raise SystemExit(f"PostgreSQL import failed ({type(exc).__name__}). Check TLS, role and schema.") from None
