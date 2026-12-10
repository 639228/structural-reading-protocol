"""R0 observations and R1 counterfactuals at the normal ROW 11 entry."""
from pathlib import Path
from contextlib import nullcontext
from unittest.mock import patch
import json
import sys

from obs import inquiry_transport
from obs.inquiry_start import execute, init
from obs.inquiry_audit import assess
from obs.inquiry_store import load, raw, save, sha
from tests_unit8.test_row11_relation import case


def wide():
    p=case()
    p["old"]["条件"]=["昼","夜"]
    return p


def at_night(row,key):
    return [key,*row[1:3],row[3].replace("［昼］","［夜］")]


def force_screen(ids):
    original=inquiry_transport.isolated
    def command(module):
        args=original(module)
        i=args.index("-c")+1
        # Alter only the test child's screening function before executing the real main.
        args[i]=args[i].replace("runpy.run_module(sys.argv.pop(1),run_name='__main__')",
            "import importlib; m=importlib.import_module(sys.argv.pop(1)); "
            "exec("+repr("def cue(p, previous=None):\n    return "+repr(ids))+",m.__dict__); m.main()")
        return args
    return patch.object(inquiry_transport,"isolated",command)


def run(root,inputs,version):
    init(root)
    results=[]
    is_r0=version=="R0"
    norm=next(inputs.glob("*v8.3.21.txt"))
    def trial(name,p,need,*,mode="field3",prev=None,force=None,tweak=None,
              fault=None,r0need=None,r0bad=False,want=None,rel=None,basis=(),held=None):
        with force_screen(force) if force is not None else nullcontext():
            out=execute(root,name,p,norm,candidates=inputs,entrance=mode,version="v8.3.21",previous=prev)
        folder=root/"runs"/name
        journal=folder/"row11-wire.jsonl"
        wire=[json.loads(b) for b in journal.read_bytes().splitlines()]
        if tweak:
            tweak(wire)
            journal.write_bytes(b"".join(raw(r)+b"\n" for r in wire))
            seal=root/"authority"/(name+".json")
            hashes=load(seal)
            hashes[journal.name]=sha(journal.read_bytes())
            seal.write_bytes(raw(hashes))
        audit=assess(folder)
        save(root/"authority"/(name+".audit.json"),audit)
        stages=[r[0] for r in wire]
        packet=wire[1][2]
        got=packet is not None
        errors=audit["violations"]
        expected_need=(r0need if is_r0 and r0need is not None else need)
        ok=got==expected_need and wire[0][1]["optimized"]==sys.flags.optimize
        if is_r0 and r0bad:
            ok=ok and audit["verdict"]=="VIOLATION" and "need" in errors and any("NoneType" in x for x in errors)
        elif fault:
            ok=ok and audit["verdict"]=="VIOLATION" and fault in errors and not any(x.startswith(("invalid-evidence:","seal:")) for x in errors)
        else:
            ok=ok and audit["verdict"]=="PASS_LIMITED" and ("receipt" in stages)==got
            if got: ok=ok and stages.index("receipt")<stages.index("judgment")<stages.index("stop")
        if want and not (is_r0 and r0need): ok=ok and out["state"]==want
        if prev and not is_r0: ok=ok and out.get("retained_relations")=={"event":"独立残差"}
        if rel:
            ok=ok and any(u["relation"]==rel for u in out["use"])
        if basis:
            locs={r["id"] for u in out["use"] for s in u["scope"] for r in s["basis"]}
            ok=ok and set(basis)<=locs
        if held is not None: ok=ok and out["held"]==held
        result=dict(id=name,passed=bool(ok),entrance=mode,previous=prev,received=got,stages=stages,
                    worker_optimize=wire[0][1]["optimized"],state=out["state"],cells=out["reference_cells"],
                    use=out["use"],held=out["held"],retained=out.get("retained_relations"),audit=audit)
        results.append(result)
        if not ok: print("FAILED",name,result,flush=True)
        return out

    p=wide()
    nightlink=at_night(p["rows"][0],"nightlink")
    nightpos=at_night(p["rows"][3],"nightpos")
    event=p["new"][0]
    p["rows"] += [event,nightlink]
    p["new"]=[nightpos]
    for mode in ("full","row11","field3"):
        trial("night-position-"+mode,p,False,mode=mode,r0bad=True,want="維持")
    p=wide()
    p["rows"].append(event)
    p["new"]=[nightlink]
    trial("night-link",p,False,r0need=True,want="維持")
    p=wide()
    p["rows"][0]=nightlink
    trial("night-only-event",p,False,r0need=True)
    p["new"]=[p["rows"].pop(1)]
    p["rows"].append(event)
    trial("night-only-explanation",p,False,r0need=True,want="維持")
    p=wide()
    trial("day-prior",p,True,want="独立残差",rel="独立残差")
    p["rows"]+=p["new"]; p["new"]=[nightlink]
    trial("previous-night-link",p,False,prev="day-prior",r0need=True,want="維持")

    if not is_r0:
        joined=["join","現稿","本文","Xの参照欄は昼夜で共通する。"]
        p=wide(); daypos=p["rows"].pop(3);p["rows"]+=[event,nightlink];p["new"]=[daypos]
        trial("separate-day-position",p,True,rel="独立残差",basis=["link","pos2"])
        # The outside link has a concrete path through X's common column to the day question.
        p=wide();p["rows"][0]=nightlink
        p["rows"][2]=at_night(p["rows"][2],"npos1");p["rows"][3]=nightpos
        p["rows"].append(joined)
        trial("joined-relevant",p,True,rel="独立残差",basis=["join","nightlink","npos1","nightpos"])
        for name,row in [("foreign-target",["join","現稿","本文","Yの参照欄は昼夜で共通する。"]),
                         ("foreign-edition",["join","旧稿","本文",joined[3]])]:
            p["rows"][-1]=row
            trial(name,p,False)
        p=wide();p["rows"]+=[event,joined];p["new"]=[nightpos]
        trial("joined-without-path",p,False,want="維持")
        p["rows"].pop()
        trial("separate-without-path",p,False,want="維持")
        p=wide();p["rows"][-1][3]="旧稿の1は現稿の3に対応する。"
        trial("unresolved-after-receipt",p,True,rel="関係未識別",held=["event"])
        for common in (False,True):
            for relevant in (False,True):
                p=wide()
                p["rows"].pop()  # old mapping is not supplied
                p["rows"] += [event,nightlink,at_night(p["rows"][2],"npos1"),nightpos]
                if common: p["rows"].append(joined)
                mapping="旧稿の1は現稿の2に対応する。" if relevant else "旧稿の3は現稿の3に対応する。"
                p["new"]=[["mapping","現稿","索引",mapping]]
                trial("matrix-"+str(int(common))+"-"+str(int(relevant)),p,relevant,
                      want="独立残差" if relevant else "維持",
                      basis=(["join","nightlink","npos1","nightpos"] if common else ["link","pos1","pos2"]) if relevant else ())
        p=wide()
        p["rows"]=[r for r in p["rows"] if r[0]!="exp"]
        trial("no-explanation-yet",p,True,rel="関係未識別",held=["event"])
        p=wide();p["rows"].append(["own","現稿","本文","［昼］Xの参照根拠はXの欄である。"])
        trial("conflicting-source-links",p,True,rel="関係未識別",held=["event"])
        p=wide()
        p["rows"]=[["day","現稿","本文","［昼］Xは葵を指す。"],["night","現稿","本文","［夜］Xは澪を指す。"],
                   ["layout","現稿","本文","Xの参照欄は昼夜で分かれる。"]]
        p["new"]=[["conflict","現稿","本文","［夜］Xは澪を指さない。"]]
        trial("separate-night-conflict",p,False)
        p["rows"][-1]=joined
        trial("joined-night-conflict",p,True,rel="共通欄矛盾")
        trial("required-no-packet",wide(),False,force=[],fault="missing-delivery")
        trial("required-no-receipt",wide(),True,tweak=lambda w:w.__setitem__(slice(None),[r for r in w if r[0]!="receipt"]),fault="missing-receipt")
        p=wide();p["rows"].append(event);p["new"]=[nightlink]
        trial("forced-unnecessary",p,True,force=["event"],fault="unnecessary-delivery")
        original=inquiry_transport.fetch
        def odd_range(*args):
            packet=original(*args)
            packet["section"]["line_end"]-=2
            return packet
        with patch.object(inquiry_transport,"fetch",odd_range):
            trial("unlisted-range",wide(),True,fault="body-range-or-digest")
    save(root/"results.json",results)
    print(version,len(results),sum(r["passed"] for r in results),flush=True)
    return all(r["passed"] for r in results)

if __name__=="__main__":
    sys.exit(0 if run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]) else 1)
