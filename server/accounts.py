import hashlib,hmac,os,re,secrets,smtplib,ssl,threading,unicodedata
from email.message import EmailMessage
from typing import Literal
import httpx
from fastapi import APIRouter,Request,Response,HTTPException,BackgroundTasks
from pydantic import BaseModel,ConfigDict
import storage as s,backoffice as b
from media import Problem

router=APIRouter(prefix="/api/auth")
key=secrets.token_bytes(32)
slots=threading.Semaphore(2)
phone_pattern=r"09[0-9]{9}"
email_pattern=r"[a-z0-9_+%-]+(?:\.[a-z0-9_+%-]+)*@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"

def init():
    if s.POSTGRES:return
    with s.db() as d:
        d.executescript("""
        CREATE TABLE IF NOT EXISTS challenges(id TEXT PRIMARY KEY,purpose TEXT,owner TEXT,target TEXT,proof TEXT,expires INTEGER,tries INTEGER);
        """)

def cleanup():
    with s.db() as d:
        d.execute("DELETE FROM challenges WHERE expires<=?",(s.now(),))
    for f in mailbox.glob("nav-otp-*"):
        if f.exists() and f.stat().st_mtime<=s.now()-120:f.unlink(missing_ok=True)

from pathlib import Path
import tempfile
mailbox=Path(tempfile.gettempdir())

def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    with slots:
        value=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**17,r=8,p=1,maxmem=160*1024**2)
    return salt+":"+value.hex()

def policy(password,confirm,*fields):
    if password!=confirm:raise Problem("تکرار رمز با رمز عبور یکسان نیست.")
    if not (12<=len(password)<=128 and not any(c.isspace() or not c.isprintable() for c in password)
            and all(re.search(x,password) for x in ("[A-Z]","[a-z]",r"\d",r"[!-/:-@\[-\x60{-~]"))):
        raise Problem("۱۲ تا ۱۲۸ نویسه، حرف بزرگ و کوچک انگلیسی، عدد و نشانه مثل ! لازم است. فاصله نگذارید.")
    normal=lambda v: "".join(str(unicodedata.decimal(c,c)) for c in v.casefold() if c.isalnum())
    if any(normal(x) in normal(password) for x in (*fields,"password","qwerty","123456","navanegar","rivermint7lemon") if len(normal(x))>=3):
        raise Problem("نام، شماره، بخش اول ایمیل و عبارت‌های رایج مثل password یا ۱۲۳۴۵۶ را حذف کنید.")

def session(d,owner,req,res):
    b.check(d,owner)
    raw=secrets.token_urlsafe(32)
    d.execute("DELETE FROM sessions WHERE expires<=? OR token=?",(s.now(),s.digest(req.cookies.get("sid",""))))
    d.execute("INSERT INTO sessions VALUES(?,?,?)",(s.digest(raw),owner,s.now()+86400))
    b.event(d,"user","ورود با رمز",owner)
    res.set_cookie("sid",raw,httponly=True,samesite="strict",max_age=86400,secure=req.headers.get("origin","").startswith("https:"))

class Input(BaseModel):
    model_config=ConfigDict(extra="forbid",str_max_length=254)

class Login(Input):
    identifier:str
    password:str

class Start(Input):
    purpose:Literal["register","recover","google"]
    phone:str=""
    email:str=""
    channel:Literal["sms","email"]="sms"

class Finish(Input):
    ticket:str
    code:str
    mailcode:str=""
    first:str=""
    last:str=""
    password:str=""
    confirm:str=""

def google_owner(req):
    u=s.account(req.cookies.get("sid",""))
    if not u or not u["phone"].startswith("google-"):raise Problem("دوباره با گوگل وارد شوید.")
    return u["id"]

def limit(req,target,n):
    from api import limit as allow
    if not allow(("account",req.client.host),30,120) or not allow(("attempt",s.digest(target)),n,120):
        raise HTTPException(429,"درخواست زیاد است. دو دقیقه دیگر تلاش کنید.")

@router.post("/login")
def login(data:Login,req:Request,res:Response):
    name=data.identifier.strip().lower()
    limit(req,"login"+name,5)
    with s.db() as d:
        row=d.execute("SELECT c.owner,c.password FROM credentials c JOIN users u ON u.id=c.owner WHERE (u.phone=? OR c.email=?) AND c.password IS NOT NULL",(name,name)).fetchone()
    value=password_hash(data.password,row[1].split(":")[0] if row else None)
    if not row or not hmac.compare_digest(value,row[1]):raise Problem("شماره، ایمیل یا رمز عبور درست نیست.")
    with s.db() as d:
        if not d.execute("SELECT 1 FROM credentials WHERE owner=? AND password=?",tuple(row)).fetchone():raise Problem("دوباره وارد شوید.")
        session(d,row[0],req,res)
    return {"ok":True}

def configured(channel):
    fields=("SMTP_HOST","SMTP_FROM") if channel=="email" else ("KAVENEGAR_KEY","KAVENEGAR_TEMPLATE")
    return all(os.getenv(k) for k in fields)

def deliver(channel,target,code,ticket):
    if not configured(channel):
        if os.getenv("APP_ENV")=="development" and os.getenv("DEV_MAILBOX")=="1":
            with (mailbox/("nav-otp-"+ticket+"-"+channel)).open("x") as f:
                os.fchmod(f.fileno(),0o600)
                f.write(code+"\n")
        return
    if channel=="sms":
        url="https://api.kavenegar.com/v1/"+os.environ["KAVENEGAR_KEY"]+"/verify/lookup.json"
        r=httpx.post(url,data=dict(receptor=target,token=code,template=os.environ["KAVENEGAR_TEMPLATE"]),timeout=8)
        r.raise_for_status()
        if r.json()["return"]["status"]!=200:raise ValueError()
    else:
        msg=EmailMessage()
        msg["Subject"]="کد تأیید نوانگار"
        msg["From"]=os.environ["SMTP_FROM"]
        msg["To"]=target
        msg.set_content(f"کد تأیید شما {code} است. اعتبار ۲ دقیقه. کد را در اختیار دیگران نگذارید.")
        with smtplib.SMTP_SSL(os.environ["SMTP_HOST"],int(os.getenv("SMTP_PORT","465")),context=ssl.create_default_context(),timeout=10) as smtp:
            if os.getenv("SMTP_USER"):smtp.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
            smtp.send_message(msg)

def send(ticket,items):
    try:
        for item in items:deliver(*item,ticket)
    except Exception:
        with s.db() as d:
            d.execute("DELETE FROM challenges WHERE id=?",(ticket,))
            b.event(d,"system","خطا در ارسال کد تأیید")

def proof(ticket,code,mailcode):
    return hmac.digest(key,(ticket+"|"+code+"|"+mailcode).encode(),"sha256")

@router.post("/start")
def start(data:Start,req:Request,bg:BackgroundTasks):
    phone=data.phone.strip()
    email=data.email.strip().lower()
    recover=data.purpose=="recover"
    if data.channel=="email" and not recover:raise Problem("شماره موبایل را تأیید کنید.")
    if data.channel=="sms" and not re.fullmatch(phone_pattern,phone):raise Problem("شماره موبایل ۱۱ رقمی و با ۰۹ شروع شود.")
    if (email or data.channel=="email") and not re.fullmatch(email_pattern,email):raise Problem("ایمیل را درست وارد کنید یا در ثبت‌نام خالی بگذارید.")
    if recover:
        if data.channel=="email":phone=""
        else:email=""
    if data.purpose=="google":email=""
    owner=google_owner(req) if data.purpose=="google" else ""
    target=phone or email
    limit(req,"send"+target,3)
    if email and phone:limit(req,"send"+email,3)
    ticket=secrets.token_hex(16)
    code=f"{secrets.randbelow(1000000):06}"
    mailcode=f"{secrets.randbelow(1000000):06}" if phone and email else ""
    items=[(data.channel,target,code)]
    if mailcode:items.append(("email",email,mailcode))
    missing=[ch for ch,_,_ in items if not configured(ch)]
    if missing and not (os.getenv("DEV_MAILBOX")=="1" and os.getenv("APP_ENV")=="development"):
        raise Problem("ارسال کد فعلاً در دسترس نیست. با پشتیبانی تماس بگیرید.")
    with s.db() as d:
        if recover:
            row=d.execute("SELECT c.owner FROM credentials c JOIN users u ON u.id=c.owner WHERE (u.phone=? OR c.email=?) AND c.password IS NOT NULL",(phone,email)).fetchone()
            owner=row[0] if row else ""
        elif d.execute("SELECT 1 FROM users WHERE phone=? UNION SELECT 1 FROM credentials WHERE email=?",(phone,email)).fetchone():
            raise Problem("شماره یا ایمیل قبلاً استفاده شده است. وارد شوید یا رمز را بازیابی کنید.")
        if owner or not recover:
            d.execute("DELETE FROM challenges WHERE expires<=? OR (purpose=? AND target=?)",(s.now(),data.purpose,phone+"|"+email))
            d.execute("INSERT INTO challenges VALUES(?,?,?,?,?,?,5)",(ticket,data.purpose,owner,phone+"|"+email,proof(ticket,code,mailcode),s.now()+120))
            bg.add_task(send,ticket,items)
    return dict(ticket=ticket,dev=missing,preview={ch:v for ch,_,v in items if ch in missing and not recover})

@router.post("/finish")
def finish(data:Finish,req:Request,res:Response):
    limit(req,"verify"+data.ticket,10)
    with s.db() as d:
        row=d.execute("SELECT * FROM challenges WHERE id=? AND expires>? AND tries>0",(data.ticket,s.now())).fetchone()
        valid=row and hmac.compare_digest(row["proof"],proof(data.ticket,data.code,data.mailcode))
        if row and not valid:d.execute("UPDATE challenges SET tries=tries-1 WHERE id=?",(data.ticket,))
    if not valid:raise Problem("کد نادرست یا منقضی است. پس از ۵ تلاش یا ۲ دقیقه کد جدید بگیرید.")
    owner=row["owner"]
    phone,email=row["target"].split("|")
    purpose=row["purpose"]
    if purpose=="google":
        if owner!=google_owner(req):raise Problem("دوباره با گوگل وارد شوید.")
    else:
        if purpose=="register":
            first,last=data.first.strip(),data.last.strip()
            if any(not 2<=len(x)<=60 or not all(c.isalpha() or c in " -‌'" for c in x) or sum(c.isalpha() for c in x)<2 for x in (first,last)):
                raise Problem("نام و نام خانوادگی را با حروف وارد کنید.")
            owner=s.uid()
        else:
            with s.db() as d:
                first,last,phone,email=d.execute("SELECT first,last,phone,coalesce(email,'') FROM credentials JOIN users ON owner=id WHERE owner=?",(owner,)).fetchone()
        policy(data.password,data.confirm,first,last,phone,email.split("@")[0])
        hashed=password_hash(data.password)
    try:
        with s.db() as d:
            if not d.execute("DELETE FROM challenges WHERE id=? AND expires>? AND tries>0",(data.ticket,s.now())).rowcount:raise Problem("کد جدید بگیرید.")
            if purpose=="recover":
                d.execute("UPDATE credentials SET password=? WHERE owner=?",(hashed,owner))
                d.execute("DELETE FROM sessions WHERE owner=?",(owner,))
                d.execute("DELETE FROM challenges WHERE owner=?",(owner,))
                b.event(d,"user","بازیابی رمز عبور",owner)
            elif purpose=="google":
                d.execute("INSERT INTO credentials(owner,subject) SELECT id,phone FROM users WHERE id=? AND phone LIKE 'google-%'",(owner,))
                d.execute("UPDATE users SET phone=? WHERE id=?",(phone,owner))
                b.event(d,"user","تکمیل شماره گوگل",owner)
            else:
                d.execute("INSERT INTO users(id,phone,plan,left_ms,expires) VALUES(?,?,'free',600000,?)",(owner,phone,s.now()+s.MONTH))
                d.execute("INSERT INTO credentials VALUES(?,?,?,?,?,NULL)",(owner,first,last,email or None,hashed))
                session(d,owner,req,res)
    except s.IntegrityError:raise Problem("این شماره یا ایمیل قبلاً ثبت شده است.")
    return {"ok":True}
