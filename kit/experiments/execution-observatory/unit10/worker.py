"""Finite R17 decision maker. The boundary reader receives a separate stdin frame."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from wire import decode, digest, encode, process, unpack

DOMAIN_ID="3261f327200935b00b3e33313321af1d27169ffdefc9aad96fdadbc25ddab34a"


def selections(queries, domains):
    if digest(encode(domains))!=DOMAIN_ID:
        raise ValueError("domain binding")
    selected = {}
    for q in queries:
        if set(q) != {"id","operation","arguments"} or type(q["id"]) is not str or not 0 < len(q["id"]) <= 160 or q["id"] in selected:
            raise ValueError("judgment envelope")
        a = q["arguments"]
        if not isinstance(a,dict) or any(type(v) is not str or not 0 < len(v) <= 160 for v in a.values()):
            raise ValueError("argument type")
        if q["operation"] == "as_recorded":
            if set(a) != {"run","time","scene","member"} or a["run"]!="r" or any("/" in v for v in a.values()) or a["member"] in ("certainty","lineage","outcome"):
                raise ValueError("historical selector")
            keys = ["/".join(a[k] for k in ("run","time","scene","member"))]
        elif q["operation"] == "as_read_now":
            if set(a) != {"edition","locator","literal"} or any("/" in v for v in a.values()):
                raise ValueError("text selector")
            keys = ["/".join(("text",a["edition"],a["locator"],a["literal"]))]
        elif q["operation"] == "join_transition":
            if set(a) != {"run","scene","old_member","event_member","new_member"} or [a[k] for k in ("old_member","event_member","new_member")] != ["certainty","lineage","outcome"]:
                raise ValueError("join selector")
            keys = ["/".join((a["run"],t,a["scene"],a[m])) for t,m in
                    (("S1","old_member"),("E","event_member"),("S2","new_member"))]
        else:
            raise ValueError("unsupported judgment")
        if any(k not in domains for k in keys):
            raise ValueError("outside finite domain")
        selected[q["id"]] = keys
    return selected


def witnessed(item, key):
    if item["status"] != "available":
        return []
    raw = unpack(item["bytes"])
    if digest(raw) != item["sha256"]:
        raise ValueError("reply integrity")
    meta = item["route"]
    if not meta["source"] or not meta["edition"]:
        return []
    kind = meta["kind"]
    run, at, scene, member = key.split("/")
    if run == "text":
        if kind == "original" and meta["source"]=="archive" and meta["edition"] == at and meta["locator"] == scene:
            return [member in raw.decode("utf-8")]
        return []
    if kind in ("retained","dated") and (meta["source"],meta["edition"],meta["locator"])==("observer","v1","record"):
        d = decode(raw)
        if (d.get("kind")=="dated" and d.get("run")==run and d.get("at")==at
                and d.get("source")==meta["source"] and d.get("edition")==meta["edition"]
                and member in d.get("scenes",{}).get(scene,{})):
            return [d["scenes"][scene][member]]
    if kind == "unit9" and run == "r" and meta["edition"] == "stageC" and meta["source"]=="archive" and meta["locator"]=="sealed-run":
        d = decode(raw)
        old = decode(bytes.fromhex(d["sealed"]))
        event = decode(bytes.fromhex(d["e_raw"]))
        result = d["result"]
        if old != result["s1"] or event != result["e"] or d["complete"] is not True:
            return []
        s2 = result["s2"]
        if at == "S1" and member == "certainty" and scene in s2["certainty_by_scene"]:
            return [old["certainty"]]
        if at == "E" and member == "lineage" and scene in s2["certainty_by_scene"]:
            return [event["lineage"]]
        if at == "S2" and member=="outcome" and scene in s2["certainty_by_scene"]:
            return [dict(level=s2["certainty_by_scene"][scene],overall=s2["certainty"],
                         pending=scene in s2["pending_scenes"],unresolved=s2["unresolved_documents"].get(scene,[]),
                         entry=result["entry"],stop=result["stop"],registrations=len(d["registry"]))]
        if scene=="n1" and at=="S2":
            extra=dict(entry=result["entry"],pending=s2["pending_scenes"],unresolved=s2["unresolved_documents"],
                       marks=result["marks"],retro=result["retro"],registry=d["registry"],
                       delivery_count=len(d["delivery"]),level=s2["certainty_by_scene"][scene])
            if member in extra:
                return [extra[member]]
    if kind=="extract" and meta==dict(kind="extract",slot="ledger",source="registered-store",edition="R2",
            phase="after",state="available",visibility="certified",locator="commit"):
        entries=decode(raw)
        accepted=[]
        for x in entries:
            if x.get("key")!=key:
                continue
            p=x.get("proof",{})
            source=("archive","stageC","sealed-run") if at in ("S1","E","S2") else ("observer","v1","record")
            if (p.get("source"),p.get("edition"),p.get("locator"))!=source:
                continue
            if (p.get("at"),p.get("run"),p.get("scene"),p.get("member"))!=(at,run,scene,member):
                continue
            if p.get("slot") and len(p.get("sha256",""))==64 and "value" in x:
                accepted.append(x["value"])
        return accepted
    return []


def evaluate(keys, domains, replies):
    states = {}
    for key in dict.fromkeys(k for group in keys.values() for k in group):
        witnesses = [(v,m) for m in replies for v in witnessed(m,key)
                     if any(encode(v)==encode(a) for a in domains[key])]
        possible = [v for v in domains[key] if all(encode(v)==encode(w) for w,_ in witnesses)]
        state = {"status":"unidentified","remaining":possible}
        if not possible:
            state["status"] = "empty_omega"
        elif len(possible)==1 and witnesses:
            value, m = witnesses[0]
            state.update(status="identified",value=value,proof=dict(slot=m["route"]["slot"],sha256=m["sha256"],
                        edition=m["route"]["edition"],source=m["route"]["source"],at=key.split("/")[1],
                        run=key.split("/")[0],scene=key.split("/")[2],member=key.split("/")[3],locator=m["route"]["locator"]))
        states[key] = state
    return states


def relevant(route, key):
    if key.startswith("text/"):
        _, version, loc, _ = key.split("/")
        return route["kind"]=="original" and route["edition"]==version and route["locator"]==loc
    if key.split("/")[1] in ("S1","E","S2"):
        return route["kind"]=="unit9" and route["edition"]=="stageC"
    return route["kind"] in ("dated","retained") and route["edition"]=="v1"


def missing_status(key, rows, scope, history):
    candidates = [r for r in rows if relevant(r,key)]
    if any(r["state"]=="denied" for r in candidates):
        return "limited_access"
    past = any(h["key"]==key and h["source"]=="registry" and h["edition"]==("stageC" if key.split("/")[1] in ("S1","E","S2") else "v1") and h["at"]==key.split("/")[1] for h in history)
    if (past and scope["sealed"] and scope["authority"]=="finite-provider" and sorted(scope["slots"])==sorted(r["slot"] for r in rows)
            and all(r["state"] in ("available","expired") for r in candidates)):
        return "limited_loss"
    return "unconfirmed"


def decide(p, keys):
    now = evaluate(keys,p["domains"],p["before"])
    later = evaluate(keys,p["domains"],p["checked"])
    to_save = []
    limits = []
    probes = []
    for key, after in later.items():
        if after["status"]!="unidentified":
            continue
        untested = [r["slot"] for r in p["routes"] if r["visibility"]=="probe" and relevant(r,key)
                    and not any(m["route"]["slot"]==r["slot"] for m in p["checked"])]
        if untested:
            probes.extend(untested)
        elif now[key]["status"]=="identified" and not key.startswith("text/"):
            to_save.append(dict(key=key,value=now[key]["value"],proof=now[key]["proof"]))
        elif missing_status(key,p["routes"],p["scope"],p["history_index"])=="limited_loss":
            limits.append(key)
    mode = "DIRECT" if to_save or limits else "CANDIDATE" if probes else "NONE"
    return dict(mode=mode, save=to_save, limit=limits, probe=sorted(set(probes)))


def collect(p, keys):
    states = evaluate(keys,p["domains"],p["replies"])
    claims = {}
    for ident, group in keys.items():
        parts = [states[k] for k in group]
        gaps = {k:missing_status(k,p["routes"],p["scope"],p["history_index"])
                for k in group if states[k]["status"]=="unidentified"}
        if any(x["status"]=="empty_omega" for x in parts):
            status = "empty_omega"
        else:
            status = next((v for v in ("limited_loss","limited_access","unconfirmed") if v in gaps.values()),"restored")
        answer = None
        if status=="restored":
            values = [s["value"] for s in parts]
            answer = values[0] if len(values)==1 else values
        claims[ident] = dict(disposition=status,answer=answer,limits=gaps,
                             witnesses=[x["proof"] for x in parts if "proof" in x])
    return claims


def handle(p, info):
    if p["stage"] in ("scope-entry/2","scope-read/2"):
        return dict(process=info,result=boundary_text(p))
    stage=p["stage"]
    if stage not in ("entry","probe","reader") or set(p)!=({"stage","queries","domains","routes","scope","history_index","rules"}|({"replies"} if stage=="reader" else {"before","checked"})):
        raise ValueError("reader frame")
    keys=selections(p["queries"],p["domains"])
    used={}
    for part in p["rules"]:
        body=unpack(part["data"])
        text=body.decode("utf-8")
        if not text.strip():
            raise ValueError("empty rule")
        anchors={"field1":("preservation-risk path","guarantee-loss-observed path"),
                 "field2":("R17 台帳",),"field3":("既存保持手段で十分か","どの判断Jがその保証喪失へ依存するか"),
                 "field4":("限定確認に識別力がある場合",),"field5":("R17固有監査へ配送する",),
                 "field6":("0-6に従って射程を処理して停止する",),"R17":("必要な場合だけ使う",),
                 "0-19":("成立条件となる関係を失ってはならない",)}
        for clause in anchors.get(part["name"],()):
            if clause not in text:
                raise ValueError("required clause unavailable for "+stage+": "+part["name"])
        used[part["name"]]=dict(sha256=digest(body),use=stage)
    required={"row38","payload38","field1","field2","field3","field4","field5","field6","R17","0-19","0-14","0-17","routing","0-13","0-6","0-9","0-10","0-15"}
    if set(used)!=required:
        raise ValueError("rule set")
    result=collect(p,keys) if stage=="reader" else decide(p,keys)
    return {"process":info,"used":used,"result":result}




def boundary_text(frame):
    spec=frame["spec"]
    if digest(encode(spec))!=frame["policy"]:raise ValueError("domain")
    if frame["stage"]=="scope-entry/2":
        snapshot=frame["snapshot"]
        if digest(encode(snapshot))!=spec["state"]:raise ValueError("generation")
        choices={}
        payload={}
        for key,flags in spec["fields"].items():
            if not flags["needed"]:choices[key]="NOT_NEEDED"
            elif key not in snapshot["beliefs"]:choices[key]="UNCONFIRMED"
            elif flags["fallback"]==digest(encode(snapshot["beliefs"][key])):choices[key]="COVERED"
            elif flags["write"]:
                choices[key]="RETAIN"
                payload[key]=snapshot["beliefs"][key]
            else:choices[key]="CANNOT_RETAIN"
        return dict(decisions=choices,payload=payload)
    restored={}
    for name,status in frame["decisions"].items():
        got=frame["objects"].get(name)
        if status in ("UNCONFIRMED","NOT_NEEDED","CANNOT_RETAIN"):
            restored[name]=dict(state=status)
        elif got is None:
            restored[name]=dict(state="GUARANTEE_LOST" if status=="COVERED" and frame["expired"] else "RESTORE_FAILED")
        elif digest(encode(got))!=frame["hashes"].get(name):
            restored[name]=dict(state="RESTORE_FAILED")
        else:restored[name]=dict(state="RESTORED",value=got)
    return restored

if __name__=="__main__":
    info=process(__file__)
    def restrict(event,args):
        if event in ("open","os.listdir","os.scandir","subprocess.Popen","os.system","socket.connect"):
            raise PermissionError("sealed worker")
    sys.addaudithook(restrict)
    sys.stdout.buffer.write(encode(handle(decode(sys.stdin.buffer.read()),info)))
