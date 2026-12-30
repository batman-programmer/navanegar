import unittest,tempfile,os
from fastapi.testclient import TestClient
tmp=tempfile.TemporaryDirectory()
os.environ["DATA"]=tmp.name
import api
from storage import db,uid,MAX

url="http://127.0.0.1:8080"
def client():
    return TestClient(api.app,base_url=url,headers={"Origin":url,"X-Nevis":"1"})

class TestAPI(unittest.TestCase):
    def test_flow(self):
        a,b=client(),client()
        for c,phone in ((a,"09121111111"),(b,"09121111112")):
            self.assertEqual(c.post("/api/login",json={"phone":phone,"code":"123456"}).status_code,200)
            self.assertTrue(c.get("/api/me").json()["user"])
        self.assertEqual(a.get("/").status_code,200)
        self.assertEqual(a.post("/api/logout",json={},headers={"Origin":"https://example.org"}).status_code,403)
        data=dict(name="a.mp3",size=5,lang="fa")
        self.assertEqual(a.post("/api/projects",json={**data,"name":"x.exe"}).status_code,409)
        key=a.post("/api/projects",json=data).json()["id"]
        path="/api/projects/"+key
        self.assertEqual(b.put(path+"/chunk?offset=0",content=b"aa").status_code,409)
        self.assertEqual(a.put(path+"/chunk?offset=0",content=b"aa").json()['received'],2)
        self.assertEqual(a.put(path+"/chunk?offset=0",content=b"aa").status_code,409)
        self.assertEqual(a.put(path+"/chunk?offset=2",content=b"aaa").json()['received'],5)
        self.assertEqual(a.get(path).json()['state'],'pending')
        for suffix in ("","/download/txt","/download/srt"):
            self.assertEqual(b.get(path+suffix).status_code,409)
        self.assertEqual(b.get("/api/projects").json(),[])
        data={"key":uid(),"plan":"basic","expected":99000,"minutes":180}
        self.assertEqual(a.post("/api/demo-pay",json={**data,"amount":1}).status_code,422)
        for _ in range(2): self.assertEqual(a.post("/api/demo-pay",json=data).status_code,200)
        with db() as d: self.assertEqual(d.execute("SELECT COUNT(*) FROM payments").fetchone()[0],1)
        a.post("/api/logout",json={})
        self.assertEqual(a.get(path).status_code,401)

    def test_google_state(self):
        from unittest.mock import patch
        from urllib.parse import urlparse,parse_qs
        import google_login as g
        a,b=client(),client()
        with patch.object(g,"client","example"),patch.object(g,"secret","test"),patch.object(g,"identity",return_value="google-test") as auth:
            location=a.post("/api/google/start",json={}).json()["url"]
            q=parse_qs(urlparse(location).query)
            self.assertEqual(q["redirect_uri"][0],url+"/api/google/callback")
            path="/api/google/callback?code=example&state="+q["state"][0]
            self.assertIn("error",b.get(path,follow_redirects=False).headers["location"])
            self.assertFalse(auth.called)
            self.assertEqual(a.get(path,follow_redirects=False).headers["location"],"/#welcome")
            self.assertEqual(a.get("/api/me").json()["user"]["left_ms"],600000)
            self.assertIn("error",a.get(path,follow_redirects=False).headers["location"])
            auth.assert_called_once()

    def test_codespaces_origin(self):
        from unittest.mock import patch
        from urllib.parse import urlparse,parse_qs
        import google_login as g
        host="example-8080.app.github.dev"
        h={"Host":"localhost:8080","Origin":"https://localhost:8080","X-Forwarded-Host":host,
           "X-Forwarded-Proto":"https","Sec-Fetch-Site":"same-origin"}
        c=client()
        with patch.object(api,"cloud",host),patch.object(g,"enabled",return_value=True):
            def post(**changes):return c.post("/api/google/start",json={},headers={**h,**changes})
            for k,v in [("X-Forwarded-Host","other.app.github.dev"),("Origin","https://other.invalid"),
                        ("Sec-Fetch-Site","cross-site"),("X-Nevis","0"),("X-Forwarded-Proto","http")]:
                self.assertEqual(post(**{k:v}).status_code,403)
            q=parse_qs(urlparse(post().json()["url"]).query)
            self.assertEqual(q["redirect_uri"],["https://"+host+"/api/google/callback"])
