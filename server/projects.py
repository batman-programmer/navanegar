"""Resumable source uploads and sequential ASR parts. All durations in ms."""
import os,shutil,subprocess
import storage as s
import backoffice as b
from media import Problem, stamp

CHUNK=4*1024**2
MAX_BYTES=32*1024**3
PART=1800000
MAX_TIME=200*3600000
TTL=7*86400
KEEP=10*86400

def init(d):
    if not s.POSTGRES:
        import sqlite3
        d.executescript("""
        CREATE TABLE IF NOT EXISTS oauth(state TEXT PRIMARY KEY,browser TEXT,verifier TEXT,expires INTEGER);
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,owner TEXT,name TEXT,lang TEXT,
          size INTEGER,received INTEGER DEFAULT 0,updated INTEGER,state TEXT,error TEXT,
          total INTEGER DEFAULT 0,cursor INTEGER DEFAULT 0,target INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS projects_by_owner ON projects(owner,updated);
        CREATE TABLE IF NOT EXISTS parts(job TEXT PRIMARY KEY,project TEXT,offset INTEGER,length INTEGER);
        CREATE INDEX IF NOT EXISTS parts_by_project ON parts(project,offset);
        UPDATE tariffs SET minutes=10 WHERE plan='free';
        """)

        if 'purge_at' not in [r[1] for r in d.execute("PRAGMA table_info(projects)")]:
            try:
                d.execute("ALTER TABLE projects ADD COLUMN purge_at INTEGER")
            except sqlite3.OperationalError as e:
                if "duplicate column" not in str(e):raise
    d.execute("""UPDATE projects SET purge_at=coalesce((SELECT min(j.created) FROM jobs j JOIN parts a
        ON a.job=j.id WHERE a.project=projects.id AND j.state='ready'),updated)+?
        WHERE cursor>0 AND purge_at IS NULL""",(KEEP,))
    d.execute("CREATE INDEX IF NOT EXISTS expires_media ON projects(purge_at)")

def get(d,owner,key):
    p=d.execute("SELECT * FROM projects WHERE owner=? AND id=?",(owner,key)).fetchone()
    if not p:raise Problem("پروژه در دسترس نیست. از داشبورد دوباره انتخاب کنید.")
    if p["purge_at"] and p["purge_at"]<=s.now():raise Problem("مهلت نگهداری این پروژه تمام شده است.")
    return dict(p)

def space(need):
    if shutil.disk_usage(s.ROOT).free<need+512*1024**2:
        raise Problem("فضای سرور کافی نیست. فایل کوچک‌تر بفرستید یا از مدیر بخواهید فضا را افزایش دهد.")

def create(owner,name,lang,size):
    with s.db() as d:
        b.check(d,owner)
        count,reserved=d.execute("""SELECT count(*) FILTER(WHERE owner=?),
          coalesce(sum(size-received),0) FROM projects WHERE state='upload'""",(owner,)).fetchone()
        if count>=5:raise Problem("۵ ارسال ناتمام دارید. ابتدا یکی را ادامه دهید یا لغو کنید.")
        space(reserved+size)
        k=s.uid()
        d.execute("INSERT INTO projects(id,owner,name,lang,size,updated,state) VALUES(?,?,?,?,?,?,'upload')",
                  (k,owner,name,lang,size,s.now()))
        return k

def append(owner,key,offset,data):
    with s.db() as d:
        b.check(d,owner)
        p=get(d,owner,key)
        end=offset+len(data)
        if p['state']!='upload' or p['received']!=offset or not data or end>p['size'] or len(data)>CHUNK:
            raise Problem("موقعیت ارسال تغییر کرد. از داشبورد ادامه دهید.")
        space(len(data))
        path=s.ROOT/key
        with path.open("r+b" if offset else "wb") as f:
            f.seek(offset)
            f.write(data)
            f.truncate()
        state='pending' if end==p['size'] else 'upload'
        d.execute("UPDATE projects SET received=?,updated=?,state=? WHERE id=?",(end,s.now(),state,key))
        if state=='pending':b.event(d,'user','ارسال کامل',owner,key)
        return end

def estimate(d,p):
    left,expiry=d.execute("SELECT left_ms,expires FROM users WHERE id=?",(p['owner'],)).fetchone()
    left=left if expiry>s.now() else 0
    rest=p['total']-p['cursor']
    short=max(0,rest-left)
    minutes,base=d.execute("SELECT minutes,price FROM tariffs WHERE plan='basic'").fetchone()
    cost=(short*base+minutes*60000-1)//(minutes*60000)
    return dict(left=left,rest=rest,short=short,cost=cost,rate=base/minutes)

def enqueue(d,p):
    key=s.uid()
    length=min(PART,p['target']-p['cursor'])
    name=p['name']+' · '+stamp(p['cursor'])[:8]
    try:
        d.execute("INSERT INTO jobs(id,owner,name,lang,created,state) VALUES(?,?,?,?,?,'queued')",
                  (key,p['owner'],name,p['lang'],s.now()))
    except s.IntegrityError:
        raise Problem("یک تبدیل فعال دارید. بعد از پایان آن دوباره تلاش کنید.")
    d.execute("INSERT INTO parts VALUES(?,?,?,?)",(key,p['id'],p['cursor'],length))

def start(owner,key,cursor,left,full,cost):
    with s.db() as d:
        b.check(d,owner)
        p=get(d,owner,key)
        q=estimate(d,p)
        if (p['state']!='quote' or cursor!=p['cursor'] or left!=q['left'] or
            cost!=(q['cost'] if full else 0)):
            raise Problem("اعتبار، قیمت یا وضعیت تغییر کرد. صفحه را تازه و مبلغ را دوباره بررسی کنید.")
        length=q['rest'] if full else min(left,q['rest'])
        if length<=0:raise Problem("اعتبار تمام شده است. اشتراک بخرید یا هزینهٔ باقی‌مانده را تأیید کنید.")
        space(length*5+80000000)
        p['target']=cursor+length
        enqueue(d,p)
        if cost:
            payment=s.uid()
            d.execute("INSERT INTO payments(id,owner,plan,amount,created) VALUES(?,?,'extra',?,?)",(payment,owner,cost,s.now()))
            d.execute("UPDATE users SET left_ms=left_ms+? WHERE id=?",(q['short'],owner))
            b.event(d,'user','شارژ تکمیلی آزمایشی',owner,payment)
        d.execute("UPDATE projects SET state='active',target=?,updated=?,error=NULL WHERE id=?",
                  (p['target'],s.now(),key))
        b.event(d,'user','تأیید تبدیل',owner,key)

def complete(d,job,ms):
    part=d.execute("SELECT * FROM parts WHERE job=?",(job["id"],)).fetchone()
    if not part:return
    p=get(d,job["owner"],part["project"])
    if p['state']!='active' or part['offset']!=p['cursor']:raise Problem("وضعیت پروژه تغییر کرد.")
    d.execute("UPDATE projects SET purge_at=coalesce(purge_at,?) WHERE id=?",(s.now()+KEEP,p["id"]))
    p['cursor']+=part['length']
    state='done' if p['cursor']>=p['total'] else 'quote'
    if p['cursor']<p['target']:
        enqueue(d,p)
        state='active'
    d.execute("UPDATE projects SET state=?,cursor=?,updated=? WHERE id=?",(state,p['cursor'],s.now(),p['id']))

def fail(d,key,message):
    d.execute("UPDATE jobs SET state='failed',error=? WHERE id=?",(message,key))
    d.execute("""UPDATE projects SET state='quote',error=?,updated=?
                 WHERE id=(SELECT project FROM parts WHERE job=?)""",(message,s.now(),key))

def erase(d,key):
    for suffix in ("",".wav",".mp3"):
        (s.ROOT/(key+suffix)).unlink(missing_ok=True)
    d.execute("DELETE FROM jobs WHERE id=?",(key,))
    d.execute("DELETE FROM parts WHERE job=?",(key,))

def cleanup():
    with s.db() as d:
        now=s.now()
        d.execute("DELETE FROM oauth WHERE expires<=?",(now,))
        d.execute("DELETE FROM sessions WHERE expires<=?",(now,))
        d.execute("DELETE FROM console WHERE expires<=?",(now,))
        due=d.execute("""SELECT id FROM projects WHERE purge_at<=? OR
            (purge_at IS NULL AND state IN ('upload','quote','invalid','expired','pending') AND updated<=?)""",
            (now+60,now-TTL)).fetchall()
        for row in due:
            key=row[0]
            for part in d.execute("SELECT job FROM parts WHERE project=?",(key,)).fetchall():
                erase(d,part[0])
            (s.ROOT/key).unlink(missing_ok=True)
            d.execute("DELETE FROM projects WHERE id=?",(key,))
        for row in d.execute("""SELECT id FROM jobs WHERE state IN ('ready','failed') AND created<=?
              AND NOT EXISTS(SELECT 1 FROM parts WHERE job=jobs.id)""",(now-KEEP+60,)).fetchall():
            erase(d,row[0])
        for row in d.execute("SELECT id FROM projects WHERE state='done'"):
            (s.ROOT/row[0]).unlink(missing_ok=True)

def measure(key):
    # Count decoded samples on a continuous clock, ignoring unreliable container durations.
    cmd=[os.getenv('FFMPEG','ffmpeg'),'-nostdin','-v','error','-xerror','-protocol_whitelist','file',
        '-format_whitelist','wav,mp3,flac,ogg,mov,matroska,webm,aac','-threads','1',
        '-i',str(s.ROOT/key),'-map','0:a:0','-vn','-af','aresample=16000,asetpts=N/SR/TB',
        '-ac','1','-t',str(MAX_TIME//1000+1),'-progress','pipe:1','-f','null','-']
    try:
        out=subprocess.check_output(cmd,stderr=subprocess.DEVNULL,timeout=3600)
        # Older ffmpeg labels the microsecond field out_time_ms.
        field=b'out_time_us=' if b'out_time_us=' in out else b'out_time_ms='
        ms=round(int(out.rsplit(field,1)[1].splitlines()[0])/1000)
        if MAX_TIME<ms<=MAX_TIME+2:ms=MAX_TIME
        if not 250<=ms<=MAX_TIME:raise ValueError()
        state,error='quote',None
    except (ValueError,IndexError,subprocess.SubprocessError):
        ms,state,error=0,'invalid','صدا خوانده نشد یا بررسی بیش از حد طول کشید. فایل سالم MP3 یا WAV بین ۰٫۲۵ ثانیه و ۲۰۰ ساعت بفرستید.'
        (s.ROOT/key).unlink(missing_ok=True)
    with s.db() as d:
        d.execute("UPDATE projects SET state=?,total=?,error=?,updated=? WHERE id=?",(state,ms,error,s.now(),key))

