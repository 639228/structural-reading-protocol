"""Local 0-13 entry. Draw initialization precedes case intake."""
import argparse
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from .inquiry_store import isolated, load, raw, save, sha
from .r4_store import NORM

def keys(obj,names):
    if not isinstance(obj,dict) or set(obj)!=set(names.split()):
        raise ValueError("fields "+names)

def check(ok):
    if not ok:
        raise ValueError("outside finite contract")

def unique(items):
    return len(items)==len(set(items))

def validate(p):
    keys(p,"request occasion old rows new candidates j")
    j=p["j"]
    keys(j,"対象 版 条件 変数")
    def scope(obj):
        check(obj["対象"] in ("X","Y") and obj["版"] in ("旧稿","現稿","v1") and
              obj["変数"] in ("参照先","時制","歴史的支持","条件") and
              1<=len(obj["条件"])<=2 and unique(obj["条件"]) and (set(obj["条件"])<={"昼","夜"} or (obj["変数"]=="歴史的支持" and set(obj["条件"])<={"行為","目的"})))
    scope(j)
    keys(p["request"],"id 原文 完了")
    original=p["request"]["原文"]
    complete="候補提示" if original=="確認候補を示せ" else "一手" if original=="この判断の次の一手を一つ決めよ" else "記述"
    check(complete==p["request"]["完了"] and (complete!="記述" or re.fullmatch(
        "[XY]の(参照先を(昼夜別に)?説明せよ|用例の時制を確認せよ|歴史的支持を確認せよ)",original)))
    if complete=="記述":
        subject=original[0]
        variable="参照先" if "参照先" in original else "時制" if "用例の時制" in original else "歴史的支持"
        if (j["対象"],j["変数"])!=(subject,variable):
            raise ValueError("request/judgment mismatch")
        if "昼夜別" in original and set(j["条件"])!={"昼","夜"}:
            raise ValueError("request/scope mismatch")
        if p["occasion"]=="更新" and p["old"] and any(p["old"][k]!=j[k] for k in ("対象","版","変数")):
            raise ValueError("request/old-question mismatch")
    check(p["occasion"] in ("形成","更新","次手"))
    if p["old"] is not None:
        o=p["old"]
        keys(o,"対象 版 条件 変数 候補 関係")
        scope(o)
        check(o["関係"] in ("共通","条件別") and unique(o["候補"]) and set(o["候補"])<={"葵","澪","陸"})
    check(len(raw(p))<=16384 and len(p["rows"])<=12 and len(p["new"])<=3 and len(p["candidates"])<=3)
    rows=p["rows"]+p["new"]
    ids=[r[0] for r in rows]
    check(unique(ids))
    for loc,version,kind,line in rows:
        check(version in ("旧稿","現稿","v1") and kind in ("本文","説明","索引","資料発話","R4実比較","後続本文") and
              len(line.encode())<=192 and "\n" not in line)
        if kind in ("説明","索引","資料発話","後続本文"):
            grammar={"説明":r"([XY]は昼夜共通の欄で説明できる|［(昼|夜)］[XY]の判断で[A-Za-z0-9_]{1,24}の説明だけを採用した。)",
                     "資料発話":r"『[XY]は誰か』と(葵|澪|陸)が尋ねた。",
                     "後続本文":r"(葵|澪)は(灯|札)を残した。",
                     "索引":r"((葵|澪)／残す／(灯|札)|灯の色|場面|［(昼|夜)］[XY]の反対資料で(葵|澪|陸)を検討可能。|［(昼|夜)］[XY]の参照欄は[A-Za-z0-9_]{1,24}と同じ欄。|旧稿の[1-3]は現稿の[1-3]に対応する。)"}
            check(re.fullmatch(grammar[kind],line))
    cs=p["candidates"]
    for c in cs:
        keys(c,"id owner 版 対象 条件 手法 箇所 access 依存"+(" 版位置" if "版位置" in c else ""))
        if "版位置" in c:
            keys(c["版位置"],"旧稿 現稿")
            check(c["依存"] and all(type(v) is int and 1<=v<=3 for v in c["版位置"].values()))
        check(c["access"] in ("可","不可") and c["条件"] in ("昼","夜") and c["対象"] in ("X","Y") and
              c["版"] in ("旧稿","現稿","v1") and c["手法"] in ("外在化","過去本文","版対応表","時制欄","条件欄","参照欄","語索引"))
        check(c["owner"]=={"過去本文":"R4","外在化":"R19"}.get(c["手法"],"局所確認"))
        if c["依存"]:
            check(c["依存"] in ids or any(t["箇所"]==c["依存"] and t["手法"]=="版対応表" and not t["依存"] for t in cs))
    check(unique([c["id"] for c in cs]) and unique([tuple(c[k] for k in ("owner","版","対象","条件","手法","箇所")) for c in cs]))
    for token in ids+[c[k] for c in cs for k in ("id","箇所")]+[p["request"]["id"]]:
        check(re.fullmatch("[A-Za-z0-9_]{1,24}",token))

def init(root):
    root.mkdir(parents=True,exist_ok=False)
    (root/"runs").mkdir()
    (root/"authority").mkdir()
    save(root/"draw.json",{"value":secrets.randbits(64),"source":"system-before-intake"})

def resume(root,name,parent,vaults,norm,context):
    from .inquiry_audit import owner_evidence
    source=root/"runs"/parent
    old=load(context)
    receipt=load(source/"owner"/"request.json")
    if receipt.get("context")!=sha(context.read_bytes()):
        raise ValueError("question context not bound to owner request")
    review=owner_evidence(source,vaults)
    if review["verdict"]!="PASS_LIMITED":
        raise ValueError("owner evidence incomplete")
    stop=load(source/"owner"/"r4"/"stop.json")
    basis=stop["basis"]
    old["new"]=[[k+"_"+slot,v,"R4実比較",bytes.fromhex(h).decode().strip()]
                for k,v,slot,h,value in basis if slot in ("A","C")]
    # One follow-up per selection, atomically claim the continuation.
    save(source/"owner"/"follow.json",dict(run=name,question=receipt["context"],basis=basis))
    return execute(root,name,old,norm,version="v8.3.20",_origin=(parent,receipt["context"]))

def execute(root,name,p,norm,*,_origin=None,context=None,version="v8.3.22",candidates=None,entrance="full",previous=None):
    if any(r[2]=="R4実比較" for r in p["rows"]+p["new"]) and _origin is None:
        raise ValueError("R4 evidence needs owner receipt")
    events=[]
    observing=[True]
    def capture(kind,args):
        if observing[0] and kind=="subprocess.Popen":
            events.append(["spawn",args[1]])
        elif observing[0] and kind=="open":
            events.append(["open",str(args[0]),str(args[1])])
    sys.addaudithook(capture)
    try:
        prior=sha(context.read_bytes()) if context is not None else None
        if version == "v8.3.22":
            from .inquiry_transport import execute_row11
            if candidates is None:candidates=Path(__file__).resolve().parents[3]/"runtime"/("row11-"+version)
            check(_origin is None and context is None and candidates is not None)
            result=execute_row11(root,name,p,norm,candidates,entrance,previous)
        else:
            check(version == "v8.3.20" and candidates is None and previous is None and entrance=="full")
            result=_execute(root,name,p,norm,_origin,prior)
    finally:
        observing[0]=False
    save(root/"authority"/(name+".parent.json"),dict(begin="before-intake",events=events,end="child-exited",exit=0))
    return result

def _execute(root,name,p,norm,origin,prior):
    check(re.fullmatch("[A-Za-z0-9_-]{1,48}",name))
    validate(p)
    check(sha(norm.read_bytes())==NORM)
    draw=load(root/"draw.json")["value"]
    run=root/"runs"/name
    run.mkdir()
    if prior: save(run/"prior-context.json",prior)
    save(run/"pre.json",p)
    if origin: save(run/"origin.json",origin)
    records=[]
    op=None
    result=None
    with (run/"meter.jsonl").open("xb") as meter:
        proc=subprocess.Popen(isolated("obs.inquiry_meter"),cwd=run,
             env={k:os.environ[k] for k in ("WINDIR","SYSTEMROOT") if k in os.environ},
             stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=meter)
        try:
            for line in proc.stdout:
                event,value=json.loads(line)
                if event=="pre" and not records:
                    reply=[p,draw]
                elif event=="register" and records and op is None and value==p["occasion"]:
                    op=value
                    save(run/"registration.json",dict(sender="0-17",operation=op,sequence=len(records),norm=NORM))
                    reply="registered"
                elif event=="stop" and records and result is None:
                    result=value
                    reply="stopped"
                else:
                    raise ValueError("wire order")
                records.append([event,value,reply])
                proc.stdin.write(raw(reply)+b"\n")
                proc.stdin.flush()
        finally:
            proc.stdin.close()
            proc.stdout.close()
            rc=proc.wait()
    save(run/"wire.json",records)
    if rc or result is None:
        raise ValueError("worker failed "+str(run))
    save(run/"result.json",result)
    if op is not None: save(run/"dispatch.json",dict(sender="R20-B",operation=op,clause="0-13今回使用部分",norm=NORM))
    save(run/"route.json",[] if op is None else [["0-17",op,NORM],["R20-B",op,"0-13今回使用部分"]])
    save(run/"interval.json",dict(begin="pre",end="stop",children=["obs.inquiry_meter"],owner_calls=[],exit=rc))
    save(root/"authority"/(name+".json"),{f.name:sha(f.read_bytes()) for f in run.iterdir() if f.is_file()}|
         {"draw.json":sha((root/"draw.json").read_bytes())})
    return result

def pairs(items):
    check(unique([k for k,v in items]))
    return dict(items)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("--case",type=Path)
    parser.add_argument("--name")
    parser.add_argument("--norm",type=Path)
    parser.add_argument("--version",choices=("v8.3.20","v8.3.22"),default="v8.3.22")
    parser.add_argument("--candidates",type=Path)
    parser.add_argument("--entrance",choices=("full","row11","field3"),default="full")
    parser.add_argument("--previous")
    a=parser.parse_args()
    if a.case:
        print(raw(execute(a.root,a.name,json.loads(a.case.read_bytes(),object_pairs_hook=pairs),a.norm,version=a.version,candidates=a.candidates,entrance=a.entrance,previous=a.previous)).decode())
    else:
        init(a.root)
