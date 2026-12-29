import os, subprocess, wave
from pathlib import Path

LIMIT = 1800
RATE = 16000

class Problem(Exception):
    pass

def decode(source: Path, dest: Path, start=0, length=None):
    # Restrict demuxers to standalone media. Never accept playlists.
    cmd = [os.getenv("FFMPEG","ffmpeg"), "-nostdin","-v","error","-xerror",
           "-protocol_whitelist","file","-format_whitelist","wav,mp3,flac,ogg,mov,matroska,webm,aac",
           "-threads","1",*(["-ss",str(start/1000)] if start else []),"-i",str(source),"-map","0:a:0","-vn","-t",str(length/1000 if length else LIMIT+1),
           "-ac","1","-ar",str(RATE),"-f","wav","-c:a","pcm_s16le","-y",str(dest)]
    try:
        subprocess.run(cmd,stderr=subprocess.DEVNULL,check=True,timeout=150)
        with wave.open(str(dest)) as f:
            samples=f.getnframes()
    except (subprocess.SubprocessError,wave.Error,EOFError):
        raise Problem("فایل صوتی خوانده نشد. یک فایل سالم MP3 یا WAV انتخاب کنید.")
    if samples > LIMIT*RATE or samples < (1 if length else RATE//4):
        raise Problem("مدت صدا باید بین یک‌چهارم ثانیه و ۳۰ دقیقه باشد.")
    return samples

def chunks(path):
    cmd=[os.getenv("FFMPEG","ffmpeg"),"-nostdin","-v","error","-protocol_whitelist","file",
         "-f","wav","-i",str(path),"-ar","16000","-ac","1","-f","f32le","pipe:1"]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        try:
            while block:=proc.stdout.read(RATE*4):
                yield block
            if proc.wait():
                raise Problem("خواندن صدا متوقف شد. فایل را دوباره بارگذاری کنید.")
        finally:
            if proc.poll() is None:
                proc.kill()

def segments(words, duration):
    result=[]
    current=None
    for start,end,text in words:
        start=max(0,round(start*1000))
        end=min(duration,max(start+1,round(end*1000)))
        text=text.strip()
        if not text or end<=start:
            continue
        if current and (start-current["end"]>750 or end-current["start"]>6000 or
                        len(current["text"])+len(text)>78 or current["text"].endswith((".","!","؟","?"))):
            current["end"]=min(current["end"],start)
            if current["end"]<=current["start"]:
                result.pop()
            current=None
        if not current:
            current=dict(start=start,end=end,text=text)
            result.append(current)
        else:
            current.update(end=max(end,current["end"]),text=current["text"]+" "+text)
    if not result:
        raise Problem("گفتاری تشخیص داده نشد. صدای واضح‌تری انتخاب کنید.")
    return result

def stamp(ms):
    s,m=divmod(ms,1000)
    return f"{s//3600:02}:{s//60%60:02}:{s%60:02},{m:03}"

def export(rows,fmt):
    if fmt=="txt":
        return "\n".join(r["text"] for r in rows)
    return "\n\n".join(f"{i}\n{stamp(r['start'])} --> {stamp(r['end'])}\n{r['text']}"
                       for i,r in enumerate(rows,1))+"\n"
