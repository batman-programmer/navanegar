"""Connection policy and row decoding. No network activity at import."""
import os
import re
from decimal import Decimal
from pathlib import Path

def config():
    host = os.environ["PGHOST"]
    mode = os.getenv("PGSSLMODE", "verify-full")
    runner = host == "127.0.0.1" and os.getenv("PG_TEST") == "1"
    local = host == "postgres" and os.getenv("LOCAL_POSTGRES") == "1"
    if mode != "verify-full" and not (mode == "disable" and (runner or local)):
        raise RuntimeError("Cloud connections require verify-full")
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", host):
        raise RuntimeError("Expected one PostgreSQL hostname")
    opts = dict(host=host, port=int(os.getenv("PGPORT","5432")),
                dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"],
                password=Path(os.environ["DB_PASSWORD_FILE"]).read_text().rstrip("\r\n"),
                sslmode=mode, connect_timeout=7, application_name="navanegar",
                options="-c search_path=navanegar -c lock_timeout=15000")
    if not runner and not opts["password"]:
        raise RuntimeError("Empty database password")
    if mode == "verify-full":
        opts["sslrootcert"] = os.environ["PGSSLROOTCERT"]
    if os.getenv("PG_RELAY") == "1":
        opts.update(hostaddr="127.0.0.1",port=15432)
    return opts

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
