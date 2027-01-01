"""Root-owned release controller. The SSH entry point accepts only a manifest."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys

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
        if args==["stage"]:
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
            raise SystemExit("stage | promote FINGERPRINT | rollback staging|production")

if __name__=="__main__":
    main(sys.argv[1:])
