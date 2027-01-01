"""Google web authorization code flow. No access tokens are stored."""
import base64, hashlib, os, secrets, re
from urllib.parse import urlencode
import httpx
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
import storage as s
from media import Problem

router=APIRouter()
client=os.getenv("GOOGLE_CLIENT_ID","").strip()
secret=os.getenv("GOOGLE_CLIENT_SECRET","").strip()

def enabled():
    return bool(client and secret)

def callback(req):
    host=req.state.external_host
    return ("https://" if host.endswith(".app.github.dev") else "http://")+host+"/api/google/callback"

@router.post("/api/google/start")
def start(req:Request):
    if not enabled():
        raise HTTPException(503,"ورود با گوگل هنوز فعال نشده است.")
    state=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    browser=secrets.token_urlsafe(32)
    with s.db() as d:
        d.execute("DELETE FROM oauth WHERE expires<=%s",(s.now(),))
        d.execute("INSERT INTO oauth VALUES(%s,%s,%s,%s)",(s.digest(state),s.digest(browser),verifier,s.now()+600))
    args=dict(client_id=client,redirect_uri=callback(req),response_type="code",scope="openid email",
              state=state,code_challenge=challenge,code_challenge_method="S256",prompt="select_account")
    res=JSONResponse({"url":"https://accounts.google.com/o/oauth2/v2/auth?"+urlencode(args)})
    res.set_cookie("gflow",browser,httponly=True,samesite="lax",secure=callback(req).startswith("https"),max_age=600)
    return res

def identity(code,verifier,url):
    with httpx.Client(timeout=12,follow_redirects=False) as c:
        r=c.post("https://oauth2.googleapis.com/token",data=dict(client_id=client,client_secret=secret,
            code=code,code_verifier=verifier,redirect_uri=url,grant_type="authorization_code"))
        r.raise_for_status()
        info=c.get("https://openidconnect.googleapis.com/v1/userinfo",
                   headers={"Authorization":"Bearer "+r.json()["access_token"]})
        info.raise_for_status()
        profile=info.json()
        sub=profile["sub"]
        if profile.get("email_verified") is not True or not isinstance(sub,str) or not re.fullmatch(r"[!-~]{1,255}",sub):
            raise ValueError()
        return "google-"+s.digest(sub)[:32]

@router.get("/api/google/callback")
def finish(req:Request,state:str="",code:str=""):
    result=RedirectResponse("/#login/google-error",303)
    if enabled() and state and code and len(code)<4096:
        with s.db() as d:
            row=d.execute("DELETE FROM oauth WHERE state=%s AND browser=%s AND expires>%s RETURNING verifier",
                   (s.digest(state),s.digest(req.cookies.get("gflow","")),s.now())).fetchone()
        if row:
            try:
                session=s.login(identity(code,row[0],callback(req)))
                result=RedirectResponse("/#welcome",303)
                result.set_cookie("sid",session,max_age=86400,httponly=True,samesite="lax",
                                  secure=callback(req).startswith("https"))
            except (httpx.HTTPError,ValueError,TypeError,KeyError,Problem):
                pass
    result.delete_cookie("gflow")
    return result
