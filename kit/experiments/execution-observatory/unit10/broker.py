import sys
sys.dont_write_bytecode = True
"""Single-operation finite broker. Only exclusive file writes on Windows."""
from pathlib import Path
import argparse,os,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from wire import decode,encode,digest,pack,exclusive,launch,process
from supply import supply

def read(p):
    return decode(Path(p).read_bytes())

def public(r):
    return {k:v for k,v in r.items() if k!="object"}

def authorize(loc):
    env=read(loc["authority"])
    dom=read(loc["domains"])
    if digest(encode(env))!=loc["pinned"] or digest(encode(dom))!="3261f327200935b00b3e33313321af1d27169ffdefc9aad96fdadbc25ddab34a":
        raise ValueError("fixed request")
    if set(env)!={"queries","routes","scope","history_index"}:raise ValueError("extra input")
    if len({r["slot"] for r in env["routes"]})!=len(env["routes"]):raise ValueError("duplicate_slot")
    if any(q["arguments"].get("member") in ("novelty","peer_recheck","sentence_history") for q in env["queries"]):
        raise ValueError("unsupported")
    return env,dom

def collect(r,store):
    v=dict(route=public(r),status=r["state"],bytes=None,sha256=None)
    if r["state"]=="available":
        oid=r["object"]
        if not re.fullmatch("[0-9a-f]{64}",oid):raise ValueError("object id")
        p=(store/oid).resolve()
        if p.parent!=store.resolve():raise ValueError("store escape")
        b=p.read_bytes()
        if digest(b)!=oid:raise ValueError("store content")
        v.update(bytes=pack(b),sha256=oid)
    return v

def deliver(raw,loc,external,out):
    # Input prefix is immutable bytes, before any receipt fields exist.
    pure=encode(raw)
    frame=dict(action="receive",location=loc,raw=decode(pure),external=external)
    answer,cli=launch("audit.py",frame,out)
    if answer["target"]!="R17" or answer["body"]!=digest(pure) or answer["token"]!=raw["token"]:
        raise ValueError("receipt target")
    raw["receipt_cli"]=cli
    raw["delivered_audit"]=answer
    key=dict(target="R17",token=raw["token"],seal=raw["seal"],stage=raw["claim"]["admission"],
        body=digest(pure),audit=digest(encode(answer)),verdict=answer["assessment"]["verdict"])
    raw["tail"]=[dict(kind="ack",data=key),dict(kind="close",data=key.copy())]

def execute(loc,out,observer=None):
    out=Path(out)
    token=loc["token"]
    if not re.fullmatch("[0-9a-zA-Z_-]{1,80}",token):raise ValueError("token")
    env,dom=authorize(loc)
    rules=supply(HERE.parents[2])
    seal=digest(encode([env,dom,rules]))
    out.mkdir(exist_ok=True,parents=True)
    ident=out/(token+".identity")
    try:
        exclusive(ident,encode(dict(seal=seal)))
    except FileExistsError:
        if read(ident)!={"seal":seal}:return dict(notification="CONFLICT")
        if (out/"receipt.json").is_file() and (out/"raw.json").is_file():
            receipt=read(out/"receipt.json")
            if receipt["raw"]==digest((out/"raw.json").read_bytes()) and receipt["seal"]==seal:
                return dict(notification="REUSED",raw=receipt["raw"])
        return dict(notification="INCOMPLETE")
    raw=dict(token=token,seal=seal,broker=process(__file__),trace=[],rules=rules,gaps=[],complete=False)
    def event(k,data):
        raw["trace"].append(dict(kind=k,data=data))
    def access(r,kind):
        reply=collect(r,Path(loc["store"]))
        event(kind,dict(actor="reader" if kind=="read" else "broker",reply=reply))
        return reply
    routes=env["routes"]
    after=[r for r in routes if r["phase"]=="after"]
    common=dict(queries=env["queries"],domains=dom,routes=list(map(public,after)),
                scope=env["scope"],history_index=env["history_index"],rules=rules)
    def call(stage,**kwargs):
        answer,log=launch("worker.py",dict(common,stage=stage,**kwargs),out)
        event(stage,log)
        return answer["result"]
    def link(stage):
        return dict(stage=stage,target="R17",token=token,seal=seal)
    def register(stage,promoting=False):
        n=token+(".promotion" if promoting else "."+stage+".registration")
        try:
            exclusive(out/n,encode(link(stage)))
        except OSError as error:
            failure=dict(link(stage),destination=n,exception=type(error).__name__,attempt="refused",
                         codes={k:getattr(error,k) for k in ("winerror","errno") if getattr(error,k,None)!=None})
            event("promote_refused" if promoting else "register_refused",failure)
            return False
        if promoting:event("promote",link(stage))
        else:
            event("register",link(stage))
            event("start",link(stage))
        return True
    required=bool(env["queries"])
    before=[access(r,"current") for r in routes if required and r["phase"]=="before"]
    checked=[access(r,"certificate") for r in after if required and r["visibility"]=="certified"]
    decision=call("entry",before=before,checked=checked)
    initial=stage=decision["mode"]
    refused=False
    if stage!="NONE" and not register(stage):
        stage="NONE"
        refused=True
    if not refused and decision["probe"]:
        extra=[access(r,"probe_read") for r in after if r["slot"] in decision["probe"]]
        decision=call("probe",before=before,checked=checked+extra)
        if stage=="CANDIDATE" and decision["mode"]=="DIRECT":
            if register("PROMOTED",True):stage="PROMOTED"
            else:refused=True
    save=decision["save"] if not refused else []
    answers={}
    if refused:
        answers={q["id"]:dict(disposition="incomplete",answer=None,limits={},witnesses=[]) for q in env["queries"]}
    elif required:
        if save:
            b=encode(save)
            exclusive(out/"ledger.json",b)
            event("commit",dict(bytes=pack(b),sha256=digest(b)))
        event("boundary",env["scope"])
        replies=[access(r,"read") for r in after]
        if save:
            b=(out/"ledger.json").read_bytes()
            m=dict(slot="ledger",phase="after",state="available",visibility="certified",kind="extract",edition="R2",source="registered-store",locator="commit")
            result=dict(route=m,bytes=pack(b),sha256=digest(b),status="available")
            event("ledger",dict(actor="reader",reply=result))
            replies.append(result)
        answers=call("reader",replies=replies)
        for k in decision["limit"]:event("limit",k)
    residual={k:v["disposition"] for k,v in answers.items()}
    raw["claim"]=dict(admission=stage,answers=answers,saved_atoms=len(save),necessary=initial!="NONE",
        important=bool(decision["save"] or decision["limit"]),success=bool(required and not refused and all(s=="restored" for s in residual.values())),
        loss="limited_loss" in residual.values())
    event("stop",dict(link(stage),residual=residual,status="INCOMPLETE_REFUSED" if refused else "STOPPED"))
    raw["complete"]=True
    if stage!="NONE":
        external=observer() if observer and refused else None
        event("dispatch",dict(link(stage),origin="R20-B"))
        try:deliver(raw,loc,external,out)
        except (ChildProcessError,ValueError,OSError) as exc:
            raw.update(delivery_failure=str(exc),tail=[])
    body=encode(raw)
    try:
        exclusive(out/"raw.json",body)
        exclusive(out/"receipt.json",encode(dict(seal=seal,raw=digest(body))))
    except OSError as exc:
        fallback=out.parent/(out.name+"_recovery")
        fallback.mkdir()
        exclusive(fallback/"raw.json",body)
        exclusive(fallback/"failure.json",encode(dict(error=str(exc),notification="INCOMPLETE")))
        return dict(notification="INCOMPLETE")
    return dict(notification="REFUSED" if refused else "INCOMPLETE" if "delivery_failure" in raw else "COMPLETED",stage=stage)



def retain_text(root,ticket,spec,pin,*,history_reader=None):
    """Pin a judgment-specific domain before any storage operation."""
    from obs.text_evidence import receive,stamp
    from obs.update_audit import audit_scoped_change
    if stamp(spec)!=pin or spec["ticket"]!=stamp(ticket) or not spec["question"].strip():raise ValueError("domain")
    if history_reader is None:
        snapshot=receive(ticket,"U9",audit_scoped_change)["s2"]
    else:
        # Only the host can resolve a sealed list of audited results. No reader-supplied snapshot.
        if spec.get("basis")!="audited-history/1":raise ValueError("scope source")
        snapshot=history_reader(ticket)
    if stamp(snapshot)!=spec["state"]:raise ValueError("state")
    if not all(k.strip() and type(x["write"])==type(x["needed"])==bool for k,x in spec["fields"].items()):
        raise ValueError("keys")
    root.mkdir(exist_ok=False)
    exclusive(root/"authority.json",encode(spec))
    req=dict(stage="scope-entry/2",spec=spec,policy=pin,snapshot=snapshot)
    out,log=launch("worker.py",req,root)
    exclusive(root/"entry.json",encode(log))
    hashes={}
    for key,decision in out["result"]["decisions"].items():
        if decision=="RETAIN":
            data=encode(out["result"]["payload"][key])
            exclusive(root/digest(key.encode()),data)
            hashes[key]=digest(data)
        if decision=="COVERED":hashes[key]=spec["fields"][key]["fallback"]
    bundle=dict(policy=pin,hashes=hashes,decisions=out["result"]["decisions"],entry=log["output_sha"])
    exclusive(root/"seal.json",encode(bundle))
    return digest(encode(bundle))


def restore_text(root,pin,seal,external,expired=False):
    spec=read(root/"authority.json")
    bound=read(root/"seal.json")
    if digest(encode(bound))!=seal or digest(encode(spec))!=bound["policy"] or pin!=bound["policy"]:
        raise ValueError("authority changed")
    objects={}
    for k,mode in bound["decisions"].items():
        if mode=="RETAIN":
            try:objects[k]=read(root/digest(k.encode()))
            except (OSError,ValueError):pass
        if mode=="COVERED" and k in external:objects[k]=external[k]
    reader=dict(stage="scope-read/2",spec=spec,policy=pin,decisions=bound["decisions"],
                objects=objects,hashes=bound["hashes"],expired=expired)
    out,log=launch("worker.py",reader,root)
    exclusive(root/"reader.json",encode(log))
    frame=dict(action="scope-audit/2",reader=log,entry=read(root/"entry.json"),seal=bound,
               authority=pin,seal_hash=seal,expired=expired)
    audit,record=launch("audit.py",frame,root)
    exclusive(root/"audit.json",encode(record))
    if audit["verdict"]!="PASS_LIMITED":raise ValueError("boundary audit")
    return dict(values=out["result"],audit=audit)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--location",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    sys.stdout.buffer.write(encode(execute(read(args.location),args.out)))
