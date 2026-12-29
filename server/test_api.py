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
        self.assertEqual(a.post("/api/jobs",content=b"x",headers={"content-length":str(MAX+1)}).status_code,413)
        self.assertEqual(a.post("/api/jobs",content=b"x",headers={"x-name":"a.exe"}).status_code,409)
        key=a.post("/api/jobs",content=b"x",headers={"x-name":"a.mp3"}).json()["id"]
        path="/api/jobs/"+key
        self.assertEqual(a.get(path).json()["state"],"queued")
        for suffix in ("","/audio","/download/txt","/download/srt"):
            self.assertEqual(b.get(path+suffix).status_code,404)
        self.assertEqual(b.put(path,json={"texts":["x"],"version":0}).status_code,404)
        self.assertEqual(b.get("/api/jobs").json(),[])
        data={"key":uid(),"plan":"basic","expected":99000,"minutes":180}
        self.assertEqual(a.post("/api/demo-pay",json={**data,"amount":1}).status_code,422)
        for _ in range(2): self.assertEqual(a.post("/api/demo-pay",json=data).status_code,200)
        with db() as d: self.assertEqual(d.execute("SELECT COUNT(*) FROM payments").fetchone()[0],1)
        a.post("/api/logout",json={})
        self.assertEqual(a.get(path).status_code,401)
