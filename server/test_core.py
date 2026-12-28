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
        with s.db() as d: d.execute("UPDATE jobs SET state='queued' WHERE id=?",(k,))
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
        self.assertEqual(s.account(self.token)["left_ms"],1798000)

    def test_payment(self):
        key=s.uid()
        s.purchase(self.a,"pro",key)
        s.finish(self.job(),5000,[])
        s.purchase(self.a,"pro",key)
        self.assertEqual(s.account(self.token)["left_ms"],35995000)
        self.assertRaises(Problem,s.purchase,self.b,"pro",key)

    def test_quota(self):
        j=self.job()
        self.assertRaises(Problem,s.finish,j,1800001,[])
        self.assertEqual(s.owned(self.a,j["id"])["state"],"running")
        self.assertEqual(s.account(self.token)["left_ms"],1800000)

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
        old=media.LIMIT
        try:
            media.LIMIT=1
            self.assertRaises(Problem,decode,src,dest)
        finally: media.LIMIT=old
