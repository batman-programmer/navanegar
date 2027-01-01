"""Root-owned release controller. Poll trusted GitHub release metadata or accept an explicit manifest."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib import request, error, parse

ROOT = Path(__file__).resolve().parents[1]
STATE = Path("/var/lib/navanegar-release")
SERVICES = ("api", "worker", "gateway")
BASE = "ghcr.io/batman-programmer/navanegar-"
ENV = {"PATH":"/usr/bin:/bin:/usr/local/bin", "HOME":"/root"}
FILES = ("compose.base.yaml","compose.yaml","compose.postgres.yaml","compose.images.yaml",
         "server/dev_init.sql","deploy/deploy.py")
IDLE = """import storage as s
with s.db(read=True) as db:
    busy=db.execute("SELECT EXISTS(SELECT FROM jobs WHERE state IN ('queued','running')) OR EXISTS(SELECT FROM projects WHERE state IN ('pending','active','scanning') OR (state='upload' AND updated>extract(epoch FROM now())-120))").fetchone()[0]
    if busy: raise SystemExit('Queue busy. Retry later.')
"""

def contract():
    return hashlib.sha256(b"\0".join((ROOT/f).read_bytes() for f in FILES)).hexdigest()

def validate(line):
    if not re.fullmatch(r"[a-f0-9]{40} [a-f0-9]{64}( sha256:[a-f0-9]{64}){3}",line):
        raise ValueError("Invalid manifest")
    if line.split()[1] != contract():
        raise ValueError("Review and install updated deployment files first")
    return line

def fingerprint(line):
    return hashlib.sha256(line.encode("ascii")).hexdigest()

REPO = "batman-programmer/navanegar"
GITHUB_API = "https://api.github.com/repos/" + REPO


class GitHubRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = parse.urlsplit(newurl)
        host = url.hostname or ""
        if url.scheme != "https" or not (host in ("api.github.com", "github.com")
                or host.endswith(".githubusercontent.com")):
            raise ValueError("Unexpected GitHub redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit, *, missing=False):
    opener = request.build_opener(GitHubRedirect())
    req = request.Request(url, headers={"User-Agent":"navanegar-release/1", "Cache-Control":"no-cache"})
    try:
        with opener.open(req, timeout=20) as res:
            data = res.read(limit+1)
    except error.HTTPError as exc:
        if missing and exc.code == 404:
            return None
        raise
    if len(data)>limit:
        raise ValueError("Unexpected GitHub response size")
    return data


def main_sha():
    sha=json.loads(fetch(GITHUB_API+"/git/ref/heads/main", 20_000))["object"]["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}",sha):
        raise ValueError("Invalid main SHA")
    return sha


def poll_manifest():
    sha=main_sha()
    tag="navanegar-stage-"+sha
    body=fetch(GITHUB_API+"/releases/tags/"+tag, 100_000, missing=True)
    if body is None:
        return None
    meta=json.loads(body)
    if meta["tag_name"]!=tag or meta["target_commitish"]!=sha or meta["draft"] or not meta["prerelease"]:
        raise ValueError("Unexpected release metadata")
    matches=[a for a in meta["assets"] if a["name"]=="manifest.txt" and a["state"]=="uploaded"]
    if len(matches)!=1:
        raise ValueError("Missing or ambiguous manifest")
    url="https://github.com/"+REPO+"/releases/download/"+tag+"/manifest.txt"
    asset=matches[0]
    if asset["browser_download_url"]!=url:
        raise ValueError("Unexpected manifest URL")
    raw=fetch(url, 400)
    if asset.get("digest") and asset["digest"]!="sha256:"+hashlib.sha256(raw).hexdigest():
        raise ValueError("Manifest checksum mismatch")
    line=validate(raw.decode("ascii").removesuffix("\n"))
    if line.split()[0]!=sha:
        raise ValueError("Manifest SHA mismatch")
    if main_sha()!=sha:
        return None
    return line


def poll():
    line=poll_manifest()
    if line is None:
        print("No tested release for current main yet",flush=True)
        return
    state=STATE/"staging.json"
    if state.exists() and json.loads(state.read_text())["current"]==line:
        print("Staging already on current tested release",flush=True)
        return
    release("staging",line)


def compose(target,line,*args):
    prod=target=="production"
    env=dict(ENV,NAV_HTTP_PORT="28080" if prod else "18080")
    for service,digest in zip(SERVICES,validate(line).split()[2:],strict=True):
        env[service.upper()+"_IMAGE"]=BASE+service+"@"+digest
    subprocess.run(["docker","compose","-p","navanegar-"+target,
                    "--env-file","/etc/navanegar/"+target+".env",
                    "-f","compose.postgres.yaml" if prod else "compose.yaml",
                    "-f","compose.images.yaml",*args],cwd=ROOT,env=env,check=True,timeout=900)

def probe(target):
    prod=target=="production"
    headers={"Host":"nava-negar.ir","X-Forwarded-Proto":"https","X-Real-IP":"127.0.0.1"} if prod else {}
    for path in ("/api/ready","/api/me","/"):
        conn=http.client.HTTPConnection("127.0.0.1",28080 if prod else 18080,timeout=10)
        try:
            conn.request("GET",path,headers=headers)
            res=conn.getresponse()
            if res.status!=200:raise RuntimeError("Probe failed: "+path)
            if path=="/":
                if b"<html" not in res.read(4096):raise RuntimeError("No homepage")
            elif path=="/api/ready":
                if json.load(res)!={"ok":True,"environment":"production" if prod else "development"}:
                    raise RuntimeError("Wrong environment")
            else:
                flags=json.load(res)
                if any(flags[k] is not (not prod) for k in ("demo","legacy","dev_sms")):
                    raise RuntimeError("Incorrect demo flags")
        finally:
            conn.close()

def activate(target,line):
    compose(target,line,"up","-d","--no-build","--wait","--wait-timeout","150")
    probe(target)

def release(target,line,*,pull=True):
    validate(line)
    state=STATE/(target+".json")
    old=json.loads(state.read_text())["current"] if state.exists() else None
    if old:
        # Operator-installed templates were reviewed separately. Keep the prior image pins.
        fields=old.split()
        fields[1]=contract()
        old=validate(' '.join(fields))
    compose(target,line,"config","--quiet")
    if pull: compose(target,line,"pull",*SERVICES)
    if old:
        try:
            compose(target,old,"exec","-T","worker","python","-c",IDLE)
            compose(target,old,"stop","-t","90","api")
            compose(target,old,"exec","-T","worker","python","-c",IDLE)
        except BaseException:
            compose(target,old,"start","api")
            raise
    try:
        activate(target,line)
        if old!=line:
            tmp=state.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(current=line,previous=old)))
            tmp.replace(state)
    except BaseException:
        if old:
            print("Restoring prior containers",flush=True)
            activate(target,old)
        else:
            compose(target,line,"stop",*SERVICES)
        raise
    print(target,line.split()[0],fingerprint(line),flush=True)

def main(args):
    import fcntl
    import signal
    os.umask(0o077)
    STATE.mkdir(mode=0o700,exist_ok=True)
    with (STATE/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args==["poll"]:
            poll()
        elif args==["stage"]:
            signal.alarm(15)
            raw=sys.stdin.buffer.readline(400)
            signal.alarm(0)
            release("staging",validate(raw.decode("ascii").removesuffix("\n")))
        elif len(args)==2 and args[0]=="promote":
            line=validate(json.loads((STATE/"staging.json").read_text())["current"])
            if fingerprint(line)!=args[1]: raise ValueError("Staging differs from approval")
            probe("staging")
            release("production",line,pull=False)
        elif len(args)==2 and args[0]=="rollback" and args[1] in ("staging","production"):
            previous=json.loads((STATE/(args[1]+".json")).read_text())["previous"]
            if not previous: raise ValueError("No previous release")
            release(args[1],previous,pull=False)
        else:
            raise SystemExit("poll | stage | promote FINGERPRINT | rollback staging|production")

if __name__=="__main__":
    main(sys.argv[1:])
