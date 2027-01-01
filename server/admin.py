import sys
import storage as s
import backoffice as b

if __name__=="__main__":
    role=sys.argv[1] if len(sys.argv)>1 else "owner"
    if role not in ("owner","viewer"):raise SystemExit("owner | viewer")
    print("NAVANEGAR",role,"/ 120s")
    print(b.issue(role))
    raise SystemExit

from fastapi import APIRouter,Depends,HTTPException,Request,Response,Query
from typing import Literal
from pydantic import BaseModel,Field,ConfigDict
from uuid import UUID
from media import Problem

router=APIRouter(prefix="/api/admin")
Plan=Literal["basic","pro","org"]
class Input(BaseModel):
    model_config=ConfigDict(extra="forbid")
class Login(Input):
    role:Literal["owner","viewer"]
    password:str=Field(min_length=12,max_length=128)
    code:str=Field(pattern="^[0-9a-f]{16}$")
class Change(Input):
    action:Literal["block","unblock","logout","minutes","days","plan"]
    value:int|Literal["free","basic","pro","org"]=0
class Tariff(Input):
    price:int=Field(gt=0,le=10**9)
    minutes:int=Field(gt=0,le=100000)
class Offer(Input):
    title:str=Field(min_length=1,max_length=60)
    personal:bool
    users:list[UUID]=Field(max_length=500)
    plan:Literal["all","basic","pro","org"]
    kind:Literal["percent","fixed"]
    value:int=Field(gt=0,le=10**9)
    starts:int=Field(ge=0,le=4102444800)
    ends:int=Field(gt=0,le=4102444800)
    cap:int=Field(ge=0,le=10**7)
    per_user:int=Field(ge=0,le=100000)
class Toggle(Input):
    enabled:bool

def session(req):
    return s.digest(req.cookies.get("nv_staff",""))
def staff(req:Request):
    with s.db() as d:
        r=d.execute("SELECT role FROM console WHERE token=%s AND expires>%s",(session(req),s.now())).fetchone()
        if not r:raise HTTPException(401,"ورود مدیر لازم است.")
        return r[0]
def owner(role=Depends(staff)):
    if role!="owner":raise HTTPException(403,"نقش گزارش‌خوان فقط دسترسی مشاهده دارد.")
    return role

@router.post("/login")
def login(data:Login,req:Request,response:Response):
    token=b.authenticate(data.role,data.password,data.code)
    if not token:raise HTTPException(403,"رمز یا کد صحیح نیست یا مهلت ورود تمام شده است.")
    response.set_cookie("nv_staff",token,httponly=True,samesite="strict",path="/api/admin",
                        secure=req.headers.get("origin","").startswith("https://"),max_age=3600)
    return {"ok":True}

@router.post("/logout")
def logout(req:Request,response:Response,role=Depends(staff)):
    with s.db() as d:
        d.execute("DELETE FROM console WHERE token=%s",(session(req),))
        b.event(d,role,"خروج مدیر")
    response.delete_cookie("nv_staff",path="/api/admin")
    return {"ok":True}

@router.get("/data")
def data(page:Literal["users","jobs","sales","logs","offers"],days:int=Query(30,ge=1,le=365),
         q:str=Query("",max_length=80),status:str=Query("",max_length=24),
         offset:int=Query(0,ge=0,le=10000000),role=Depends(staff)):
    with s.db(read=True) as d:
        report=b.report(d,days)
        args=dict(start=report["start"],now=report["now"],status=status,q="%"+q.strip()+"%",offset=offset)
        rows=b.rows(d,b.QUERIES[page]+" LIMIT 51 OFFSET %(offset)s",args)
        if role=="viewer":
            for row in rows:
                if row.get("phone"):row["phone"]=row["phone"][:4]+"••••"+row["phone"][-3:]
                if row.get("phones"):row["phones"]=str(len(row["phones"].split(",")))+" نفر"
        return dict(**report,role=role,items=rows[:50],more=len(rows)>50)

@router.post("/users/{key}")
def change(key:UUID,data:Change,role=Depends(owner)):
    with s.db() as d:b.manage(d,role,str(key),data.action,data.value)
    return {"ok":True}

@router.post("/plans/{plan}")
def update(plan:Plan,data:Tariff,role=Depends(owner)):
    with s.db() as d:
        _,m,p=b.plans(d)[plan]
        d.execute("UPDATE tariffs SET minutes=%s,price=%s WHERE plan=%s",(data.minutes,data.price,plan))
        b.event(d,role,"ویرایش تعرفه",info=f"{plan} · {m}/{p} → {data.minutes}/{data.price}")
    return {"ok":True}

@router.post("/offers")
def create(data:Offer,role=Depends(owner)):
    with s.db() as d:return {"id":b.create(d,role,data)}

@router.post("/offers/{key}")
def toggle(key:UUID,data:Toggle,role=Depends(owner)):
    with s.db() as d:
        if not d.execute("UPDATE offers SET enabled=%s WHERE id=%s",(int(data.enabled),str(key))).rowcount:
            raise Problem("تخفیف پیدا نشد.")
        b.event(d,role,"فعال‌سازی تخفیف" if data.enabled else "توقف تخفیف",info=str(key))
    return {"ok":True}
