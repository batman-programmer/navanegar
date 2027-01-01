import signal,projects,subprocess
import storage as s
from media import decode,Problem
from engine import transcribe

def run(job):
    key=job["id"]
    source=s.ROOT/key
    audio=s.ROOT/(key+".wav")
    last=0
    def update(percent):
        nonlocal last
        if percent>last:
            with s.db() as d:
                d.execute("UPDATE jobs SET progress=%s WHERE id=%s",(percent,key))
            last=percent
    signal.alarm(900)
    try:
        with s.db() as d:
            part=d.execute("SELECT * FROM parts WHERE job=%s",(key,)).fetchone()
            if part:
                projects.b.check(d,job['owner'])
        if part:
            projects.space(80000000)
            samples=decode(s.ROOT/part['project'],audio,part['offset'],part['length'])
            if samples<16*(part['length']-500):
                raise Problem("بخش صدا ناقص است. فایل را به MP3 تبدیل و دوباره ارسال کنید.")
        else:samples=decode(source,audio)
        ms=max(1,round(samples/16))
        with s.db() as d:
            if d.execute("SELECT left_ms FROM users WHERE id=%s",(job["owner"],)).fetchone()[0]<ms:
                raise Problem("اعتبار کافی نیست. فایل کوتاه‌تری انتخاب کنید یا اشتراک بخرید.")
        try:
            rows=transcribe(audio,samples,job["lang"],update)
        except Problem as e:
            if not part or not str(e).startswith("گفتار"):raise
            with s.db() as d:
                if projects.get(d,job["owner"],part["project"])["total"]<=projects.PART:raise
            rows=[]
        if part:
            subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-i',str(audio),
                            '-b:a','32k','-y',str(s.ROOT/(key+'.mp3'))],check=True,timeout=120)
            audio.unlink()
        s.finish(job,ms,rows)
    except Exception as e:
        audio.unlink(missing_ok=True)
        message=str(e) if isinstance(e,Problem) else "تبدیل انجام نشد. مدل و وضعیت پردازشگر را بررسی کنید."
        with s.db() as d:
            (s.ROOT/(key+'.mp3')).unlink(missing_ok=True)
            if d.execute("SELECT 1 FROM jobs WHERE id=%s",(key,)).fetchone():projects.fail(d,key,message+" اعتبار این بخش کسر نشد.")
    finally:
        signal.alarm(0)
        source.unlink(missing_ok=True)

if __name__=="__main__":
    s.init()
    # Single worker service. A restart terminates the previous lease.
    with s.db() as d:
        for row in d.execute("SELECT id FROM jobs WHERE state='running'"):
            for suffix in ("",".wav",".mp3"):
                (s.ROOT/(row[0]+suffix)).unlink(missing_ok=True)
            projects.fail(d,row[0],"پردازش متوقف شد. ادامه را بزنید. اعتبار این بخش کسر نشد.")
        d.execute("UPDATE projects SET state='pending' WHERE state='scanning'")
    s.Path("/tmp/worker.ready").touch()
    last_clean=0
    scan=True
    while True:
        if s.now()-last_clean>=60:
            projects.cleanup()
            last_clean=s.now()
        job=None if scan else s.claim()
        if not job:
            with s.db() as d:
                row=d.execute("SELECT id FROM projects WHERE state='pending' ORDER BY updated LIMIT 1").fetchone()
                if row:d.execute("UPDATE projects SET state='scanning' WHERE id=%s",(row[0],))
            if row:
                projects.measure(row[0])
                scan=False
                continue
            job=s.claim()
        if job:
            run(job)
            scan=True
        else:s.time.sleep(.6)
