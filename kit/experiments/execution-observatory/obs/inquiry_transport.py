"""Synchronous ROW 11 transport. Each request and response is journaled before reply."""
import json
import os
import re
import subprocess
import sys
from .inquiry_rule_supply import fetch, VERSION
from .inquiry_store import isolated, load, raw, save, sha


def checked_history(prev, pre, result):
    # execute_row11 has just audited this predecessor, including receipt and judge trace.
    from .inquiry_relation import coordinate, event_keys, joint_operands
    from .inquiry_worker import facts
    inherited = load(prev/"protocol.json")["previous"] or {}
    keys = event_keys(pre)
    paths = {(keys[r["event_id"]],r["condition"],r["path"]): r for r in inherited.get("path_history", [])}
    joints = {(keys[r["event_id"]],r["trigger_side"],r["far_side"]): r for r in inherited.get("joint_history", [])}
    rows = pre["rows"] + pre["new"]
    typed = facts(rows)
    for use in result["use"]:
        event = use["event"]
        for span in use["scope"]:
            side = span["condition"]
            if "path" in span:
                paths[keys[event],side,span["path"]] = dict(event_id=event,origin_run=prev.name,**span)
            else:
                trigger = "昼" if side == "夜" else "夜"
                item = next(r for r in typed if r[0] == event)
                operands = joint_operands(pre,typed,item,trigger)
                original = {r[0]:r for r in rows}
                held = result["reference_cells"][side]["state"] == "矛盾保留"
                joints[keys[event],trigger,side] = dict(event_id=event,trigger_side=trigger,far_side=side,
                    origin_run=prev.name,relation="共通欄矛盾" if held else "共通欄確認",basis=span["basis"],
                    examined_operands=[coordinate(pre,original[r[0]]) for r in operands])
    return dict(path_history=sorted(paths.values(), key=lambda r: (r["event_id"], r["condition"], r["path"])),
                joint_history=sorted(joints.values(), key=lambda r: (r["event_id"], r["trigger_side"], r["far_side"])))


def execute_row11(root,name,p,norm,directory,mode,previous):
    from .inquiry_start import validate
    validate(p)
    if (not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",name) or mode not in ("full","row11","field3")
            or p["occasion"]!="更新" or not p["old"] or p["old"]["変数"]!="参照先"
            or any(p["old"][k]!=p["j"][k] for k in ("対象","版","変数"))):
        raise ValueError("outside ROW 11 reference update")
    history=None
    if previous:
        from .inquiry_audit import assess
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",previous): raise ValueError("previous name")
        prev=root/"runs"/previous
        if load(prev/"protocol.json")["version"]!=VERSION or assess(prev)["verdict"]!="PASS_LIMITED":
            raise ValueError("previous verification")
        old=load(prev/"result.json")
        if old["confirmed"]!=p["rows"] or old.get("question",old["old"])!=p["old"]:
            raise ValueError("previous state binding")
        pre_bytes = (prev/"pre.json").read_bytes()
        history=dict(name=previous,pre_sha256=sha(pre_bytes),j_conditions=json.loads(pre_bytes)["j"]["条件"],
                     sha256=sha((prev/"result.json").read_bytes()),
                     relations={**old.get("retained_relations",{}), **old.get("relations",{})},
                     scopes={**old.get("retained_scopes",{}),
                             **{u["event"]:u["scope"] for u in old.get("use",[]) if u["event"] in old.get("relations",{})}})
        history.update(checked_history(prev, json.loads(pre_bytes), old))
    run=root/"runs"/name
    run.mkdir()
    save(run/"protocol.json",dict(version=VERSION,mode=mode,previous=history))
    save(run/"pre.json",p)
    draw=load(root/"draw.json")["value"]
    command=isolated("obs.inquiry_relation")
    if sys.flags.optimize: command.insert(1,"-O")
    route=[]
    seen=[]
    result=None
    with (run/"row11-wire.jsonl").open("xb") as journal,(run/"stderr.log").open("xb") as err:
        with subprocess.Popen(command,cwd=run,env={k:os.environ[k] for k in ("WINDIR","SYSTEMROOT") if k in os.environ},
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err) as child:
            try:
                for line in child.stdout:
                    event,value=json.loads(line)
                    if event=="pre" and not seen: reply=[p,draw,history]
                    elif event=="screen" and seen==["pre"]: reply=fetch(norm,directory,mode) if value else None
                    elif event=="receipt" and seen==["pre","screen"]: reply="received"
                    elif event=="judgment" and seen==["pre","screen","receipt"]: reply="recorded"
                    elif event=="register" and value=="更新" and not route:
                        save(run/"registration.json",dict(sender="0-17",operation=value,version=VERSION,sequence=len(seen)))
                        route=[["0-17",value],["R20-B",value,"0-13今回使用部分"]]
                        save(run/"dispatch.json",dict(sender="R20-B",operation=value,clause="0-13今回使用部分",version=VERSION))
                        reply="registered"
                    elif event=="stop" and result is None: result=value; reply="stopped"
                    else: raise ValueError("ROW 11 wire order")
                    journal.write(raw([event,value,reply])+b"\n")
                    journal.flush()
                    seen.append(event)
                    child.stdin.write(raw(reply)+b"\n")
                    child.stdin.flush()
            finally:
                child.stdin.close()
                child.stdout.close()
            if child.wait() or result is None: raise ValueError("worker failed: "+str(run))
    save(run/"route.json",route)
    save(run/"result.json",result)
    save(root/"authority"/(name+".json"),{f.name:sha(f.read_bytes()) for f in run.iterdir()}|
         {"draw.json":sha((root/"draw.json").read_bytes())})
    return result
