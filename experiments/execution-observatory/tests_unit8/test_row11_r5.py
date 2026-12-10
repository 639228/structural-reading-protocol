"""Independent chronological fixtures for the two finite ROW 11 history tables."""
import json
import sys
import traceback
from copy import deepcopy
from pathlib import Path

from obs.inquiry_start import init
from obs.inquiry_store import load, raw, save, sha
from tests_unit8.test_row11_r2 import JOIN, SPLIT, bridge, measure
from tests_unit8.test_row11_r3 import ASIDE, HELD, LIVE, index, own, position

DAY, NIGHT = "昼", "夜"
BOTH = [DAY, NIGHT]
CONFLICT, CHECK = "共通欄矛盾", "共通欄確認"


def need(ok, label):
    if not ok:
        raise ValueError(label)


def direct():
    p = bridge(True)
    p["rows"].remove(JOIN)
    return p


def joint(confirmation=False):
    p = direct()
    p["rows"] = [JOIN, ["day1","現稿","本文","［昼］Xは葵を指す。"],
                 ["day2","現稿","本文","［昼］Xは澪を指さない。" if confirmation else "［昼］Xは澪を指す。"],
                 ["night","現稿","本文","［夜］Xの候補欄に陸がある。" if confirmation else "［夜］Xは澪を指す。"]]
    p["new"] = []
    return p


def corrupt(kind):
    def damage(run,out):
        if kind in ("path_history","joint_history"):
            filename = "protocol.json"
            protocol = load(run/filename)
            protocol["previous"][kind][0]["origin_run"] = run.name
            (run/filename).write_bytes(raw(protocol))
            return [filename]
        if kind == "retained":
            out["retained_relations"] = {"event":HELD}
            prior = load(run/"protocol.json")["previous"]
            out["retained_scopes"] = prior["scopes"]
        elif kind == "origin":
            out["reused_paths"][0]["origin_run"] = run.name
        elif kind == "basis":
            out["reused_paths"][0]["basis"][0]["time"] = "incoming"
        elif kind == "forced":
            pass  # Rebind the actual forced child's output and journal.
        else:
            raise ValueError(kind)
        (run/"result.json").write_bytes(raw(out))
        for name in ("stderr.log","row11-wire.jsonl"):
            rows = [json.loads(line) for line in (run/name).read_bytes().splitlines()]
            for r in rows:
                if r[:2] == ["return","operate"]:
                    r[2] = sha(raw(out))
                if r[0] == "stop":
                    r[1] = out
            (run/name).write_bytes(b"".join(raw(r)+b"\n" for r in rows))
        return ["result.json","stderr.log","row11-wire.jsonl"]
    return damage


class Chain:
    def __init__(self,root,inputs,mode,p):
        init(root)
        self.root, self.inputs, self.mode, self.pre = root,inputs,mode,deepcopy(p)
        self.runs = []

    def step(self,j,packet,additions=(),*,fault=None):
        p = deepcopy(self.pre)
        prior = self.runs[-1] if self.runs else None
        if prior:
            p.update(rows=prior["result"]["confirmed"],new=list(additions))
        p["j"]["条件"] = list(j)
        name = "t"+str(len(self.runs)+1)
        r = measure(self.root,self.inputs,name,p,self.mode,prior["id"] if prior else None,
                    fault=="forced",corrupt(fault) if fault else None)
        self.runs.append(r)
        need(r["optimized"] == sys.flags.optimize and r["packet"] == packet and
             bool(r["result"]["use"]) == packet and ("judge" in r["calls"]) == packet and
             bool(r["receipt"]) == packet, (name,"transport"))
        if packet:
            need(r["receipt"]["sha256"] == "c33da28539b5b196232c16221a9ebea652c47b80e305cfbe3c68af7fd4da69a9"
                 and r["receipt"]["bytes"] == 1308, "original text")
        errors = r["audit"]["violations"]
        need(not any(e.startswith(("seal:","invalid-evidence:")) for e in errors),errors)
        if fault:
            expected = {"path_history":"previous-history-binding","joint_history":"previous-history-binding",
                        "forced":"missing-delivery","retained":"current-retained-relations",
                        "origin":"reused-path-origin","basis":"reused-path-origin"}[fault]
            need(r["audit"]["verdict"] == "VIOLATION" and expected in errors, (name,errors))
            if fault=="retained":
                need("current-retained-scopes" in errors,errors)
        else:
            need(r["audit"]["verdict"] == "PASS_LIMITED",(name,r["audit"]))
        return r["result"]


def span(out,side):
    return next(s for s in out["use"][0]["scope"] if s["condition"]==side)


def restored(out,origins):
    wanted = []
    refs = []
    for name,old,side,applied in origins:
        s = span(old,side)
        refs.append(dict(event_id="event",origin_run=name,applied_path=applied,**s))
        wanted.append(s)
    order = lambda r:r["condition"]
    need(out["state"]=="維持" and out["use"]==[],"reuse state")
    need(sorted(out["reused_paths"],key=order)==sorted(refs,key=order),"origin or basis")
    need(sorted(out["retained_scopes"]["event"],key=order)==sorted(wanted,key=order),"active scope")
    need(out["retained_relations"]=={"event":LIVE if any(s["relation"]==LIVE for s in wanted) else HELD},
         "active aggregate")


def run(root,inputs):
    root.mkdir()
    cases=[]
    def case(label,fixture,scenario,mode="field3"):
        chain=Chain(root/label,inputs,mode,fixture)
        error=None
        try:
            scenario(chain)
        except Exception:
            error=traceback.format_exc()
            print(label,error,flush=True)
        cases.append(dict(id=label,passed=error is None,error=error,runs=chain.runs))

    def roundtrip(c,*,add=ASIDE,all_sides=False,reverse=False,fault=None):
        a=c.step([DAY],True)
        b=c.step([NIGHT],True,[add])
        d=c.step(BOTH if all_sides else [DAY],False,fault=fault)
        if fault:
            return
        wanted=[("t1",a,DAY,"direct")]
        if all_sides:
            wanted.append(("t2",b,NIGHT,"direct"))
        restored(d,wanted)
        if reverse:
            need(span(a,DAY)["relation"]!=span(b,NIGHT)["relation"],"opposed judgments")
            h=c.runs[-1]["previous"]["path_history"]
            need(dict(event_id="event",origin_run="t2",**span(b,NIGHT)) in h,"off-target hold")
            restored(c.step([NIGHT],False),[("t2",b,NIGHT,"direct")])

    for mode in ("full","row11","field3"):
        case("direct-"+mode,direct(),roundtrip,mode)
    for side in BOTH:
        p=direct()
        p["rows"].append(own(side))
        case("reversal-"+("day" if side==DAY else "night"),p,lambda c:roundtrip(c,reverse=True))
    case("both",direct(),lambda c:roundtrip(c,all_sides=True))
    case("aside",direct(),roundtrip)
    case("equivalent-position",direct(),lambda c:roundtrip(c,add=position(DAY,2)))

    def changed(c,add,missing=False,forced=False):
        a=c.step([DAY],True)
        if missing:
            need(a["use"][0]["scope"]==[],"insufficient")
        c.step([NIGHT],True,[add])
        o=c.step([DAY],not forced,fault="forced" if forced else None)
        if not forced:
            s=span(o,DAY)
            need(s["path"]=="direct" and s["relation"]==(LIVE if missing else HELD)
                 and add[0] in {v["id"] for v in s["basis"]},"needed reevaluation")
        if missing:
            need(all(r["condition"]!=DAY for r in c.runs[-1]["previous"]["path_history"]),"empty scope promoted")
    for row in (own(DAY),position(DAY,3),index(1,3)):
        case("changed-"+row[0],direct(),lambda c:changed(c,row))
    p=direct()
    missing=next(r for r in p["rows"] if r[0]=="pos2")
    p["rows"].remove(missing)
    case("filled",p,lambda c:changed(c,missing,True))

    def switch(c,competing=False,split=True):
        a=c.step(BOTH,True)
        b=c.step([DAY],True,[own(NIGHT)] if competing else [])
        need(span(b,NIGHT)["path"]=="bridge" and span(b,NIGHT)["relation"]==(HELD if split else LIVE),"bridge")
        o=c.step(BOTH,competing)
        h=c.runs[-1]["previous"]["path_history"]
        for origin,source in (("t1",a),("t2",b)):
            need(dict(event_id="event",origin_run=origin,**span(source,NIGHT)) in h,"distinct paths")
        if competing:
            s=span(o,NIGHT)
            need(s["path"]=="direct" and s["relation"]==HELD and "own" in {v["id"] for v in s["basis"]},"direct competition")
        else:
            restored(o,[("t2",b,DAY,"direct"),("t1",a,NIGHT,"direct")])
    for name,competing,split in (("split-return",False,True),("own-return",True,True),("new-bridge",False,False)):
        p=bridge(True)
        if split: p["rows"].append(SPLIT)
        case(name,p,lambda c:switch(c,competing,split))

    def sufficient(c):
        a=c.step([DAY],True)
        o=c.step(BOTH,False)
        restored(o,[("t1",a,DAY,"direct"),("t1",a,NIGHT,"direct")])
    case("bridge-cross-use",bridge(True),sufficient)
    def shrink(c):
        a=c.step(BOTH,True)
        o=c.step([DAY],False)
        restored(o,[("t1",a,DAY,"direct")])
        need(o["retained_relations"]=={"event":HELD} and any(
            r["condition"]==NIGHT and r["relation"]==LIVE for r in c.runs[-1]["previous"]["path_history"]),"shrink")
    p=direct()
    p["rows"].append(own(DAY))
    case("shrink-held",p,shrink)

    def joined(c,add=(),changed=False,fault=None):
        c.step([DAY],False)
        b=c.step([NIGHT],True,[ASIDE])
        u,=b["use"]
        need(u["relation"]==(CHECK if changed else CONFLICT) and u["reevaluate"]==[DAY],"initial joint")
        c.step([DAY],False,add)
        o=c.step([NIGHT],changed,fault=fault)
        if fault: return
        if changed:
            need(o["use"][0]["relation"]==CONFLICT and "newday" in
                 {r["id"] for r in span(o,DAY)["basis"]},"joint change")
        else:
            need(o["state"]=="未識別" and o["use"]==[] and o["reused_joint"]==[
                dict(event_id="join",trigger_side=NIGHT,far_side=DAY,origin_run="t2",relation=CONFLICT,
                     basis=span(b,DAY)["basis"])],"joint origin")
        rec,=c.runs[-1]["previous"]["joint_history"]
        need(rec["origin_run"]=="t2" and [x["id"] for x in rec["examined_operands"]]==["join","day1","day2","night"],
             "joint operands")
    for mode in ("full","row11","field3"):
        case("joint-"+mode,joint(),joined,mode)
    case("joint-aside",joint(),lambda c:joined(c,[["other",*ASIDE[1:]]]))
    case("joint-copy",joint(),lambda c:joined(c,[["copy","現稿","本文","［昼］Xは葵を指す。"]]))
    case("joint-change",joint(True),lambda c:joined(c,[["newday","現稿","本文","［昼］Xは澪を指す。"]],True))
    def directions(c):
        a=c.step(BOTH,True)
        need(a["use"][0]["relation"]==CONFLICT,"aggregate")
        c.step(BOTH,False)
        h=c.runs[-1]["previous"]["joint_history"]
        need({(r["trigger_side"],r["far_side"],r["relation"]) for r in h}==
             {(NIGHT,DAY,CONFLICT),(DAY,NIGHT,CHECK)},"direction-specific status")
    p=joint()
    p["rows"].append(["nightno","現稿","本文","［夜］Xは葵を指さない。"])
    case("joint-directions",p,directions)
    for fault in ("path_history","retained","origin","basis"):
        p=direct()
        p["rows"].append(own(NIGHT))
        case("fault-"+fault,p,lambda c:roundtrip(c,fault=fault))
    case("fault-joint-history",joint(),lambda c:joined(c,fault="joint_history"))
    case("fault-delivery",direct(),lambda c:changed(c,own(DAY),forced=True))
    save(root/"results.json",cases)
    print(len(cases),"scenarios,",sum(len(r["runs"]) for r in cases),"runs,",sum(r["passed"] for r in cases),"passed")
    return all(r["passed"] for r in cases)


if __name__=="__main__":
    sys.exit(0 if run(*map(Path,sys.argv[1:])) else 1)
