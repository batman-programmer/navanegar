import signal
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
                d.execute("UPDATE jobs SET progress=? WHERE id=?",(percent,key))
            last=percent
    signal.alarm(900)
    try:
        samples=decode(source,audio)
        ms=max(1,round(samples/16))
        with s.db() as d:
            if d.execute("SELECT left_ms FROM users WHERE id=?",(job["owner"],)).fetchone()[0]<ms:
                raise Problem("اعتبار کافی نیست. فایل کوتاه‌تری انتخاب کنید یا اشتراک بخرید.")
        rows=transcribe(audio,samples,job["lang"],update)
        s.finish(job,ms,rows)
    except Exception as e:
        audio.unlink(missing_ok=True)
        message=str(e) if isinstance(e,Problem) else "تبدیل انجام نشد. مدل و وضعیت پردازشگر را بررسی کنید."
        with s.db() as d:
            d.execute("UPDATE jobs SET state='failed',error=? WHERE id=?",(message,key))
    finally:
        signal.alarm(0)
        source.unlink(missing_ok=True)

if __name__=="__main__":
    s.init()
    # Single worker service. A restart terminates the previous lease.
    with s.db() as d:
        for row in d.execute("SELECT id FROM jobs WHERE state='running'"):
            for suffix in ("",".wav"):
                (s.ROOT/(row[0]+suffix)).unlink(missing_ok=True)
        d.execute("UPDATE jobs SET state='failed',error='پردازش متوقف شد. دوباره تلاش کنید.' WHERE state='running'")
    while True:
        job=s.claim()
        if job: run(job)
        else: s.time.sleep(.6)
