"""Shared database boundary. Only local development uses the SQLite backend."""
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

BACKEND = os.getenv("DB_BACKEND", "sqlite")
if BACKEND not in ("postgres", "sqlite"):
    raise RuntimeError("Unknown DB_BACKEND")
POSTGRES = BACKEND == "postgres"
if POSTGRES:
    import psycopg
    from psycopg_pool import ConnectionPool, PoolTimeout
    IntegrityError = psycopg.IntegrityError
    Errors = (psycopg.Error, PoolTimeout)
else:
    IntegrityError = sqlite3.IntegrityError
    Errors = (sqlite3.Error,)

_pool = None
_mutex = threading.Lock()
# Preserve atomic read/modify/write across API and worker, including discount caps.
LOCK = 715290311

def config():
    host = os.environ["PGHOST"]
    mode = os.getenv("PGSSLMODE", "verify-full")
    if mode != "verify-full" and not (mode == "disable" and host in ("127.0.0.1","localhost")
                                     and os.getenv("PG_TEST") == "1"):
        raise RuntimeError("Cloud connections require verify-full")
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", host):
        raise RuntimeError("Expected one PostgreSQL hostname")
    opts = dict(host=host, port=int(os.getenv("PGPORT","5432")),
                dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
                password=Path(os.environ["DB_PASSWORD_FILE"]).read_text().rstrip("\r\n"),
                sslmode=mode, connect_timeout=7, application_name="navanegar",
                options="-c search_path=navanegar -c lock_timeout=15000")
    if mode == "verify-full":
        opts["sslrootcert"] = os.environ["PGSSLROOTCERT"]
    if os.getenv("PG_RELAY") == "1":
        opts.update(hostaddr="127.0.0.1",port=15432)
    return opts

def pool():
    global _pool
    with _mutex:
        if _pool is None:
            _pool = ConnectionPool(kwargs=config(), min_size=1, max_size=5, timeout=15,
                                   check=ConnectionPool.check_connection, open=True)
        return _pool

class Row(tuple):
    """Support mapping, numeric access and unpacking for existing domain code."""
    def keys(self):
        return self.indexes.keys()

    def __getitem__(self, key):
        return super().__getitem__(self.indexes[key] if isinstance(key, str) else key)

def row_factory(cursor):
    if cursor.description is None:
        return tuple
    indexes = {col.name:i for i,col in enumerate(cursor.description)}
    def make(values):
        # PostgreSQL SUM(bigint) returns integral NUMERIC.
        row = Row(int(v) if isinstance(v,Decimal) else v for v in values)
        row.indexes = indexes
        return row
    return make

def placeholders(sql):
    # Application SQL uses only qmarks and :name parameters outside literals.
    return re.sub(r"(?<!:):([a-zA-Z_]\w*)", r"%(\1)s", sql.replace("%","%%").replace("?","%s"))

class Postgres:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, args=()):
        return self.conn.cursor(row_factory=row_factory).execute(placeholders(sql),args)

    def executemany(self, sql, rows):
        self.conn.cursor().executemany(placeholders(sql),rows)

    def executescript(self, ddl):
        self.conn.execute(ddl, prepare=False)

@contextmanager
def transaction(root, *, read=False):
    if POSTGRES:
        with pool().connection() as conn:
            if read:
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            else:
                conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                conn.execute("SELECT pg_advisory_xact_lock(%s)",(LOCK,))
            yield Postgres(conn)
        return
    if (root/"postgres.active").exists():
        raise RuntimeError("PostgreSQL volume: use the PostgreSQL Compose configuration")
    conn = sqlite3.connect(root/"local.db", timeout=8)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute("BEGIN" if read else "BEGIN IMMEDIATE")
            yield conn
    finally:
        conn.close()
