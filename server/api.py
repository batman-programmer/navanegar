import os,re,asyncio,json,time
from collections import defaultdict,deque
from typing import Literal
from uuid import UUID
from fastapi import FastAPI,Request,Response,HTTPException,Depends
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,ConfigDict
import storage as s
import admin,backoffice as b
space=os.getenv('CODESPACE_NAME','')
cloud=space+'-8080.app.github.dev' if re.fullmatch('[a-z0-9-]+',space) else None
from media import Problem,export

if os.getenv("APP_ENV")!="development":
    raise RuntimeError("Demo disabled outside development")
s.init()
with s.db() as d:
    for row in d.execute("SELECT id FROM jobs WHERE state='upload'"):
        (s.ROOT/row[0]).unlink(missing_ok=True)
    d.execute("DELETE FROM jobs WHERE state='upload'")

app=FastAPI(docs_url=None,redoc_url=None,openapi_url="/api/openapi.json")
app.include_router(admin.router)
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

@app.middleware("http")
async def protect(req:Request,next_call):
    host=req.headers.get("host")
    if not host or host not in ("localhost:8080","127.0.0.1:8080",cloud):
        return error(403,"فقط روی رایانه محلی باز کنید.")
    path=req.url.path
    if path.startswith("/api/"):
        if not limit(req.client.host,240):
            return error(429,"یک دقیقه صبر کنید و دوباره تلاش کنید.")
        if req.method not in ("GET","HEAD"):
            origins={"http://"+host} if host!=cloud else set()
            if cloud:origins.add("https://"+cloud)
            if path=="/api/admin/login" and not limit("staff",12,120):return error(429,"دو دقیقه صبر کنید.")
            if req.headers.get("origin") not in origins or req.headers.get("x-nevis")!="1":
                return error(403,"از همین سایت درخواست بفرستید.")
            size=req.headers.get("content-length","")
            if not size.isdigit() or len(size)>10 or int(size)>(s.MAX if path=="/api/jobs" else 2_000_000):
                return error(413,"حجم درخواست بیش از حد است.")
    res=await next_call(req)
    res.headers.update({"X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
        "Referrer-Policy":"no-referrer","Cross-Origin-Resource-Policy":"same-origin",
        "Content-Security-Policy":"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
        "Cache-Control":"private, no-store"})
    return res

def token(req:Request): return req.cookies.get("sid","")
def user(req:Request):
    u=s.account(token(req))
    if not u: raise HTTPException(401,"دوباره وارد حساب شوید.")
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

@app.get("/api/me")
def me(req:Request):
    u=s.account(token(req))
    with s.db() as d:
        return {"user":u,"plans":b.plans(d),"quotes":{k:b.quote(d,u["id"] if u else "",k) for k in s.PLANS}}

@app.post("/api/login")
async def login(data:Login,req:Request,response:Response):
    if not limit(("ip",req.client.host),20,120) or not limit(("phone",data.phone),5,120):
        raise HTTPException(429,"دو دقیقه دیگر تلاش کنید.")
    if data.code!="123456":
        with s.db() as d:b.event(d,"user","ورود ناموفق کاربر")
        raise HTTPException(400,"کد آزمایشی درست نیست.")
    response.set_cookie("sid",s.login(data.phone),httponly=True,samesite="strict",max_age=86400,
                        secure=req.url.hostname!="127.0.0.1" or req.headers.get("origin","").startswith("https:"))
    return {"ok":True}

@app.post("/api/logout")
def logout(req:Request,response:Response):
    with s.db() as d:
        row=d.execute("DELETE FROM sessions WHERE token=? RETURNING owner",(s.digest(token(req)),)).fetchone()
        if row:b.event(d,"user","خروج کاربر",row[0])
    response.delete_cookie("sid",secure=req.url.hostname!="127.0.0.1" or req.headers.get("origin","").startswith("https:"),httponly=True,samesite="strict")
    return {"ok":True}

@app.post("/api/demo-pay")
def pay(data:Pay,owner=Depends(user)):
    expected=(data.expected,data.minutes,str(data.offer) if data.offer else None)
    if data.expected is None:raise Problem("لطفاً تعرفه را تازه کنید.")
    return {"ok":True,"amount":s.purchase(owner,data.plan,str(data.key),expected)}

@app.get("/api/jobs")
def jobs(owner=Depends(user)):
    with s.db() as d:
        return [dict(row) for row in d.execute("SELECT id,name,created,state,progress,duration FROM jobs WHERE owner=? ORDER BY created DESC LIMIT 50",(owner,))]

@app.post("/api/jobs")
async def upload(req:Request,lang:Literal["fa","en-fa"]="fa",owner=Depends(user)):
    from urllib.parse import unquote
    name=unquote(req.headers.get("x-name",""))
    if not re.fullmatch(r"[^/\\\x00-\x1f\u202a-\u202e]{1,160}\.(mp3|wav|ogg|flac|m4a|mp4|webm|mkv|aac|mov)",name,re.I):
        raise Problem("نام یا پسوند معتبر نیست. فایل MP3 یا WAV انتخاب کنید.")
    key=s.reserve(owner,name,lang)
    path=s.ROOT/key
    total=0
    try:
        async with asyncio.timeout(180):
            with path.open("xb") as f:
                async for block in req.stream():
                    total+=len(block)
                    if total>s.MAX: raise Problem("حداکثر حجم ۱۰۰ مگابایت است.")
                    f.write(block)
        if not total: raise Problem("فایل خالی است.")
        with s.db() as d:
            b.check(d,owner)
            d.execute("UPDATE jobs SET state='queued' WHERE id=?",(key,))
            b.event(d,"user","ارسال فایل",owner,key)
    except BaseException:
        path.unlink(missing_ok=True)
        with s.db() as d: d.execute("DELETE FROM jobs WHERE id=? AND state='upload'",(key,))
        raise
    return {"id":key}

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
def audio(j=Depends(job)):
    if j["state"]!="ready": raise HTTPException(404)
    return FileResponse(s.ROOT/(j["id"]+".wav"),media_type="audio/wav")

@app.get("/api/jobs/{key}/download/{fmt}")
def download(fmt:Literal["txt","srt"],j=Depends(job)):
    if j["state"]!="ready": raise HTTPException(404)
    return Response(export(json.loads(j["rows_json"]),fmt),media_type="text/plain",
        headers={"Content-Disposition":f'attachment; filename="nevis.{fmt}"'})

if os.path.isdir("/static"):
    app.mount("/",StaticFiles(directory="/static",html=True))
