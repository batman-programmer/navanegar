import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import deploy as d

class Deployment(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(d,"STATE",Path(tmp.name)))
        self.command=self.enterContext(patch.object(d,"compose"))
        self.probe=self.enterContext(patch.object(d,"probe"))
        self.old="a"*40+" "+d.contract()+" sha256:"+"b"*64+" sha256:"+"c"*64+" sha256:"+"d"*64
        self.new=self.old.replace("a"*40,"e"*40).replace("d"*64,"f"*64)
        self.state=d.STATE/"staging.json"

    def test_bad_input(self):
        for line in (self.old+";id",self.old[:-1],"",self.old.replace(d.contract(),"0"*64)):
            self.assertRaises(ValueError,d.release,"staging",line)
        self.command.assert_not_called()

    def test_failed_first(self):
        self.probe.side_effect=RuntimeError
        self.assertRaises(RuntimeError,d.release,"staging",self.old)
        self.assertFalse(self.state.exists())
        self.command.assert_called_with("staging",self.old,"stop",*d.SERVICES)

    def test_health_failure(self):
        d.release("staging",self.old)
        self.probe.side_effect=[RuntimeError,None]
        self.assertRaises(RuntimeError,d.release,"staging",self.new)
        self.assertEqual(self.command.call_args.args[1:3],(self.old,"up"))
        self.assertEqual(json.loads(self.state.read_text())["current"],self.old)

    def test_busy(self):
        d.release("staging",self.old)
        checks=[]
        def run(target,line,cmd,*args):
            if cmd=="exec":
                checks.append(cmd)
                if len(checks)==2:raise RuntimeError
        self.command.side_effect=run
        self.assertRaises(RuntimeError,d.release,"staging",self.new)
        self.command.assert_called_with("staging",self.old,"start","api")

    def test_download_failure_leaves_api_running(self):
        d.release("staging",self.old)
        self.command.reset_mock()
        self.command.side_effect=[None,RuntimeError]
        self.assertRaises(RuntimeError,d.release,"staging",self.new)
        self.assertEqual([x.args[2] for x in self.command.call_args_list],["config","pull"])

    def test_promote_and_revert(self):
        d.release("staging",self.old)
        d.release("staging",self.new)
        with patch.dict("sys.modules",{"fcntl":unittest.mock.MagicMock()}),patch.object(d.os,"umask"):
            self.assertRaises(ValueError,d.main,["promote",d.fingerprint(self.old)])
            d.main(["promote",d.fingerprint(self.new)])
            self.assertEqual(json.loads((d.STATE/"production.json").read_text())["current"],self.new)
            d.main(["rollback","staging"])
            self.assertEqual(json.loads(self.state.read_text())["current"],self.old)

    def fixture_metadata(self,line):
        sha=line.split()[0]
        tag="navanegar-stage-"+sha
        return json.dumps(dict(tag_name=tag,target_commitish=sha,draft=False,prerelease=True,
            assets=[dict(name="manifest.txt",state="uploaded",
                browser_download_url="https://github.com/"+d.REPO+"/releases/download/"+tag+"/manifest.txt",
                digest="sha256:"+d.fingerprint(line+"\n"))])).encode()

    def test_poll_current_only(self):
        with patch.object(d,"main_sha",return_value=self.new.split()[0]),patch.object(d,"fetch",side_effect=[
            self.fixture_metadata(self.new),(self.new+"\n").encode()]):
            self.assertEqual(d.poll_manifest(),self.new)

    def test_poll_missing_release(self):
        with patch.object(d,"main_sha",return_value=self.new.split()[0]),patch.object(d,"fetch",return_value=None):
            self.assertIsNone(d.poll_manifest())

    def test_poll_reject_wrong_checksum(self):
        with patch.object(d,"main_sha",return_value=self.new.split()[0]),patch.object(d,"fetch",side_effect=[
            self.fixture_metadata(self.new),(self.old+"\n").encode()]):
            with self.assertRaisesRegex(ValueError,"checksum"):
                d.poll_manifest()

    def test_poll_reject_changed_main(self):
        with patch.object(d,"main_sha",side_effect=[self.new.split()[0],self.old.split()[0]]),patch.object(d,"fetch",side_effect=[
            self.fixture_metadata(self.new),(self.new+"\n").encode()]):
            self.assertIsNone(d.poll_manifest())

    def test_poll_no_reinstall(self):
        d.release("staging",self.new)
        self.command.reset_mock()
        with patch.object(d,"poll_manifest",return_value=self.new):
            d.poll()
        self.command.assert_not_called()

    def test_poll_only_staging(self):
        with patch.object(d,"poll_manifest",return_value=self.new),patch.object(d,"release") as release:
            d.poll()
            release.assert_called_once_with("staging",self.new)

    def test_redirect_rejects_untrusted(self):
        req=d.request.Request("https://github.com/example")
        handler=d.GitHubRedirect()
        for url in ("http://github.com/test","https://github.com.evil.example/test","https://localhost/test"):
            with self.assertRaises(ValueError):
                handler.redirect_request(req,None,302,"Found",{},url)
