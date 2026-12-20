"""R13 text-role extension; retain pinned R13 files and use the original child RPC."""
import os
import subprocess
from .r13_data import need,encode,parse,digest
from .r13_worker import rpc
from .inquiry_store import isolated
from .text_evidence import checked

def validate(rows,q):
    need(type(q["at"]) is int and rows,"RESPONSE_TIME")
    starts={"pending","expect","demand","undecided"}
    origins={r["id"]:r for r in rows if r["role"]=="demand"}
    for r in rows:
        role=r["role"]
        need(type(r["at"]) is int and r["subject"]==q["scope"] and r["recipient"]==q["recipient"],"RESPONSE_DOMAIN")
        for key in ("target","response","remaining","note"):
            if key in r:need(isinstance(r[key],str) and r[key].strip(),"RESPONSE_WORDS")
        if role=="demand":need(r.get("target") and r.get("response"),"RESPONSE_REQUIRED")
        if role=="partial":need(r.get("remaining"),"RESPONSE_REMAINDER")
        if role=="undecided":need(r.get("note"),"RESPONSE_UNCERTAIN")
        if role in starts and not (role=="undecided" and r["parent"] is not None):
            need(r["parent"] is None,"RESPONSE_ROOT")
        else:
            parent=origins.get(r["parent"])
            need(parent and parent["at"]<r["at"],"RESPONSE_PARENT")


def execute(q):
    rows=checked(q)
    need(all(x["at"]<=q["at"] for x in rows),"FUTURE")
    roles={"pending","expect","demand","defer","answer","withdraw","end"}
    if q.get("response_frame"):
        roles.update(("partial","undecided"))
        validate(rows,q)
    need(all(x["role"] in roles for x in rows),"ROLE")
    header={k:q[k]for k in ("scope","at","recipient")}
    if q.get("response_frame"):header["response_frame"]=1
    data=[header,rows,None]
    p=subprocess.run(isolated("obs.r13_text"),input=b"".join(encode([True,v])+b"\n" for v in data),
                     env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR") if k in os.environ},
                     capture_output=True,timeout=30)
    need(p.returncode==0,"R13_PROCESS")
    log=[parse(x) for x in p.stdout.splitlines()]
    need([i[0] for i in log]==["pre","registered","finish"],"R13_RPC")
    return dict(wire=log,product=log[-1][1],source=digest(encode(rows)))


def child():
    pre=rpc("pre")
    rows=rpc("registered",digest(encode(pre)))
    demands={}
    events=[]
    predictions=[]
    for x in sorted(rows,key=lambda r:r["at"]):
        if x["subject"]!=pre["scope"] or x["recipient"]!=pre["recipient"]:continue
        kind=x["role"]
        if kind=="undecided":
            if x["parent"] is None:
                demands[x["id"]]=["UNDECIDED",x["at"]]
                continue
        if kind=="pending":
            demands[x["id"]]=["PENDING_ONLY",x["at"]]
            continue
        if kind=="expect":
            predictions.append(x["id"])
            continue
        if kind=="demand":
            demands[x["id"]]=["OPEN",x["at"]]
            continue
        if x["parent"] not in demands:continue
        need(demands[x["parent"]][0]!="PENDING_ONLY","NO_RESPONSE_DUTY")
        link=demands[x["parent"]]
        if x["at"]<=link[1] or link[0] not in ("OPEN","DEFERRED","PARTIAL","UNDECIDED"):
            link[0]="CONFLICT"
        else:
            link[0]={"partial":"PARTIAL","undecided":"UNDECIDED","withdraw":"WITHDRAWN","answer":"FULFILLED","defer":"DEFERRED","end":"CLOSED_WITHOUT_ANSWER"}[kind]
        link[1]=x["at"]
        events.append(x["id"])
    outcome=dict(states={k:v[0] for k,v in demands.items()},predictions=predictions,links=events)
    if pre.get("response_frame"):
        outcome["record"]=sorted(rows,key=lambda x:x["at"])
    rpc("finish",outcome)


if __name__=="__main__":
    child()
