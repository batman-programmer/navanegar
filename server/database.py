"""PostgreSQL connection pool and transaction boundaries for both processes."""
import threading
from contextlib import contextmanager
from pg_config import config, row_factory

import psycopg
from psycopg_pool import ConnectionPool, PoolTimeout

IntegrityError = psycopg.IntegrityError
Errors = (psycopg.Error, PoolTimeout)

_pool = None
_mutex = threading.Lock()
# Preserve atomic read/modify/write across API and worker, including discount caps.
LOCK = 715290311

def pool():
    global _pool
    with _mutex:
        if _pool is None:
            _pool = ConnectionPool(kwargs={**config(),"row_factory": row_factory}, min_size=1, max_size=5, timeout=15,
                                   check=ConnectionPool.check_connection, open=True)
        return _pool

@contextmanager
def transaction(*, read=False):
    with pool().connection() as conn:
        if read:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        else:
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            conn.execute("SELECT pg_advisory_xact_lock(%s)",(LOCK,))
        yield conn
