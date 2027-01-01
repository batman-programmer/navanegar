from check_postgres import require_test_database
require_test_database()
import tempfile,unittest
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
import storage as s
import backoffice as b
from media import Problem

class Rules(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old=s.ROOT
        self.addCleanup(setattr,s,"ROOT",old)
        s.ROOT=s.Path(tmp.name)
        s.init()
        self.tokens=[s.login("0912000000"+str(i)) for i in range(3)]
        self.a,self.b,self.c=[s.account(t)["id"] for t in self.tokens]
    def create(self,users,value,**kw):
        fields=dict(title="هدیه",personal=bool(users),users=users,kind="percent",value=value,
                    plan="all",starts=s.now()-1,ends=s.now()+3600,cap=0,per_user=1)
        fields.update(kw)
        with s.db() as d:return b.create(d,"owner",SimpleNamespace(**fields))
    def price(self,user):
        with s.db() as d:return b.quote(d,user,"basic")["amount"]
    def test_stack_and_repeat(self):
        self.create([],10)
        self.create([self.a,self.b],20000,kind="fixed")
        self.assertEqual([self.price(i) for i in (self.a,self.b,self.c)],[79000,79000,89100])
        key=s.uid()
        for _ in range(2):self.assertEqual(s.purchase(self.a,"basic",key),79000)
        self.assertEqual(self.price(self.a),89100)
        self.assertEqual(self.price(self.b),79000)
        with s.db() as d:
            daily=b.report(d,30)["days"][0]
            self.assertEqual((daily["net"],daily["discount"],daily["n"]),(79000,20000,1))
            for sql in b.QUERIES.values():
                b.rows(d,sql,dict(start=0,now=s.now(),q="%",status=""))
    def test_last_slot(self):
        offer=self.create([],50,cap=1)
        def buy(u):
            try:return s.purchase(u,"basic",s.uid(),(49500,180,offer))
            except Problem:return 0
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(buy,[self.a,self.b])),[0,49500])
    def test_suspend(self):
        with s.db() as d:b.manage(d,"owner",self.a,"block",0)
        self.assertIsNone(s.account(self.tokens[0]))
        self.assertRaises(Problem,s.login,"09120000000")
        self.assertRaises(Problem,s.purchase,self.a,"basic",s.uid())
        with s.db() as d:
            b.manage(d,"owner",self.a,"unblock",0)
            b.manage(d,"owner",self.a,"minutes",5)
        self.assertEqual(s.account(s.login("09120000000"))["left_ms"],900000)
    def test_expiry(self):
        self.create([],90,starts=s.now()+20)
        self.create([self.b],80)
        self.assertEqual(self.price(self.a),99000)
        self.assertRaises(Problem,self.create,[],101)
        self.assertRaises(Problem,self.create,[],10,ends=s.now()-10)
        self.assertRaises(Problem,self.create,[],10,personal=True)
    def test_access(self):
        code=b.issue()
        self.assertIsNone(b.authenticate("viewer","test-password",code))
        self.assertTrue(b.authenticate("owner","test-password",code))
        self.assertIsNone(b.authenticate("owner","test-password",code))
        self.assertIsNone(b.authenticate("owner","other-password",b.issue()))
        code=b.issue()
        for _ in range(5):self.assertIsNone(b.authenticate("owner","test-password","bad"))
        self.assertIsNone(b.authenticate("owner","test-password",code))

class Integration(unittest.TestCase):
    def test_permissions(self):
        import test_api
        client=test_api.client()
        path="/api/admin"
        url=path+"/data?page=users"
        self.assertEqual(client.get(url).status_code,401)
        s.login('09128888888')
        self.assertEqual(client.post("/api/login",json={"phone":"09128888888","code":"123456"}).status_code,200)
        self.assertEqual(client.get(url).status_code,401)
        def enter(role):
            data=dict(password="test-only-secret",role=role,code=b.issue(role))
            self.assertEqual(client.post(path+"/login",json=data).status_code,200)
        enter("viewer")
        self.assertNotIn("09128888888",client.get(url).text)
        edit=path+"/plans/basic"
        self.assertEqual(client.post(edit,json={"minutes":80,"price":200}).status_code,403)
        enter("owner")
        user=client.get("/api/me").json()["user"]
        offer=dict(title="نمونه",kind="percent",personal=True,users=[user["id"]],plan="basic",
                   value=20,starts=0,ends=s.now()+120,cap=2,per_user=1)
        res=client.post(path+"/offers",json=offer)
        self.assertEqual(res.status_code,200)
        q=client.get("/api/me").json()["quotes"]["basic"]
        self.assertEqual(q["amount"],79200)
        client.post(path+"/offers/"+res.json()["id"],json={"enabled":False})
        body=dict(plan="basic",key=s.uid(),expected=79200,minutes=180,offer=q["offer"])
        self.assertEqual(client.post("/api/demo-pay",json=body).status_code,409)
        client.post(path+"/logout",json={})
        self.assertEqual(client.get(url).status_code,401)
