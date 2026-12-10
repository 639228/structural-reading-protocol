"""ROW 11 relation transitions through the normal entry and independent audit."""
import json
import sys
from pathlib import Path
from contextlib import nullcontext
from obs.inquiry_start import execute, init
from obs.inquiry_audit import assess
from obs.inquiry_store import load, raw, save, sha
from tests_unit8.test_row11_scope import wide, at_night, force_screen

JOIN = ["join", "現稿", "本文", "Xの参照欄は昼夜で共通する。"]
SPLIT = ["split", "現稿", "本文", "Xの参照欄は昼夜で分かれる。"]
ANSWER = ["answer", "現稿", "本文", "［昼］Xは葵を指す。"]

def bridge(mixed=False):
    p = wide()
    night = [at_night(p["rows"][i], "night"+p["rows"][i][0]) for i in (0, 2, 3)]
    if not mixed:
        p["rows"] = [p["rows"][1], p["rows"][4]]
    p["rows"] += [*night, JOIN]
    return p

def measure(root, inputs, name, p, mode="field3", prev=None, forced=False, damage=None):
    norm = next(inputs.glob("*v8.3.21.txt"))
    with force_screen([]) if forced else nullcontext():
        out = execute(root, name, p, norm, version="v8.3.21", entrance=mode,
                      candidates=inputs, previous=prev)
    run = root/"runs"/name
    if damage:
        seal = root/"authority"/(name+".json")
        hashes = load(seal)
        changed = damage(run, out)
        for filename in changed:
            hashes[filename] = sha((run/filename).read_bytes())
        seal.write_bytes(raw(hashes))
    audit = assess(run)
    wire = [json.loads(line) for line in (run/"row11-wire.jsonl").read_bytes().splitlines()]
    calls = [r[1] for r in (json.loads(line) for line in (run/"stderr.log").read_bytes().splitlines()) if r[0]=="call"]
    return dict(id=name, mode=mode, previous=load(run/"protocol.json")["previous"],
                input=p, screen=wire[1][1], packet=wire[1][2] is not None,
                stages=[r[0] for r in wire], receipt=next((r[1] for r in wire if r[0]=="receipt"),None),
                result=load(run/"result.json"), calls=calls, audit=audit,
                optimized=wire[0][1]["optimized"])

def trace_damage(run, out):
    with (run/"stderr.log").open("ab") as f:
        f.write(raw(["call","related_layout",sha(raw(out))])+b"\n")
    return ["stderr.log"]

def result_damage(run, out):
    out.update(state="独立残差", relations={"event":"独立残差"}, residual=["event"])
    (run/"result.json").write_bytes(raw(out))
    # Bind stop and operate-return to the altered result so neither can stand in
    # for the independent unreceived-determination check.
    changed = ["result.json"]
    for filename in ("stderr.log","row11-wire.jsonl"):
        path = run/filename
        records = [json.loads(line) for line in path.read_bytes().splitlines()]
        for row in records:
            if row[:2]==["return","operate"]: row[2]=sha(raw(out))
            if row[0]=="stop": row[1]=out
        path.write_bytes(b"".join(raw(r)+b"\n" for r in records))
        changed.append(filename)
    return changed

def run(root, inputs):
    init(root)
    records = []
    def trial(name, p, state, packet, *, mode="field3", prev=None, confirm=None,
              damage=None, violation=None, forced=False):
        r = measure(root,inputs,name,p,mode,prev,forced,damage)
        out = r["result"]
        errors = r["audit"]["violations"]
        checks = dict(state=out["state"]==state, packet=r["packet"]==packet,
                      old=out["old"]==p["old"], optimize=r["optimized"]==sys.flags.optimize,
                      legacy=("related_layout" in r["calls"])==(damage is trace_damage),
                      use=(bool(out["use"])==packet),
                      screen=bool(r["screen"])==packet,
                      stages=(("receipt" in r["stages"])==packet and ("judge" in r["calls"])==packet))
        if packet:
            checks["receipt"]=r["receipt"]["sha256"]=="c33da28539b5b196232c16221a9ebea652c47b80e305cfbe3c68af7fd4da69a9"
            checks["order"]=r["stages"].index("receipt") < r["stages"].index("judgment") < r["stages"].index("stop")
        if violation:
            checks["diagnosis"]=r["audit"]["verdict"]=="VIOLATION" and violation in errors and not any(
                e.startswith(("invalid-evidence:","seal:")) for e in errors)
        else:
            checks["diagnosis"]=r["audit"]["verdict"]=="PASS_LIMITED"
        if prev:
            earlier=root/"runs"/prev/"result.json"
            checks["history"]=r["previous"]["name"]==prev and r["previous"]["sha256"]==sha(earlier.read_bytes())
        if confirm: checks["meaning"]=confirm(r)
        r.update(checks=checks,passed=all(checks.values()))
        records.append(r)
        if not r["passed"]: print("FAILED",name,checks,errors,flush=True)
        return r

    def conflict(r, mixed=False):
        o = r["result"]
        spans = {s["condition"]:s for s in o["use"][0]["scope"]}
        p = r["input"]
        by_id = {row[0]:dict(id=row[0],edition=row[1],time=t,sha256=sha(raw(row)))
                 for t,rows in (("PRE",p["rows"]),("incoming",p["new"])) for row in rows}
        night = spans["夜"]
        coords = {row["id"]:row for row in night["basis"]}
        needed = {"join","split","nightlink"}
        if "resend" in by_id: needed.add("resend")
        ok = (night["relation"]=="関係未識別" and night["path"]=="bridge" and
              all(coords.get(k)==by_id[k] for k in needed) and "event" not in o.get("retained_relations",{}))
        if mixed:
            day = spans["昼"]
            ok = (ok and day["relation"]=="独立残差" and day["path"]=="direct" and
                  by_id["link"] in day["basis"] and o["relations"]=={"event":"独立残差"}
                  and o["residual"]==["event"] and not o["held"])
        else:
            ok = ok and set(spans)=={"夜"} and o["held"]==["event"] and not o["residual"]
        return ok

    def continued(mixed, additions):
        p = bridge(mixed)
        p["rows"] += p["new"]
        p["new"] = additions
        return p

    independent=lambda r:r["result"].get("residual")==["event"]
    prior=trial("prior",bridge(),"独立残差",True,confirm=independent)
    for mode in ("full","row11","field3"):
        trial("change-"+mode,continued(False,[SPLIT]),"関係未識別",True,
              mode=mode,prev=prior["id"],confirm=conflict)
    resend=["resend",*JOIN[1:]]
    for name,row in (("other-edition",["split","旧稿",*SPLIT[2:]]),
                     ("other-target",["foreign","v1","本文","Yの参照欄は昼夜で分かれる。"]),
                     ("other-target-known",["known","旧稿","本文","Yの参照欄は昼夜で分かれる。"]),
                     ("known-common",resend)):
        trial(name,continued(False,[row]),"維持",False,prev="prior",
              confirm=lambda r:r["result"].get("retained_relations")=={"event":"独立残差"})
    trial("resend-and-split",continued(False,[resend,SPLIT]),"関係未識別",True,prev="prior",confirm=conflict)
    trial("other-target-relevant",continued(False,[["event2","現稿","本文","Yの参照欄は昼夜で分かれる。"]]),
          "独立残差",True,prev="prior",confirm=lambda r:r["result"]["relations"]=={"event2":"独立残差"} and
          r["result"]["retained_relations"]=={"event":"独立残差"})
    for mixed,name,state in ((False,"coexist","関係未識別"),(True,"mixed-coexist","独立残差")):
        p=bridge(mixed)
        p["rows"].append(SPLIT)
        trial(name,p,state,True,confirm=lambda r:conflict(r,mixed))
    p=continued(False,[SPLIT])
    p["rows"]+=p["new"]
    p["new"]=[]
    trial("coexist-all-pre",p,"関係未識別",True,confirm=conflict)
    trial("mixed-prior",bridge(True),"独立残差",True,confirm=independent)
    trial("mixed-change",continued(True,[SPLIT]),"独立残差",True,prev="mixed-prior",confirm=lambda r:conflict(r,True))
    p=continued(True,[SPLIT])
    p["rows"]+=p["new"]
    p["new"]=[["aside","現稿","索引","灯の色"]]
    held_scopes=load(root/"runs/mixed-change/result.json")["use"][0]["scope"]
    trial("mixed-carry",p,"維持",False,prev="mixed-change",confirm=lambda r:
          r["result"]["retained_scopes"]=={"event":held_scopes} and r["result"]["retained_relations"]=={"event":"独立残差"})
    trial("mixed-pre-first-assessment",p,"独立残差",True,confirm=lambda r:conflict(r,True))
    p=wide()
    p["rows"][0][3]="［昼］Xの参照根拠はXの欄である。"
    trial("self-source-only",p,"維持",False)
    p=bridge()
    p["rows"]=[row for row in p["rows"] if row[0]!="nightlink"]+[SPLIT]
    trial("no-path",p,"関係未識別",False)
    def partial(r):
        o=r["result"]; cells=o["reference_cells"]
        return (cells["昼"]["state"]=="確定" and cells["昼"]["values"]==["葵"] and ANSWER in o["confirmed"] and
                cells["夜"]["state"]=="開放" and not o.get("relations") and not o.get("residual"))
    p=wide()
    p["rows"].append(ANSWER)
    for mode in ("full","row11","field3"):
        trial("partial-"+mode,p,"維持",False,mode=mode,confirm=partial)
    trial("sealed-trace",p,"維持",False,damage=trace_damage,violation="legacy-relation-bypass")
    trial("sealed-positive",p,"独立残差",False,damage=result_damage,violation="unreceived-relation-determination")
    p=wide()
    p["old"]["条件"]=["昼"]
    p["rows"].append(ANSWER)
    trial("complete-old",p,"閉鎖",False)
    trial("without-answer",wide(),"独立残差",True,confirm=independent)
    trial("required-no-packet",wide(),"関係未識別",False,forced=True,violation="missing-delivery",
          confirm=lambda r:not r["result"].get("residual") and "独立残差" not in r["result"].get("relations",{}).values())
    # Replay the literal inputs of the eight named baseline controls.
    for suite,names in (("existing62",("same-byte-count-ID","target-only","same-name-edition","relation-words","abstract")),
                        ("new",("night-only-event","foreign-target","foreign-edition"))):
        mode="optimized" if sys.flags.optimize else "normal"
        for name in names:
            fixture=root.parent/(suite+"-"+mode)/"runs"/name/"pre.json"
            trial("preserve-"+name,load(fixture),"関係未識別",False,
                  confirm=lambda r:r["result"].get("relations")=={"event":"関係未識別"})
    save(root/"results.json",records)
    print(len(records),"checks,",sum(r["passed"] for r in records),"passed",flush=True)
    return all(r["passed"] for r in records)

if __name__=="__main__": sys.exit(0 if run(*map(Path,sys.argv[1:])) else 1)
