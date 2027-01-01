"""Integration runner for a disposable PostgreSQL cluster on CI loopback only."""
import os
import subprocess
import sys
import tempfile
import uuid

def require_test_database():
    if (os.getenv("PG_TEST") != "1" or os.getenv("PGHOST") != "127.0.0.1"
            or not os.getenv("PGDATABASE","").startswith("navtest_")):
        raise RuntimeError("Run check_postgres.py on an isolated local test cluster")

def run():
    import psycopg
    from psycopg import sql
    if os.getenv("PG_TEST") != "1" or os.getenv("PGHOST") != "127.0.0.1":
        raise RuntimeError("Requires disposable test cluster")
    os.environ.update(APP_ENV="development",PGSSLMODE="disable")
    # New databases only, on a runner destroyed at the end of the job.
    with psycopg.connect(dbname="postgres",autocommit=True) as admin:
        os.environ["PGDATABASE"]="navtest_discovery"
        targets=["test_s3_integration","test_api","test_admin.Integration","test_database","test_postgres","test_production"]
        for suite in ("test_core.Test","test_admin.Rules"):
            import unittest
            module,cls=suite.split(".")
            tests=unittest.defaultTestLoader.getTestCaseNames(getattr(__import__(module),cls))
            targets.extend(f"{suite}.{method}" for method in tests)
        for target in targets:
            name="navtest_"+uuid.uuid4().hex
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            with tempfile.TemporaryDirectory() as root:
                env={**os.environ,"PGDATABASE":name,"DATA":root}
                cmd=[sys.executable,"-m","unittest","-v",target]
                subprocess.run(cmd,check=True,env=env)

if __name__=="__main__":
    if os.getenv("PG_TEST")!="1" or os.getenv("PGHOST")!="127.0.0.1":
        sys.exit("Disposable CI database required")
    run()
