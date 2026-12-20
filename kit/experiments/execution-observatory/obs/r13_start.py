"""Parent process and standalone local R13 entry point."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
from .r13_data import admit, digest, encode, load, need, parse, write


def seal(folder):
    files = sorted(f for f in folder.rglob("*") if f.is_file() and f != folder/"seal.json")
    return {f.relative_to(folder).as_posix():digest(f.read_bytes()) for f in files}


def execute(source, dest, prior=None, *, child_entry=None):
    source, dest = Path(source), Path(dest)
    q, cat, packets = admit(source)
    dest.mkdir(parents=True,exist_ok=False)
    history = None
    if prior is not None:
        prior = Path(prior)
        need(load(prior/"seal.json")==seal(prior),"prior-seal")
        old, index, _ = admit(prior/"source")
        need(all(old[k]==q[k] for k in ("version","scene")) and old["t"]<q["t"]
             and cat["rows"][:old["t"]]==index["rows"],"prior-prefix")
        history = dict(seal=digest((prior/"seal.json").read_bytes()),point=old["t"],
                       outcome=load(prior/"result.json"))
    frozen = dest/"source"
    frozen.mkdir()
    (frozen/"rows").mkdir()
    for name in ("request.json","catalog.json"):
        raw=(source/name).read_bytes()
        need(encode(parse(raw))==encode(q if name=="request.json" else cat),"changed admission")
        (frozen/name).write_bytes(raw)
    for n, packet in packets.items():
        (frozen/"rows"/(str(n)+".bin")).write_bytes(bytes.fromhex(packet["raw"]))
    if history is not None:
        shutil.copytree(prior,dest/"previous")
    write(dest/"prior.json",history)
    nonce=uuid.uuid4().hex
    write(dest/"admission.json",dict(nonce=nonce,present=sorted(packets)))
    root = Path(__file__).resolve().parents[1]
    model = load(root/"obs"/"r13_model.json")
    write(dest/"model.json",model)
    script = ("import sys;sys.path.insert(0,sys.argv[1]);from obs.r13_meter import launch;"
              "from obs.r13_data import load;from pathlib import Path;")
    script += (child_entry or "") + "launch(load(Path(sys.argv[1])/'obs'/'r13_model.json'))"
    phases, granted = [], set()
    acquired = set(q["focus"])
    sent_pre = False
    pending_ack = None
    queue = []
    result = None
    case_rows = cat["rows"]
    pre = dict(nonce=nonce,source=model["sha256"],runtime=model["runtime"],request=q,rows=[{k:r[k] for k in ("n","u","lane")} for r in case_rows],
               focus=[packets[n] for n in q["focus"] if n in packets],
               links=cat["links"],complete=cat["complete"])
    wire = []
    with tempfile.TemporaryDirectory() as empty, (dest/"meter.jsonl").open("xb") as meter:
        proc = subprocess.Popen([sys.executable,"-I","-B","-X","utf8","-c",script,str(root)],
              cwd=empty,env={k:v for k,v in os.environ.items() if k in ("SYSTEMROOT","WINDIR")},
              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=meter)
        try:
            for line in proc.stdout:
                op,arg = parse(line)
                allowed, value = False, None
                if op=="pre" and not sent_pre:
                    allowed,value,sent_pre = True,pre,True
                elif sent_pre and result is None:
                    if op=="register" and pending_ack is None and ((not phases and arg in ("candidate","full")) or
                                           (phases==["candidate"] and arg=="full")):
                        phases.append(arg)
                        granted.clear()
                        if arg=="candidate":
                            physical=cat["links"][:2]
                        else:
                            lanes=("発話","状態","手続") if q["main"]=="何がまだ決まっていないか" else ("発話","状態","手続","引用")
                            physical=[r["n"] for r in case_rows if r["u"]==q["u"] and r["lane"] in lanes]
                            if len(physical)>8:
                                physical=[]
                        queue=[i for i in physical if i not in acquired]
                        allowed = True
                    elif op=="get" and phases and type(arg) is int and 1<=arg<=q["t"]:
                        row = case_rows[arg-1]
                        scope = (cat["links"][:2] if phases[-1]=="candidate" else
                                 [r["n"] for r in case_rows if r["u"]==q["u"] and r["lane"]!="徴候"])
                        if queue and arg==queue[0] and row["u"]==q["u"] and arg in scope and arg not in acquired and pending_ack is None and len(granted)<(2 if phases[-1]=="candidate" else 8):
                            queue.pop(0)
                            granted.add(arg)
                            acquired.add(arg)
                            allowed,value = True,packets.get(arg)
                            pending_ack = None if value is None else ["ack",nonce,arg,value["sha"]]
                    elif op=="ack" and pending_ack is not None and arg==pending_ack:
                        allowed,pending_ack = True,None
                    elif op in ("raw-ref","reuse") and pending_ack is None and phases==["candidate","full"]:
                        allowed = True
                    elif op=="finish" and pending_ack is None and isinstance(arg,dict):
                        allowed,result = True,arg
                if not allowed:
                    value = "denied"
                response=[allowed,value]
                wire.append([[op,arg],response])
                proc.stdin.write(encode(response)+b"\n")
                proc.stdin.flush()
        finally:
            proc.stdin.close()
            proc.stdout.close()
            rc=proc.wait()
    write(dest/"wire.json",wire)
    write(dest/"route.json",phases)
    if result is not None and history is not None and result["reason"]=="processed":
        old=history["outcome"]
        result=dict(result,prior_requirement_processed=bool(
            old["outcome"]=="required" and old["target"]==result["target"] and old["class"]==result["class"]))
    write(dest/"result.json",result)
    write(dest/"exit.json",rc)
    write(dest/"seal.json",seal(dest))
    return result


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("source",type=Path)
    ap.add_argument("run",type=Path)
    ap.add_argument("--prior",type=Path)
    args=ap.parse_args()
    execute(args.source,args.run,args.prior)


if __name__=="__main__":
    main()
