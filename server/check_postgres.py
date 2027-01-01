"""Integration runner for a disposable PostgreSQL cluster on CI loopback only."""
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

def exercise():
    import migrate
    import storage as s
    subprocess.run([sys.executable,"-c", """
import storage as s
import projects
s.init()
owner=s.account(s.login('09123450000'))['id']
s.purchase(owner,'pro','legacy-payment')
key=projects.create(owner,'test.wav','fa',5)
projects.append(owner,key,0,b'hello')
with s.db() as d:
    d.execute("UPDATE projects SET state='quote',total=1000")
    d.execute("INSERT INTO staff(role,salt) VALUES('owner',?)",(b'bytes',))
projects.start(owner,key,0,36000000,False,0)
s.finish(s.claim(),1000,[dict(start=0,end=1000,text='سلام')])
"""],check=True,env={**os.environ,"DB_BACKEND":"sqlite"})
    migrate.migrate()
    with s.db() as d:
        assert d.execute("SELECT to_regclass('navanegar.users')").fetchone()[0] is None
    migrate.migrate(True)
    migrate.migrate(True)
    s.init()
    with s.db(read=True) as d:
        assert d.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
        assert d.execute("SELECT salt FROM staff").fetchone()[0] == b'bytes'
        assert d.execute("SELECT left_ms FROM users").fetchone()[0] == 35999000
        assert d.execute("SELECT amount FROM payments").fetchone()[0] == 249000
        assert 'سلام' in d.execute("SELECT rows_json FROM jobs JOIN parts ON job=id").fetchone()[0]
    assert s.login("09123450000")  # also checks next event sequence
    with s.db() as d:
        d.execute("DELETE FROM migrations")
    try:
        migrate.migrate(True)
    except RuntimeError as err:
        assert "not empty" in str(err)
    else:
        raise AssertionError("import into occupied schema accepted")

def run():
    import psycopg
    from psycopg import sql
    if os.getenv("PG_TEST") != "1" or os.getenv("PGHOST") != "127.0.0.1":
        raise RuntimeError("Requires disposable test cluster")
    os.environ.update(DB_BACKEND="postgres",APP_ENV="development",PGSSLMODE="disable")
    # New databases only, on a runner destroyed at the end of the job.
    with psycopg.connect(dbname="postgres",autocommit=True) as admin:
        targets=["migration","test_api","test_admin.Integration","test_database"]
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
                cmd=[sys.executable,__file__,"migration"] if target=="migration" else [
                    sys.executable,"-m","unittest","-v",target]
                subprocess.run(cmd,check=True,env=env)

if __name__=="__main__":
    if os.getenv("PG_TEST")!="1" or os.getenv("PGHOST")!="127.0.0.1":
        sys.exit("Disposable CI database required")
    if len(sys.argv)==2 and sys.argv[1]=="migration":
        exercise()
    else:
        run()
