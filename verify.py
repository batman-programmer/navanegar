"""Run against the local Compose deployment with a non-sensitive Persian clip."""
import json,re,secrets,sys,time
from pathlib import Path
from urllib.request import build_opener,HTTPCookieProcessor,Request
from urllib.error import HTTPError
from urllib.parse import quote

base="http://127.0.0.1:8080"
def session():
    client=build_opener(HTTPCookieProcessor())
    def request(path,body=None,method=None,**headers):
        if isinstance(body,dict):
            body=json.dumps(body).encode()
            headers["Content-Type"]="application/json"
        req=Request(base+"/api/"+path,body,{"Origin":base,"X-Nevis":"1",**headers},method=method)
        with client.open(req,timeout=185) as res:
            data=res.read()
            if res.headers.get_content_type()=="application/json": return json.loads(data)
            return data
    if not request("me").get("dev_sms"):raise RuntimeError("Private simulated SMS required for test accounts")
    ticket=request("auth/start",{"purpose":"register","phone":"09000"+str(secrets.randbelow(1000000)).zfill(6)})
    password="Qa!7"+secrets.token_hex(14)
    request("auth/finish",dict(ticket=ticket["ticket"],code=ticket["preview"]["sms"],first="Audio",last="Tester",password=password,confirm=password))
    return request

if __name__=="__main__":
    clip=Path(sys.argv[1])
    assert 0<clip.stat().st_size<=100*1024**2
    a,b=session(),session()
    path="projects/"+a("projects",dict(name=clip.name,size=clip.stat().st_size,lang="fa"))["id"]
    with clip.open("rb") as f:
        offset=0
        while chunk:=f.read(4194304):
            offset=a(path+"/chunk?offset="+str(offset),chunk,"PUT")["received"]
    for _ in range(1000):
        q=a(path)
        if q["state"]=="quote":break
        if q["error"]:raise RuntimeError(q["error"])
        time.sleep(1)
    else:raise TimeoutError
    a(path+"/start",dict(cursor=0,left=600000,full=False,cost=0))
    project=path
    path="jobs/"+a(project)["parts"][0]["id"]
    for _ in range(1000):
        job=a(path)
        print(job["state"],job["progress"],flush=True)
        if job["state"]=="ready":break
        if job["state"]=="failed":raise RuntimeError(job["error"])
        time.sleep(1)
    else:raise TimeoutError
    for suffix in ("","/audio","/download/txt","/download/srt"):
        try:b(path+suffix)
        except HTTPError as e:assert e.code==404
        else:raise AssertionError("owner isolation failed")

    assert len(a(path+"/audio",Range="bytes=0-11"))==12
    assert re.search("[آ-ی]",a(path+"/download/txt").decode())
    assert all(0<=r["start"]<r["end"]<=job["duration"] for r in job["rows"])
    texts=[r["text"] for r in job["rows"]]
    texts[0]+=" ویرایش"
    a(path,{"version":job["version"],"texts":texts},"PUT")
    for fmt in ("txt","srt"):
        result=a(path+"/download/"+fmt).decode()
        assert "ویرایش" in result and "ویرایش" in a(project+"/download/"+fmt).decode()
        if fmt=="srt":assert " --> " in result
    assert a("me")["user"]["left_ms"]==600000-job["duration"]
    for req in (a,b):req("logout",{})
    print("PASS")
