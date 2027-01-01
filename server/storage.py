import time,os,json,secrets,hashlib
from database import POSTGRES, IntegrityError, Errors, transaction
from pathlib import Path
from uuid import uuid4
from media import Problem

ROOT=Path(os.environ.get("DATA","/data"))
MAX=100*1024**2
PLANS={"free":("رایگان",10,0),"basic":("پایه",180,99000),
       "pro":("حرفه‌ای",600,249000),"org":("سازمانی",1800,599000)}
MONTH=86400*30
now=lambda:int(time.time())
uid=lambda:str(uuid4())
digest=lambda token:hashlib.sha256(token.encode()).hexdigest()

def db(*,read=False):
    return transaction(ROOT,read=read)

def pg_schema(d):
    if not d.execute("SELECT 1 FROM pg_namespace WHERE nspname='navanegar'").fetchone():
        d.execute("CREATE SCHEMA navanegar")
    if d.execute("SELECT current_schema()").fetchone()[0] != "navanegar":
        raise RuntimeError("Missing privileges for navanegar schema")
    d.executescript(Path(__file__).with_name("postgres.sql").read_text(encoding="utf8"))

def init():
    ROOT.mkdir(exist_ok=True)
    with db() as d:
        if POSTGRES:
            pg_schema(d)
        else:
            d.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,phone TEXT UNIQUE,plan TEXT,left_ms INTEGER,expires INTEGER);
        CREATE TABLE IF NOT EXISTS credentials(owner TEXT PRIMARY KEY,first TEXT,last TEXT,email TEXT UNIQUE,password TEXT,subject TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,owner TEXT,expires INTEGER);
        CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY,owner TEXT,plan TEXT,amount INTEGER,created INTEGER);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,owner TEXT,name TEXT,lang TEXT,created INTEGER,
            state TEXT,progress INTEGER DEFAULT 0,error TEXT,duration INTEGER,rows_json TEXT,version INTEGER DEFAULT 0);
        CREATE UNIQUE INDEX IF NOT EXISTS active ON jobs(owner) WHERE state IN ('upload','queued','running');
        CREATE INDEX IF NOT EXISTS history ON jobs(owner,created);
        """)

        import backoffice, projects
        backoffice.init(d)
        projects.init(d)
        if POSTGRES and (ROOT/"local.db").exists():
            if not d.execute("SELECT 1 FROM migrations WHERE name='sqlite-v1'").fetchone():
                raise RuntimeError("SQLite volume detected. Stop services and run migrate.py first.")

    if POSTGRES:
        (ROOT/"postgres.active").touch(exist_ok=True)

def login(phone,legacy=False):
    import backoffice as b
    token=secrets.token_urlsafe(32)
    with db() as d:
        if legacy and not d.execute("SELECT 1 FROM users WHERE phone=?",(phone,)).fetchone():raise Problem("فقط حساب آزمایشی قبلی مجاز است. ثبت‌نام کنید.")
        if phone.startswith("google-"):
            mapped=d.execute("SELECT phone FROM users JOIN credentials ON owner=id WHERE subject=?",(phone,)).fetchone()
            if mapped:phone=mapped[0]
        elif d.execute("SELECT 1 FROM users JOIN credentials ON owner=id WHERE phone=?",(phone,)).fetchone():
            raise Problem("با رمز عبور یا گوگل وارد شوید.")
        d.execute("INSERT INTO users(id,phone,plan,left_ms,expires) VALUES(?,?,'free',?,?) ON CONFLICT DO NOTHING",(uid(),phone,600000,now()+MONTH))
        owner=d.execute("SELECT id FROM users WHERE phone=?",(phone,)).fetchone()[0]
        b.check(d,owner)
        b.event(d,"user","ورود کاربر",owner)
        d.execute("DELETE FROM sessions WHERE expires<=?",(now(),))
        d.execute("INSERT INTO sessions SELECT ?,id,? FROM users WHERE phone=?",(digest(token),now()+86400,phone))
    return token

def account(token):
    with db() as d:
        row=d.execute("SELECT owner FROM sessions WHERE token=? AND expires>?",(digest(token),now())).fetchone()
        if not row: return None
        owner=row[0]
        d.execute("UPDATE users SET plan='free',left_ms=0,expires=? WHERE id=? AND expires<=?",(now()+MONTH,owner,now()))
        return dict(d.execute("SELECT * FROM users WHERE id=?",(owner,)).fetchone())

def purchase(owner,plan,key,expected=None):
    from backoffice import purchase as pay
    return pay(owner,plan,key,expected)

def reserve(owner,name,lang):
    key=uid()
    with db() as d:
        import backoffice as b
        b.check(d,owner)
        try:
            d.execute("INSERT INTO jobs(id,owner,name,lang,created,state) VALUES(?,?,?,?,?,'upload')",
                      (key,owner,name,lang,now()))
        except IntegrityError:
            raise Problem("یک فایل در حال پردازش است. وضعیت را در داشبورد ببینید.")
    return key

def owned(owner,key):
    with db(read=True) as d:
        row=d.execute("SELECT * FROM jobs WHERE owner=? AND id=? AND NOT EXISTS                 (SELECT 1 FROM parts a JOIN projects p ON p.id=a.project WHERE a.job=jobs.id AND p.purge_at<=?)",(owner,key,now())).fetchone()
        return dict(row) if row else None

def claim():
    with db() as d:
        row=d.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY created,rowid LIMIT 1").fetchone()
        if row:
            d.execute("UPDATE jobs SET state='running',progress=2 WHERE id=?",(row["id"],))
            return dict(row)

def finish(job,ms,rows):
    with db() as d:
        updated=d.execute("UPDATE jobs SET state='ready',duration=?,rows_json=?,progress=100 WHERE id=? AND owner=? AND state='running'",
                          (ms,json.dumps(rows,ensure_ascii=False),job["id"],job["owner"]))
        if updated.rowcount!=1: raise Problem("وضعیت فایل تغییر کرد.")
        if rows and not d.execute("UPDATE users SET left_ms=left_ms-? WHERE id=? AND left_ms>=? AND expires>?",
                         (ms,job["owner"],ms,now())).rowcount:
            raise Problem("اعتبار کافی نیست. تعرفه‌ها را بررسی کنید و فایل را دوباره بفرستید.")

        import projects
        projects.complete(d,job,ms)

def edit(owner,key,version,texts):
    with db() as d:
        item=d.execute("SELECT rows_json FROM jobs WHERE id=? AND owner=? AND state='ready' AND version=?",(key,owner,version)).fetchone()
        if not item: raise Problem("نسخه تغییر کرده است. متن را کپی و صفحه را تازه کنید.")
        rows=json.loads(item[0])
        if len(texts)!=len(rows): raise Problem("تعداد بخش‌ها تغییر کرده است.")
        for r,t in zip(rows,texts,strict=True):
            r["text"]=" ".join(t.splitlines()).strip()
            if not r["text"]: raise Problem("متن هیچ بخشی نباید خالی باشد.")
        d.execute("UPDATE jobs SET rows_json=?,version=version+1 WHERE id=? AND owner=?",(json.dumps(rows,ensure_ascii=False),key,owner))
