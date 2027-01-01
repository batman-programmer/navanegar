"""Resumable source uploads and sequential ASR parts. All durations in ms."""
import os,shutil,subprocess
import storage as s
from runtime import demo_allowed
import backoffice as b
from media import Problem, stamp

CHUNK=4*1024**2
MAX_BYTES=32*1024**3
PART=1800000
MAX_TIME=200*3600000
TTL=7*86400
KEEP=10*86400

def init(d):
    d.execute("""UPDATE projects SET purge_at=coalesce((SELECT min(j.created) FROM jobs j JOIN parts a
        ON a.job=j.id WHERE a.project=projects.id AND j.state='ready'),updated)+%s
        WHERE cursor>0 AND purge_at IS NULL""",(KEEP,))

def get(d,owner,key):
    p=d.execute("SELECT * FROM projects WHERE owner=%s AND id=%s",(owner,key)).fetchone()
    if not p:raise Problem("پروژه در دسترس نیست. از داشبورد دوباره انتخاب کنید.")
    if p["purge_at"] and p["purge_at"]<=s.now():raise Problem("مهلت نگهداری این پروژه تمام شده است.")
    return dict(p)

def space(need):
    if shutil.disk_usage(s.ROOT).free<need+512*1024**2:
        raise Problem("فضای سرور کافی نیست. فایل کوچک‌تر بفرستید یا از مدیر بخواهید فضا را افزایش دهد.")

def create(owner,name,lang,size):
    with s.db() as d:
        b.check(d,owner)
        count,reserved=d.execute("""SELECT count(*) FILTER(WHERE owner=%s),
          coalesce(sum(size-received),0) FROM projects WHERE state='upload'""",(owner,)).fetchone()
        if count>=5:raise Problem("۵ ارسال ناتمام دارید. ابتدا یکی را ادامه دهید یا لغو کنید.")
        space(reserved+size)
        k=s.uid()
        d.execute("INSERT INTO projects(id,owner,name,lang,size,updated,state) VALUES(%s,%s,%s,%s,%s,%s,'upload')",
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
        d.execute("UPDATE projects SET received=%s,updated=%s,state=%s WHERE id=%s",(end,s.now(),state,key))
        if state=='pending' and os.getenv("S3_BUCKET"):
            d.execute("INSERT INTO media_objects(name,project,bucket) VALUES(%s,%s,%s)",
                      (key,key,os.environ["S3_BUCKET"]))
        if state=='pending':b.event(d,'user','ارسال کامل',owner,key)
        return end

def estimate(d,p):
    left,expiry=d.execute("SELECT left_ms,expires FROM users WHERE id=%s",(p['owner'],)).fetchone()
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
        d.execute("INSERT INTO jobs(id,owner,name,lang,created,state) VALUES(%s,%s,%s,%s,%s,'queued')",
                  (key,p['owner'],name,p['lang'],s.now()))
    except s.IntegrityError:
        raise Problem("یک تبدیل فعال دارید. بعد از پایان آن دوباره تلاش کنید.")
    d.execute("INSERT INTO parts VALUES(%s,%s,%s,%s)",(key,p['id'],p['cursor'],length))

def start(owner,key,cursor,left,full,cost):
    if (full or cost) and not demo_allowed():
        raise Problem("پرداخت آنلاین هنوز فعال نیست. تبدیل با اعتبار فعلی را انتخاب کنید.")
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
            d.execute("INSERT INTO payments(id,owner,plan,amount,created) VALUES(%s,%s,'extra',%s,%s)",(payment,owner,cost,s.now()))
            d.execute("UPDATE users SET left_ms=left_ms+%s WHERE id=%s",(q['short'],owner))
            b.event(d,'user','شارژ تکمیلی آزمایشی',owner,payment)
        d.execute("UPDATE projects SET state='active',target=%s,updated=%s,error=NULL WHERE id=%s",
                  (p['target'],s.now(),key))
        b.event(d,'user','تأیید تبدیل',owner,key)

def complete(d,job,ms):
    part=d.execute("SELECT * FROM parts WHERE job=%s",(job["id"],)).fetchone()
    if not part:return
    p=get(d,job["owner"],part["project"])
    if p['state']!='active' or part['offset']!=p['cursor']:raise Problem("وضعیت پروژه تغییر کرد.")
    d.execute("UPDATE projects SET purge_at=coalesce(purge_at,%s) WHERE id=%s",(s.now()+KEEP,p["id"]))
    d.execute("""INSERT INTO media_objects(name,project,bucket)
                 SELECT %s,project,bucket FROM media_objects WHERE name=%s""",
              (job["id"]+".mp3",p["id"]))
    p['cursor']+=part['length']
    state='done' if p['cursor']>=p['total'] else 'quote'
    if p['cursor']<p['target']:
        enqueue(d,p)
        state='active'
    d.execute("UPDATE projects SET state=%s,cursor=%s,updated=%s WHERE id=%s",(state,p['cursor'],s.now(),p['id']))

def fail(d,key,message):
    d.execute("UPDATE jobs SET state='failed',error=%s WHERE id=%s",(message,key))
    d.execute("""UPDATE projects SET state='quote',error=%s,updated=%s
                 WHERE id=(SELECT project FROM parts WHERE job=%s)""",(message,s.now(),key))

def erase(d,key):
    for suffix in ("",".wav",".mp3"):
        (s.ROOT/(key+suffix)).unlink(missing_ok=True)
    d.execute("DELETE FROM jobs WHERE id=%s",(key,))
    d.execute("DELETE FROM parts WHERE job=%s",(key,))

def cleanup():
    with s.db() as d:
        now=s.now()
        d.execute("DELETE FROM oauth WHERE expires<=%s",(now,))
        d.execute("DELETE FROM sessions WHERE expires<=%s",(now,))
        d.execute("DELETE FROM console WHERE expires<=%s",(now,))
        due=d.execute("""SELECT id FROM projects WHERE purge_at<=%s OR
            (purge_at IS NULL AND state IN ('upload','quote','invalid','expired','pending') AND updated<=%s)""",
            (now+60,now-TTL)).fetchall()
        for row in due:
            key=row[0]
            for part in d.execute("SELECT job FROM parts WHERE project=%s",(key,)).fetchall():
                erase(d,part[0])
            (s.ROOT/key).unlink(missing_ok=True)
            d.execute("UPDATE media_objects SET retry_at=0 WHERE project=%s",(key,))
            d.execute("DELETE FROM projects WHERE id=%s",(key,))
        for row in d.execute("""SELECT id FROM jobs WHERE state IN ('ready','failed') AND created<=%s
              AND NOT EXISTS(SELECT 1 FROM parts WHERE job=jobs.id)""",(now-KEEP+60,)).fetchall():
            erase(d,row[0])
        # Recover an interrupted unlink after commit. Remote deletion is retried by the API.
        for row in d.execute("""SELECT name FROM media_objects WHERE uploaded AND name<>project
                                AND NOT evicted"""):
            (s.ROOT/row[0]).unlink(missing_ok=True)
            d.execute("UPDATE media_objects SET evicted=TRUE WHERE name=%s",(row[0],))
        for row in d.execute("""SELECT id FROM projects WHERE state='done' AND NOT EXISTS
                (SELECT 1 FROM media_objects m WHERE m.name=projects.id AND NOT m.uploaded)"""):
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
        d.execute("UPDATE projects SET state=%s,total=%s,error=%s,updated=%s WHERE id=%s",(state,ms,error,s.now(),key))
