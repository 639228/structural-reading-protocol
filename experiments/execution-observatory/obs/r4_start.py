"""Independent R4 entry point and capability-limited broker."""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from . import r4_audit
from .r4_store import NORM, encode, need, parse, prepare, projection, read, sha, write

BASE=Path(__file__).resolve().parents[1]
CHANNELS=("pre.json","route.jsonl","wire.jsonl","store.jsonl","meter.jsonl","stop.json","inbox.json","exit.json")


def child(script,args,cwd,err):
    command=[sys.executable,"-I","-B","-X","utf8","-c",
             "import sys;sys.path.insert(0,sys.argv.pop(1));"+script,str(BASE),*map(str,args)]
    return subprocess.Popen(command,cwd=cwd,env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")},
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)


def exchange(proc,msg):
    proc.stdin.write(encode(msg)+b"\n")
    proc.stdin.flush()
    return parse(proc.stdout.readline())


def closed(proc):
    proc.stdin.close()
    proc.stdout.close()
    return proc.wait(timeout=15)


def digest_file(f):
    return sha(f.read_bytes())


def files(run,names):
    return {n:digest_file(run/n) for n in names if (run/n).is_file()}


def prefix_hashes(run):
    """Recognize a genuinely truncated record stream after independent sealing."""
    from hashlib import sha256
    result={}
    for name in CHANNELS:
        if not name.endswith(".jsonl"):
            continue
        digest=sha256()
        result[name]=[digest.hexdigest()]
        for line in (run/name).read_bytes().splitlines(keepends=True):
            digest.update(line)
            result[name].append(digest.hexdigest())
    return result


def deliver(run,vault,authority):
    """Recover only pending delivery; an existing receipt is never overwritten."""
    receipt=run/"receipt.json"
    seal_file=authority/(run.name+".json")
    if seal_file.exists():
        return r4_audit.assess(run,vault,authority)
    execution=read(authority/(run.name+".execution.json"))
    need(execution["channels"]==files(run,CHANNELS),"execution seal")
    route=r4_audit.lines(run/"route.jsonl")
    if route and not (run/"dispatch.json").exists():
        write(run/"dispatch.json",dict(sender="R20-B",target="R4",run=run.name,route=route))
    if route and not receipt.exists():
        write(receipt,r4_audit.receive(run,vault,authority))
    seal=dict(execution=digest_file(authority/(run.name+".execution.json")),
              delivery=files(run,("dispatch.json","receipt.json")),run=run.name)
    write(seal_file,seal)
    return r4_audit.assess(run,vault,authority)


def receive_candidates(run,handoffs,p):
    receipts=[]
    for owner,dependency in handoffs:
        receipts.append(dict(run=run.name,owner=owner,dependency=dependency,judgment=p["question"],
                             restart="reassess-after-owner-evidence",kind="candidate"))
    write(run/"inbox.json",dict(candidate_receipts=handoffs,received=receipts,owner_starts=[]))


def execute(vault,run,authority,norm,prior=None,*,interrupt=False,launcher=None,store_hook=None):
    vault,run,authority=map(lambda p:Path(p).resolve(),(vault,run,authority))
    normraw=Path(norm).read_bytes()
    need(sha(normraw)==NORM,"norm")
    body="\n".join(normraw.decode("utf-8-sig").splitlines()[3616:3637])
    need(not (authority/(run.name+".execution.json")).exists(),"run id already used")
    p=projection(read(vault/"pre.json"))
    cat=read(vault/"catalog.json")
    anchor=read(authority/(vault.name+".intake.json"))
    need(anchor==sha(encode([p,cat])),"intake")
    reused=None
    history=None
    if prior:
        old,oldvault=map(Path,prior)
        need(old.resolve()!=run,"self history")
        if (old/"pre.json").exists():
            need(not read(old/"pre.json").get("history"),"two-time bound")
        check=r4_audit.assess(old,oldvault,authority)
        history=dict(run=old.name,vault=oldvault.name,seal=files(authority,[old.name+".json"]))
        if check["verdict"]=="PASS_LIMITED" and read(old/"stop.json")["contribution"] in ("present","partial","absent") and read(old/"stop.json")["reason"]!="inaccessible":
            if oldvault.resolve()==vault:
                reused=dict(run=old.name,contribution=read(old/"stop.json")["contribution"])
    run.mkdir(parents=True,exist_ok=False)
    write(run/"pre.json",dict(pre=p,reused=reused,history=history))
    for n in ("route.jsonl","wire.jsonl","store.jsonl"):
        (run/n).touch(exist_ok=False)
    phases=[]
    gets=[]
    result=None
    target=None
    action_ok=False
    last_supply=None
    retried=False
    store_script="from obs.r4_store import serve;from pathlib import Path;serve(Path(sys.argv[1]),Path(sys.argv[2]))"
    reader_script=launcher or "from obs.r4_meter import launch;launch()"
    with tempfile.TemporaryDirectory(dir=run.parent) as empty,(run/"meter.jsonl").open("xb") as meter:
        store=child(store_script,[vault,run/"store.jsonl"],empty,subprocess.PIPE)
        reader=child(reader_script,[],empty,meter)
        started=False
        try:
            for line in reader.stdout:
                msg=parse(line)
                answer=["denied",None]
                if msg==["pre"] and not started:
                    started=True
                    answer=["ok",[p,reused]]
                elif started and result is None:
                    op=msg[0]
                    if op=="register" and len(msg)==3:
                        phase,i=msg[1:]
                        if i in cat and (not phases and phase in ("candidate","full") or
                                         phases==["candidate"] and phase=="full" and i==target):
                            target=i
                            last_supply=None
                            phases.append(phase)
                            write(run/"route.jsonl",["0-17","R4",phase,i,NORM],True)
                            answer=["ok",{"source":NORM,"body":body}]
                    elif op=="retry-get" and len(msg)==3 and last_supply and msg[1:]==last_supply[0] and not retried:
                        retried=True
                        answer=["ok",last_supply[1]]
                    elif op=="get" and len(msg)==3 and phases and msg[1]==target:
                        i,slot=msg[1:]
                        allowed=(phases[-1]=="candidate" and slot=="H" or phases[-1]=="full" and
                                 (slot=="A" or slot=="C" and action_ok and "行為と目的" in p["question"]))
                        row=next(r for r in p["past"] if r["id"]==i)
                        if allowed and slot not in gets and row["access"]=="可":
                            if store_hook:
                                store_hook(store,msg)
                            reply=exchange(store,[i,slot])
                            gets.append(slot)
                            last_supply=([i,slot],reply)
                            retried=False
                            if slot=="A" and reply[0]=="text":
                                text=bytes.fromhex(reply[1]).decode().rstrip(" ")
                                action_ok=text.endswith("を残した。") and text in [x.rstrip(" ") for x in p["later"]]
                            answer=["ok",reply]
                    elif op=="stop" and len(msg)==2 and isinstance(msg[1],dict):
                        result=msg[1]
                        write(run/"stop.json",result)
                        answer=["ok","stopped"]
                write(run/"wire.jsonl",[msg,answer],True)
                reader.stdin.write(encode(answer)+b"\n")
                reader.stdin.flush()
        finally:
            reader_rc=closed(reader)
            store_rc=closed(store)
            store.stderr.close()
    write(run/"exit.json",[reader_rc,store_rc])
    if result is not None:
        receive_candidates(run,result.get("handoffs",[]),p)
    write(authority/(run.name+".execution.json"),dict(run=run.name,intake=anchor,vault=vault.name,
          channels=files(run,CHANNELS),prefixes=prefix_hashes(run),model=digest_file(BASE/"obs/r4_model.json")))
    if not interrupt:
        return deliver(run,vault,authority)


def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="op",required=True)
    for op,names in (("prepare","source vault authority"),("run","vault run authority norm"),("deliver","run vault authority")):
        cmd=sub.add_parser(op)
        for name in names.split():
            cmd.add_argument(name,type=Path)
        if op=="run":
            cmd.add_argument("--prior",nargs=2,type=Path)
    a=parser.parse_args()
    if a.op=="prepare":
        a.authority.mkdir(parents=True,exist_ok=True)
        write(a.authority/(a.vault.name+".intake.json"),prepare(a.source,a.vault))
    elif a.op=="run":
        print(encode(execute(a.vault,a.run,a.authority,a.norm,a.prior)).decode())
    else:
        print(encode(deliver(a.run,a.vault,a.authority)).decode())


if __name__=="__main__":
    main()

