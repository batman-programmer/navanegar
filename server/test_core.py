from check_postgres import require_test_database
require_test_database()
import unittest,tempfile,wave,os
from concurrent.futures import ThreadPoolExecutor
import storage as s
from media import Problem,decode,chunks,export,segments

class Test(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s.ROOT=s.Path(tmp.name)
        s.init()
        self.token=s.login("09121111111")
        self.a=s.account(self.token)["id"]
        self.b=s.account(s.login("09121111112"))["id"]

    def job(self):
        k=s.reserve(self.a,"x","fa")
        with s.db() as d: d.execute("UPDATE jobs SET state='queued' WHERE id=%s",(k,))
        return s.claim()

    def test_access_and_edit(self):
        j=self.job()
        k=j["id"]
        self.assertIsNone(s.owned(self.b,k))
        s.finish(j,2000,segments([(0,1,"اول"),(1,2,"دوم")],2000))
        self.assertRaises(Problem,s.edit,self.b,k,0,["بد"])
        s.edit(self.a,k,0,["سلام"])
        self.assertRaises(Problem,s.edit,self.a,k,0,["دیگر"])
        rows=s.json.loads(s.owned(self.a,k)["rows_json"])
        self.assertEqual(export(rows,"txt"),"سلام")
        self.assertEqual(export(rows,"srt"),"1\n00:00:00,000 --> 00:00:02,000\nسلام\n")
        self.assertRaises(Problem,s.finish,j,2000,rows)
        self.assertEqual(s.account(self.token)["left_ms"],598000)

    def test_payment(self):
        key=s.uid()
        s.purchase(self.a,"pro",key)
        s.finish(self.job(),5000,[{}])
        s.purchase(self.a,"pro",key)
        self.assertEqual(s.account(self.token)["left_ms"],35995000)
        self.assertRaises(Problem,s.purchase,self.b,"pro",key)

    def test_quota(self):
        j=self.job()
        self.assertRaises(Problem,s.finish,j,600001,[{}])
        self.assertEqual(s.owned(self.a,j["id"])["state"],"running")
        self.assertEqual(s.account(self.token)["left_ms"],600000)

    def test_concurrent(self):
        def start(_):
            try: return s.reserve(self.a,"a","fa")
            except Problem: return None
        with ThreadPoolExecutor(4) as ex:
            self.assertEqual(sum(bool(x) for x in ex.map(start,range(8))),1)

    def test_media(self):
        import media
        src=s.ROOT/"blob"
        dest=s.ROOT/"out.wav"
        src.write_bytes(b"invalid")
        self.assertRaises(Problem,decode,src,dest)
        with wave.open(str(src),"wb") as w:
            w.setparams((2,2,8000,0,"NONE",""))
            w.writeframes(bytes(64000))
        self.assertEqual(decode(src,dest),32000)
        self.assertEqual(sum(map(len,chunks(dest))),128000)
        import projects
        k=projects.create(self.a,"audio.wav","fa",src.stat().st_size)
        projects.append(self.a,k,0,src.read_bytes())
        projects.measure(k)
        with s.db() as d:self.assertEqual(projects.get(d,self.a,k)['total'],2000)
        self.assertEqual(decode(src,dest,500,1000),16000)
        old=media.LIMIT
        try:
            media.LIMIT=1
            self.assertRaises(Problem,decode,src,dest)
        finally: media.LIMIT=old

    def test_partial_and_resume(self):
        import projects as p
        k=p.create(self.a,"podcast.mp3","fa",5)
        p.append(self.a,k,0,b"12345")
        with s.db() as d:d.execute("UPDATE projects SET state='quote',total=3600000")
        self.assertRaises(Problem,p.start,self.b,k,0,600000,False,0)
        self.assertRaises(Problem,p.start,self.a,k,0,600000,True,0)
        p.start(self.a,k,0,600000,False,0)
        s.finish(s.claim(),600000,[{}])
        with s.db() as d:
            project=p.get(d,self.a,k)
            self.assertEqual(project['cursor'],600000)
            self.assertEqual(p.estimate(d,project)['cost'],27500)
        p.start(self.a,k,600000,0,True,27500)
        self.assertRaises(Problem,p.start,self.a,k,600000,0,True,27500)
        s.finish(s.claim(),1800000,[{}])
        s.finish(s.claim(),1200000,[{}])
        with s.db() as d:
            self.assertEqual(p.get(d,self.a,k)['state'],'done')
            self.assertEqual(d.execute("SELECT COUNT(*) FROM payments").fetchone()[0],1)
        self.assertEqual(s.account(self.token)['left_ms'],0)

    def test_gift_once(self):
        with s.db() as d:d.execute("UPDATE users SET expires=0")
        self.assertEqual(s.account(s.login("09121111111"))['left_ms'],0)

    def test_long_estimate(self):
        import projects as p
        with s.db() as d:
            result=p.estimate(d,dict(owner=self.a,total=p.MAX_TIME,cursor=0))
            self.assertEqual(result["cost"],11990*550)

    def test_retention(self):
        import projects as p
        from unittest.mock import patch
        k=p.create(self.a,"voice.mp3","fa",5)
        p.append(self.a,k,0,b"12345")
        with s.db() as d:d.execute("UPDATE projects SET state='quote',total=3600000")
        p.start(self.a,k,0,600000,False,0)
        job=s.claim()
        s.finish(job,600000,[dict(start=0,end=500,text="test")])
        audio=s.ROOT/(job['id']+".mp3")
        audio.write_bytes(b"test")
        now=s.now()
        with patch.object(s,"now",return_value=now+9*86400):
            p.cleanup()
            self.assertTrue(audio.exists())
            s.edit(self.a,job["id"],0,["edited"])
        with patch.object(s,"now",return_value=now+10*86400):
            p.cleanup()
            p.cleanup()
            self.assertFalse(audio.exists())
            self.assertFalse((s.ROOT/k).exists())
            self.assertIsNone(s.owned(self.a,job["id"]))
            with s.db() as d:
                self.assertEqual(d.execute("SELECT COUNT(*) FROM projects").fetchone()[0],0)
                self.assertEqual(d.execute("SELECT COUNT(*) FROM users").fetchone()[0],2)
