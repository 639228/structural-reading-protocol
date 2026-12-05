"""Trusted R4 gateway. Every management invocation has a fresh I/O journal."""
import hashlib
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def raw(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(path,obj):
    with path.open("xb") as f:
        f.write(raw(obj))

def load(path):
    return json.loads(path.read_bytes())

def isolated(module, *args):
    return [sys.executable,"-I","-B","-X","utf8","-c",
            "import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module(sys.argv.pop(1),run_name='__main__')",
            str(ROOT),module,*map(str,args)]

def cli(folder, phase, *args):
    journal=folder/(phase+".io")
    with journal.open("xb") as log:
        proc=subprocess.run(isolated("obs.inquiry_store",*args),cwd=folder,stdout=subprocess.PIPE,
                            stderr=log,env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR") if k in os.environ})
    if proc.returncode:
        raise RuntimeError(f"{phase} failed: {journal}")
    return json.loads(proc.stdout) if proc.stdout.strip() else None

def monitored():
    def record(*row):
        print(json.dumps(row,ensure_ascii=True),file=sys.stderr,flush=True)
    def hook(event,args):
        if event=="open":
            record("open",str(args[0]),str(args[1]))
        elif event=="subprocess.Popen":
            record("spawn",args[1])
    record("begin",sys.argv[1:])
    sys.addaudithook(hook)
    try:
        runpy.run_module("obs.r4_start",run_name="__main__")
    finally:
        record("end")

def prepare(folder, sources):
    folder.mkdir(parents=True,exist_ok=False)
    names=[]
    for k,payload in sources.items():
        if k not in ("s1","s2","s3") or payload["pre"]["locator"]["id"]!=k:
            raise ValueError("vault binding")
        source=folder/(k+".source")
        save(source,payload)
        cli(folder,"prepare-"+k,"prepare",source,folder/k,folder/"authority")
        names.append(k)
    save(folder/"inventory.json",sorted(names))

def connect(run, folder, norm, selected, new_request,context=None):
    trace=[]
    live=[True]
    def observe(event,args):
        if live[0] and event=="open":
            trace.append(["open",str(args[0]),str(args[1])])
        if live[0] and event=="subprocess.Popen":
            trace.append(["spawn",args[1]])
    sys.addaudithook(observe)
    try:
        result=_connect(run,folder,norm,selected,new_request,context)
    finally:
        live[0]=False
    save(run/"owner"/"gateway.json",dict(begin="after-selection-seal",inventory=str(folder.resolve()),
         events=trace,end="owner-exited",evidence=sha((run/"owner"/"E.json").read_bytes())))
    return result

def _connect(run,folder,norm,selected,new_request,context):
    stop=load(run/"result.json")
    pre=load(run/"pre.json")
    seal=load(run.parent.parent/"authority"/(run.name+".json"))
    if seal["result.json"]!=sha((run/"result.json").read_bytes()) or seal["pre.json"]!=sha((run/"pre.json").read_bytes()):
        raise ValueError("selection seal")
    if context is not None:
        anchored=run/"prior-context.json"
        if seal.get(anchored.name)!=sha(anchored.read_bytes()) or load(anchored)!=sha(context.read_bytes()):
            raise ValueError("prior question changed")
    if stop.get("chosen")!=selected or not new_request:
        raise ValueError("selection/owner request")
    c=next(c for c in pre["candidates"] if c["id"]==selected)
    if c["owner"]!="R4" or c["箇所"] not in load(folder/"inventory.json"):
        raise ValueError("owner binding")
    k=c["箇所"]
    owner=run/"owner"
    owner.mkdir()
    vault=folder/k
    if load(vault/"pre.json")["version"]!=c["版"]:
        raise ValueError("version binding")
    save(owner/"request.json",dict(reason=new_request,selection=seal["result.json"],key=k,context=sha(context.read_bytes()) if context else None))
    verdict=cli(owner,"owner","run",vault,owner/"r4",folder/"authority",norm)
    save(owner/"audit.json",verdict)
    stop4=load(owner/"r4"/"stop.json")
    evidence=dict(scope=stop4["scope"],components=stop4["components"],basis=stop4["basis"],
                  reason=stop4["reason"],remaining=stop4.get("purpose_detail"),source=k,
                  contribution=stop4["contribution"],selection=seal["result.json"])
    save(owner/"E.json",evidence)
    return evidence

if __name__=="__main__":
    monitored()
