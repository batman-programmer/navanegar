import os,re,asyncio,json,time
from collections import defaultdict,deque
from typing import Literal
from uuid import UUID
from fastapi import FastAPI,Request,Response,HTTPException,Depends
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,ConfigDict
import projects as p,google_login
from contextlib import asynccontextmanager
from fastapi.responses import StreamingResponse
import storage as s
import admin,backoffice as b
space=os.getenv('CODESPACE_NAME','')
cloud=space+'-8080.app.github.dev' if re.fullmatch('[a-z0-9-]+',space) else None
from media import Problem,export

from runtime import production_host, proxy_client
public_host=production_host(os.environ)
demo=public_host is None
import accounts
import object_store
store=object_store.configured(os.environ)
s.init()
with s.db(read=True) as d:
    if d.execute("SELECT 1 FROM media_objects WHERE bucket IS DISTINCT FROM %s LIMIT 1",
                 (store.bucket if store else None,)).fetchone():
        raise RuntimeError("Restore the configured S3 bucket before starting the API")
with s.db() as d:
    for row in d.execute("SELECT id FROM jobs WHERE state='upload'"):
        (s.ROOT/row[0]).unlink(missing_ok=True)
    d.execute("DELETE FROM jobs WHERE state='upload'")

@asynccontextmanager
async def lifespan(app):
    accounts.cleanup()
    p.cleanup()
    async def sweep():
        while True:
            await asyncio.sleep(45)
            try:
                await asyncio.to_thread(p.cleanup)
                await asyncio.to_thread(accounts.cleanup)
            except (OSError,*s.Errors):print("Media cleanup failed, retry scheduled")
    tasks=[asyncio.create_task(sweep())]
    if store:
        tasks.append(asyncio.create_task(object_store.maintain(store,s)))
    try:yield
    finally:
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url="/api/openapi.json" if demo else None)
app.include_router(admin.router)
app.include_router(accounts.router)
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
@app.exception_handler(RequestValidationError)
async def validation(req,exc):
    if req.url.path.startswith("/api/auth/"):return error(422,"اطلاعات فرم کامل یا معتبر نیست.")
    return await request_validation_exception_handler(req,exc)
app.include_router(google_login.router)
rates=defaultdict(deque)

def limit(key,n,window=60):
    q=rates[key]
    t=time.monotonic()
    while q and q[0]<t-window: q.popleft()
    if len(q)>=n: return False
    q.append(t)
    return True

def error(code,msg):
    return JSONResponse({"detail":msg},status_code=code)

@app.exception_handler(Problem)
async def invalid(_,exc):
    return error(409,str(exc))

async def database_unavailable(_,exc):
    return error(503,"ارتباط با پایگاه داده موقتاً قطع شده است. دوباره تلاش کنید.")

for db_error in s.Errors:
    app.add_exception_handler(db_error,database_unavailable)

@app.middleware("http")
async def protect(req:Request,next_call):
    host=req.headers.get("host")
    if public_host:
        address=proxy_client(req.headers,public_host)
        if not address:return error(403,"درخواست نامعتبر است.")
        req.scope["client"]=(address,0)
    elif not host or host not in ("localhost:8080","127.0.0.1:8080","localhost:18080","127.0.0.1:18080",cloud):
        return error(403,"فقط روی رایانه محلی باز کنید.")
    # Only the configured Codespaces HTTPS tunnel may supply the public host.
    tunnel=bool(cloud and host in ("localhost:8080","127.0.0.1:8080") and
        req.headers.get("x-forwarded-host")==cloud and req.headers.get("x-forwarded-proto")=="https")
    req.state.external_host=cloud if tunnel else host
    req.state.https=bool(public_host or tunnel or (cloud and host==cloud))
    path=req.url.path
    if path.startswith("/api/"):
        if not limit(req.client.host,900):
            return error(429,"یک دقیقه صبر کنید و دوباره تلاش کنید.")
        if req.method not in ("GET","HEAD"):
            origins={"https://"+public_host} if public_host else ({"http://"+host} if host!=cloud else set())
            if cloud:origins.add("https://"+cloud)
            if path=="/api/google/start" and not limit(("google",req.client.host),15,120):return error(429,"دو دقیقه صبر کنید.")
            if path=="/api/admin/login" and not limit("staff",12,120):return error(429,"دو دقیقه صبر کنید.")
            if tunnel and req.headers.get("sec-fetch-site")=="same-origin":
                origins.add("https://"+host)
            if req.headers.get("origin") not in origins or req.headers.get("x-nevis")!="1":
                return error(403,"از همین سایت درخواست بفرستید.")
            size=req.headers.get("content-length","")
            if not size.isdigit() or len(size)>10 or int(size)>(p.CHUNK if path.endswith("/chunk") else 2_000_000):
                return error(413,"حجم درخواست بیش از حد است.")
    res=await next_call(req)
    if public_host:res.headers["Strict-Transport-Security"]="max-age=31536000"
    res.headers.update({"X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
        "Referrer-Policy":"no-referrer","Cross-Origin-Resource-Policy":"same-origin",
        "Content-Security-Policy":"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
        "Cache-Control":"private, no-store"})
    return res

def token(req:Request): return req.cookies.get("sid","")
def user(req:Request):
    u=s.account(token(req))
    if not u: raise HTTPException(401,"دوباره وارد حساب شوید.")
    if u["phone"].startswith("google-"):raise Problem("ابتدا شماره موبایل را تأیید کنید.")
    return u["id"]

def job(key:UUID,owner=Depends(user)):
    j=s.owned(owner,str(key))
    if not j: raise HTTPException(404,"فایل پیدا نشد.")
    return j

class Model(BaseModel):
    model_config=ConfigDict(extra="forbid")
class Login(Model):
    phone:str=Field(pattern=r"^09[0-9]{9}$")
    code:str=Field(pattern=r"^[0-9]{6}$")
class Pay(Model):
    plan:Literal["basic","pro","org"]
    key:UUID
    expected:int|None=Field(default=None,ge=0,le=10**9)
    minutes:int|None=None
    offer:UUID|None=None
class Edit(Model):
    version:int=Field(ge=0,lt=2**31)
    texts:list[str]=Field(min_length=1,max_length=20000)

@app.get("/api/ready")
def ready():
    with s.db(read=True) as d:
        if not d.execute("SELECT 1 FROM tariffs WHERE plan='free'").fetchone():
            raise HTTPException(503)
    return {"ok":True,"environment":os.environ["APP_ENV"]}

@app.get("/api/me")
def me(req:Request):
    u=s.account(token(req))
    with s.db(read=True) as d:
        return {"demo":demo,"dev_sms":demo and os.getenv("DEV_MAILBOX")=="1" and not accounts.configured("sms"),"legacy":demo and os.getenv("ALLOW_LEGACY_LOGIN")=="1","google":google_login.enabled(),"user":u,"plans":b.plans(d),"quotes":{k:b.quote(d,u["id"] if u else "",k) for k in s.PLANS}}

async def login(data:Login,req:Request,response:Response):
    if not limit(("ip",req.client.host),20,120) or not limit(("phone",data.phone),5,120):
        raise HTTPException(429,"دو دقیقه دیگر تلاش کنید.")
    if os.getenv("ALLOW_LEGACY_LOGIN")!="1" or data.code!="123456":
        with s.db() as d:b.event(d,"user","ورود ناموفق کاربر")
        raise HTTPException(400,"کد آزمایشی درست نیست.")
    response.set_cookie("sid",s.login(data.phone,legacy=True),httponly=True,samesite="strict",max_age=86400,
                        secure=req.url.hostname!="127.0.0.1" or req.headers.get("origin","").startswith("https:"))
    return {"ok":True}

@app.post("/api/logout")
def logout(req:Request,response:Response):
    with s.db() as d:
        row=d.execute("DELETE FROM sessions WHERE token=%s RETURNING owner",(s.digest(token(req)),)).fetchone()
        if row:b.event(d,"user","خروج کاربر",row[0])
    response.delete_cookie("sid",secure=req.url.hostname!="127.0.0.1" or req.headers.get("origin","").startswith("https:"),httponly=True,samesite="strict")
    return {"ok":True}

def pay(data:Pay,owner=Depends(user)):
    expected=(data.expected,data.minutes,str(data.offer) if data.offer else None)
    if data.expected is None:raise Problem("لطفاً تعرفه را تازه کنید.")
    return {"ok":True,"amount":s.purchase(owner,data.plan,str(data.key),expected)}

@app.get("/api/jobs")
def jobs(owner=Depends(user)):
    with s.db(read=True) as d:
        return [dict(row) for row in d.execute("SELECT id,name,created,state,progress,duration FROM jobs WHERE owner=%s AND id NOT IN (SELECT job FROM parts) ORDER BY created DESC LIMIT 50",(owner,))]

if demo:
    app.post("/api/login")(login)
    app.post("/api/demo-pay")(pay)

class NewProject(Model):
    name:str=Field(max_length=166)
    size:int=Field(gt=0,le=p.MAX_BYTES)
    lang:Literal["fa","en-fa"]

class Confirm(Model):
    cursor:int=Field(ge=0)
    left:int=Field(ge=0)
    cost:int=Field(ge=0)
    full:bool

@app.post("/api/projects")
def create(data:NewProject,owner=Depends(user)):
    if not re.fullmatch(r"[^/\\\x00-\x1f\u202a-\u202e]{1,160}\.(mp3|wav|ogg|flac|m4a|mp4|webm|mkv|aac|mov)",data.name,re.I):
        raise Problem("نام یا نوع فایل معتبر نیست. نام کوتاه و پسوند صوتی انتخاب کنید.")
    return {"id":p.create(owner,data.name,data.lang,data.size)}

@app.put("/api/projects/{key}/chunk")
async def chunk(key:UUID,offset:int,req:Request,owner=Depends(user)):
    data=await req.body()
    return {"received":await asyncio.to_thread(p.append,owner,str(key),offset,data)}

@app.get("/api/projects")
def projects(owner=Depends(user)):
    with s.db(read=True) as d:
        return b.rows(d,"SELECT * FROM projects WHERE owner=%s ORDER BY updated DESC,rowid DESC",(owner,))

@app.get("/api/projects/{key}")
def detail(key:UUID,owner=Depends(user)):
    with s.db(read=True) as d:
        item=p.get(d,owner,str(key))
        parts=b.rows(d,"""SELECT j.id,j.state,j.progress,a.offset,a.length FROM parts a JOIN jobs j ON a.job=j.id
                  WHERE a.project=%s AND j.owner=%s AND j.state!='failed' ORDER BY a.offset""",(str(key),owner))
        return {**item,**p.estimate(d,item),"parts":parts,"demo":demo}

@app.post("/api/projects/{key}/start")
def start(key:UUID,data:Confirm,owner=Depends(user)):
    p.start(owner,str(key),**data.model_dump())
    return {"ok":True}

@app.post("/api/projects/{key}/cancel")
def cancel(key:UUID,owner=Depends(user)):
    with s.db() as d:
        item=p.get(d,owner,str(key))
        if item['state']!='upload':raise Problem('ارسال قبلاً تکمیل شده است.')
        (s.ROOT/str(key)).unlink(missing_ok=True)
        d.execute("DELETE FROM projects WHERE id=%s",(str(key),))
    return {"ok":True}

@app.get("/api/projects/{key}/download/{fmt}")
def combined(key:UUID,fmt:Literal["txt","srt"],owner=Depends(user)):
    with s.db() as d:
        item=p.get(d,owner,str(key))
        if not item['cursor']:raise Problem("هنوز بخشی آماده نیست.")
        ids=b.rows(d,"SELECT a.job,a.offset FROM parts a JOIN jobs j ON a.job=j.id WHERE project=%s AND j.owner=%s AND state='ready' ORDER BY a.offset",(str(key),owner))
    def stream():
        i=0
        for part in ids:
            for r in json.loads(s.owned(owner,part['job'])['rows_json']):
                i+=1
                t=part['offset']
                if fmt=='srt':yield f"{i}\n{p.stamp(t+r['start'])} --> {p.stamp(t+r['end'])}\n"
                yield r['text']+('\n\n' if fmt=='srt' else '\n')
    return StreamingResponse(stream(),media_type="text/plain",headers={"Content-Disposition":f'attachment; filename="navanegar.{fmt}"'})

@app.get("/api/jobs/{key}")
def status(j=Depends(job)):
    rows=j.pop("rows_json")
    return {**j,"rows":json.loads(rows) if rows else []}

@app.put("/api/jobs/{key}")
def save(data:Edit,j=Depends(job)):
    if any(len(t)>1000 for t in data.texts): raise Problem("هر بخش حداکثر ۱۰۰۰ نویسه دارد.")
    s.edit(j["owner"],j["id"],data.version,data.texts)
    return {"version":data.version+1}

@app.get("/api/jobs/{key}/audio")
def audio(req:Request,j=Depends(job)):
    if j["state"]!="ready": raise HTTPException(404)
    mp3=s.ROOT/(j["id"]+".mp3")
    if store:
        try:
            stream=mp3.open("rb")
        except FileNotFoundError:
            stream=None
        if stream is not None:
            return object_store.local_play(stream,req.headers.get("range"))
        with s.db(read=True) as d:
            remote=d.execute("SELECT uploaded FROM media_objects WHERE name=%s AND bucket=%s",
                             (mp3.name,store.bucket)).fetchone()
        if remote and remote[0]:
            return object_store.play(store,mp3.name,req.headers.get("range"))
        if remote or not mp3.with_suffix(".wav").exists():
            raise HTTPException(503)
    if mp3.exists():return FileResponse(mp3,media_type="audio/mpeg")
    return FileResponse(s.ROOT/(j["id"]+".wav"),media_type="audio/wav")

@app.get("/api/jobs/{key}/download/{fmt}")
def download(fmt:Literal["txt","srt"],j=Depends(job)):
    if j["state"]!="ready": raise HTTPException(404)
    return Response(export(json.loads(j["rows_json"]),fmt),media_type="text/plain",
        headers={"Content-Disposition":f'attachment; filename="nevis.{fmt}"'})

if os.path.isdir("/static"):
    app.mount("/",StaticFiles(directory="/static",html=True))
