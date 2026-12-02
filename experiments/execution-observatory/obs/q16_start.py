"""Offline reader and evaluation entries for Q16_FINITE_1."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from . import q16_audit
from .q16_data import (digest, encoded, grammar, identifier, load, parse, pin, require,
                       proposition, revision, scoped, store, structural, write_new)

ROOT = Path(__file__).resolve().parents[1]


def start_child(cwd, meter, source_hash):
    bootstrap = ("import sys;sys.path.insert(0,sys.argv[1]);"
                 "from obs.q16_meter import launch;launch(sys.argv[2])")
    return subprocess.Popen([sys.executable,"-I","-B","-c",bootstrap,str(ROOT),source_hash],
                            cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=meter,
                            env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR") if k in os.environ})


def inspect_links(pre, manager):
    from .full_audit import verify_saved
    from .r9_audit import inspect_run
    result = []
    for x in pre.get("locals",[]):
        if x["version"] != pre["version"] or x["work"] != pre["work"] or x["scene"] not in {u["id"] for u in pre["units"]}:
            result.append([x["operation"],"scope_mismatch"])
            continue
        def path(k):
            return manager/x[k]
        if x["operation"]=="R8":
            verdict = verify_saved(path("run"),path("case"),x["sha"],None,path("norm"),
                                   history_dir=path("history"),origin=path("origin"))
        elif x["operation"]=="R9":
            verdict = inspect_run(path("authority"),x["branch"],x["seq"],path("run"))
        else:
            raise ValueError("LOCAL_OWNER")
        result.append([x["operation"],verdict["verdict"]])
    return result


def read_unit(folder, unit, catalog, record):
    name = unit["id"]
    status = catalog[name]
    if status != "available":
        return {"status":status}
    path = folder/(name+".txt")
    record("open",name)
    try:
        with path.open("rb") as stream:
            raw = stream.read(unit["size"]+1)
    except FileNotFoundError:
        return {"status":"missing"}
    except PermissionError:
        return {"status":"denied"}
    record("read",[name,raw.hex()])
    require(len(raw)==unit["size"] and digest(raw)==unit["sha"],"MATERIAL_CHANGED")
    try:
        rows = structural(raw,unit)
    except (UnicodeError,ValueError):
        record("structure",[name,"invalid"])
        return {"status":"invalid"}
    record("structure",[name,"valid"])
    return {"status":"ok","rows":rows,"bytes":raw.hex()}


def read_entry(manager, anchor, authority, output):
    return execute(Path(manager),anchor,Path(authority),Path(output),"read",deliver_read)


def evaluate_entry(manager, anchor, authority, output):
    return execute(Path(manager),anchor,Path(authority),Path(output),"evaluate",deliver_evaluation)


def deliver_read(loc, pre, product):
    return q16_audit.receive(loc,pre,product,"R20-B")


def deliver_evaluation(loc, pre, product):
    return q16_audit.receive(loc,pre,product,"E16-B")


def execute(manager, anchor, authority, output, entry, deliver):
    manifest = pin(manager/"admission.json",anchor)
    pre = parse(manifest)
    grammar(pre)
    request = revision(pre)
    require((entry=="evaluate")==request.startswith("根拠を評価〈"),"ENTRY")
    if entry=="evaluate":
        actual = parse(pin(manager/"draft.json",pre["draft_sha"]))
        require(actual=={"draft":pre["draft"],"roots":pre["roots"]},"EVALUATION_SOURCE")
    require(authority.is_dir() and not output.exists(),"COORDINATES")
    loc = authority/pre["run"]
    loc.mkdir()
    output.mkdir()
    write_new(loc/"admission.json",manifest)
    stage = "admission"
    try:
        require(set(pre["catalog"])=={u["id"] for u in pre["units"]}
                and set(pre["catalog"].values()) <= {"available","denied","missing","unknown","unavailable"},"CATALOG")
        require(load(manager/"catalog.json")==pre["catalog"],"CATALOG_BINDING")
        for name,value in pre["code"].items():
            require(name in ("q16_worker.py","q16_meter.py","q16_data.py"),"CODE_ID")
            pin(ROOT/"obs"/name,value)
        require(set(pre["code"])=={"q16_worker.py","q16_meter.py","q16_data.py"},"CODE_SET")
        links=inspect_links(pre,manager)
        linked={(x["operation"],x["run"]):v for x,(_,v) in zip(pre.get("locals",[]),links)}
        for route in pre.get("other_routes",[]):
            require(linked.get((route["owner"],route["terminal"]))=="PASS_LIMITED","UNVERIFIED_OTHER_ROUTE")
        store(loc/"links.json",links)
        with (loc/"wire.jsonl").open("xb") as log:
            def record(kind,data):
                log.write(encoded([kind,data])+b"\n")
                log.flush()
                os.fsync(log.fileno())
            record("entry",[entry,pre["run"]])
            for item in pre.get("other_routes",[]):
                record("prior_route",item)
            lookup={u["id"]:u for u in pre["units"]}
            fetched=set()
            projection={k:pre[k] for k in ("request","draft","roots","units","run")}
            projection["amendments"]=pre.get("amendments",[])
            projection["units"]=[{k:u[k] for k in ("id","order","speaker","chapter")} for u in pre["units"]]
            registered=False
            allowed_units=set()
            stage="child"
            with tempfile.TemporaryDirectory() as cwd, (loc/"meter.jsonl").open("xb") as meter:
                proc=start_child(cwd,meter,pre["code"]["q16_worker.py"])
                try:
                    for turn in range(68):
                        packet=proc.stdout.readline(1048576)
                        require(packet.endswith(b"\n"),"CHILD_RPC")
                        op,arg=parse(packet)
                        if op=="pre" and turn==0:
                            reply=projection
                        elif op=="activate" and turn==1 and arg:
                            require(isinstance(arg,list) and all(isinstance(x,str) for x in arg),"OBLIGATIONS")
                            if len(arg)==1 and proposition(arg[0])[0] in ("全称","不存在","唯一"):
                                allowed_units={uid for uid,meta in lookup.items() if scoped(meta,proposition(arg[0]))}
                            record("register",["0-16 量化検証",arg])
                            registered=True
                            reply=True
                        elif op=="get" and registered and arg in allowed_units and arg not in fetched:
                            fetched.add(arg)
                            record("get",arg)
                            provider_events=[]
                            def note_provider(kind,value):
                                provider_events.append([kind,value])
                                record(kind,value)
                            try:
                                reply=read_unit(manager/"materials",lookup[arg],pre["catalog"],note_provider)
                            finally:
                                store(loc/("provider-"+arg+".json"),provider_events)
                        elif op=="finish" and turn>=1:
                            product=arg
                            record("stop",product)
                            reply=True
                        else:
                            raise ValueError("OUT_OF_ORDER")
                        data=encoded(reply)+b"\n"
                        proc.stdin.write(data)
                        proc.stdin.flush()
                        record("sent",[op,arg if op=="get" else None,data.hex()])
                        if op=="finish":
                            break
                    else:
                        raise ValueError("RPC_LIMIT")
                    proc.stdin.close()
                    require(proc.wait(timeout=15)==0,"CHILD_EXIT")
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
                    proc.stdout.close()
                    if not proc.stdin.closed:
                        proc.stdin.close()
        stage="audit"
        if registered:
            report=deliver(loc,pre,product)
        else:
            report=q16_audit.check_nonfire(loc,pre,product)
        receipt_rows=[parse(row) for row in (loc/"wire.jsonl").read_bytes().splitlines()]
        supplies={}
        for kind,data in receipt_rows:
            if kind=="sent" and data[0]=="get":
                supplies[data[1]]=parse(bytes.fromhex(data[2]))["status"]
        observations=dict(available=pre["catalog"],supplied=supplies,scope=product["S"],
                          inspected=product["I"],unrequested=[u for u in product["S"] if u not in supplies])
        result=dict(run=pre["run"],admission=anchor,entry=entry,result=product,links=links,observations=observations,
                    other_routes=pre.get("other_routes",[]),route=report["route"],audit=report)
        store(output/"run.json",result)
        store(loc/"terminal.json",{"run":digest(encoded(result)),"wire":digest((loc/"wire.jsonl").read_bytes()),
              "meter":digest((loc/"meter.jsonl").read_bytes()),"audit":digest(encoded(report))})
        return result
    except (ValueError,KeyError,OSError,TypeError,subprocess.SubprocessError) as err:
        result={"failure":str(err),"stage":stage,"closed":False,"run":pre["run"]}
        store(loc/"failure.json",result)
        if not (output/"run.json").exists():store(output/"run.json",result)
        return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("entry",choices=("read","evaluate","audit"))
    for name in ("manager","anchor","authority","output"):parser.add_argument(name)
    args=parser.parse_args()
    function={"read":read_entry,"evaluate":evaluate_entry,"audit":q16_audit.inspect_saved}[args.entry]
    result=function(args.manager,args.anchor,args.authority,args.output)
    print(json.dumps(result,ensure_ascii=True))
    return 1 if result.get("failure") or result.get("verdict") in ("VIOLATION","UNCONFIRMED") or result.get("audit",{}).get("verdict") in ("VIOLATION","UNCONFIRMED") else 0


if __name__=="__main__":
    raise SystemExit(main())
