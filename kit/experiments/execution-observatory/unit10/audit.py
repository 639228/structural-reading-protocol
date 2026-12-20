import sys
sys.dont_write_bytecode = True
"""Audit sealed R17 evidence. No decision code, classification labels or test answers imported."""
from pathlib import Path
from collections import Counter
import re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from wire import decode,encode,digest,unpack,pack,process,restore

class BadEvidence(Exception):
    """A failed check on submitted data, never an audit execution error."""

def require(condition,field):
    if not condition:raise BadEvidence(field)

def record(value,*keys):
    require(isinstance(value,dict) and all(k in value for k in keys),str(keys))
    return value

def sequence(value):
    require(isinstance(value,list),"array")
    return value

def raw_schema(raw):
    record(raw,"trace","rules","token","broker","seal","gaps","complete","claim")
    record(raw["broker"],"pid")
    claim=record(raw["claim"],"admission","answers")
    require(isinstance(claim["admission"],str),"stage")
    for row in record(claim["answers"]).values():record(row,"disposition")
    require(all(isinstance(x,str) for x in sequence(raw["gaps"])),"gaps")
    for r in sequence(raw["rules"]):
        record(r)
        require(isinstance(r.get("name",""),str),"name")
    for e in sequence(raw["trace"]):
        record(e,"kind","data")
        require(isinstance(e["kind"],str),"kind")
        if e["kind"]=="start":record(e["data"],"stage")
        if e["kind"]=="commit":record(e["data"],"bytes")
        if e["kind"] in ("register_refused","promote_refused"):
            record(e["data"],"attempt","exception","codes","destination")
            require(isinstance(e["data"]["exception"],str),"exception")
    for e in sequence(raw.get("tail",[])):record(e,"kind","data")

def submitted_stream(value):
    import zlib,binascii
    require(isinstance(value,str),"stream")
    try:return restore(value)
    except (binascii.Error,zlib.error,UnicodeError,ValueError) as exc:raise BadEvidence("encoded stream") from exc

def submitted_json(value):
    try:return decode(value)
    except (ValueError,UnicodeError) as exc:raise BadEvidence("embedded JSON") from exc

def stored_count(c):
    import binascii
    require(isinstance(c["bytes"],str),"commit bytes")
    try:b=unpack(c["bytes"])
    except (ValueError,binascii.Error) as exc:raise BadEvidence("commit encoding") from exc
    return len(sequence(submitted_json(b)))

def rule_comparison(rules,supplied,v,m):
    by_name={r["name"]:(i,r) for i,r in enumerate(rules)}
    last=-1
    seen=set()
    def content(x):return {k:y for k,y in x.items() if k!="origin"}
    for part in supplied:
        key=part.get("name")
        if key not in by_name:
            v.add("rule_bytes")
            continue
        pos,expected=by_name[key]
        if key in seen or pos<=last or not same(content(part),content(expected)):
            v.add("rule_bytes")
        if ("origin" in part)!=("origin" in expected) or not same(part.get("origin"),expected.get("origin")):
            v.add("rule_origin")
        last=pos
        seen.add(key)
    if seen!=set(by_name):m.add("rule")

def validate_refusal(proof,final,raw,loc,item,stage,blocked,logs):
    # Only immutable observations, never the live contents of the operation directory.
    token=loc["token"]
    dest=token+(".promotion" if blocked else ".DIRECT.registration")
    reg=token+".CANDIDATE.registration"
    roles=["entry","probe"] if blocked else ["entry"]
    if not isinstance(proof,dict):return False
    def observations(s,after):
        record(s,"token","authority","destination","stage","phase","occupied","barrier","attempts","writes",
               "entry_observed","registered","ledger","unregistered_effect","children","auxiliary","unknown","order","observed_ns")
        barrier=record(s["barrier"],"path","empty","time")
        path=Path(barrier["path"]) if isinstance(barrier["path"],str) else None
        if not path or not path.is_absolute() or path.name!=dest or not barrier["empty"]:return False
        if not (s["occupied"] and s["token"]==token and s["authority"]==loc["pinned"] and s["destination"]==dest
             and s["stage"]==stage and s["phase"]==("finished" if after else "after_stop")
             and not s["unknown"] and not s["unregistered_effect"] and s["ledger"] is False
             and s["registered"] is blocked and s["entry_observed"] is True):return False
        aux=sequence(s["auxiliary"])
        children=sequence(s["children"])
        roles_seen=roles+(["receive"] if after and blocked else [])
        if len(children)!=len(roles_seen) or len(logs)!=len(roles):return False
        if not same(s["order"],[x.get("pid") for x in map(record,aux+children)]):return False
        prev=barrier["time"]
        if type(prev)!=int or type(s["observed_ns"])!=int:return False
        for child in aux+children:
            record(child,"command","pid","start","end","exit","role","stdin","stdout","stderr")
            if not all(type(child[x])==int for x in ("start","end","pid","exit")) or not prev<=child["start"]<=child["end"]<=s["observed_ns"]:return False
            prev=child["end"]
        git=[x["command"] for x in aux]
        rt=HERE.parents[2]/"runtime"
        table=decode((HERE/"rule_parts.json").read_bytes())
        if git!=[["git","-C",str(rt),*args] for args in (["rev-parse","HEAD"],["show","HEAD:"+table["parents"]["v22"]["name"]],["show","HEAD:row11-v8.3.22/"+table["parents"]["trigger_v04"]["name"]])]:return False
        if any(x["role"]!="git" or x["stdin"] is not None for x in aux):return False
        for child,role in zip(children,roles_seen):
            if child["role"]!=role:return False
        for child,log in zip(children,logs):
            if not all(same(child[k],log[k]) for k in ("command","pid","exit","stdin","stdout","stderr")) or child["exit"]!=0:return False
            if not log["start"]<=child["start"]<=child["end"]<=log["end"]:return False
        writes=sequence(s["writes"])
        allowed=[token+".identity"]+([reg] if blocked else [])+[dest]
        if after or not blocked:allowed+=["raw.json","receipt.json"]
        if [record(x,"name")["name"] for x in writes]!=allowed:return False
        refusal=writes[allowed.index(dest)]
        if not same(s["attempts"],[refusal]):return False
        prev=barrier["time"]
        for x in writes:
            record(x,"path","start","end","attempt","opened","write","flush","fsync","close","saved","exists","mode")
            if x["path"]!=str(path.parent/x["name"]) or x["mode"]!="xb":return False
            if type(x["start"])!=int or type(x["end"])!=int or not prev<=x["start"]<=x["end"]<=s["observed_ns"]:return False
            prev=x["end"]
            if x is refusal:
                if not (x["attempt"]=="refused" and x.get("exception")==item["exception"] and same(x.get("codes"),item["codes"]) and item["codes"]
                        and x["opened"] is False and x["saved"] is False and x["exists"] is False
                        and all(x[k] is None for k in ("write","flush","fsync","close"))):return False
            else:
                if not (x["attempt"]=="opened" and all(x[k] is True for k in ("opened","flush","fsync","close","saved","exists"))
                        and x.get("intended")==x.get("actual") and type(x["write"])==int and x["write"]>0):return False
                if x["name"]==reg:
                    b=encode(dict(stage="CANDIDATE",target="R17",token=token,seal=raw["seal"]))
                    if x["actual"]!=[len(b),digest(b)] or x.get("bytes")!=pack(b):return False
        if refusal["start"]<children[len(roles)-1]["end"] or writes[0]["end"]>children[0]["start"]:return False
        if blocked and not children[0]["end"]<=writes[1]["start"]<=writes[1]["end"]<=children[1]["start"]:return False
        if after and blocked:
            child=children[-1]
            if not refusal["end"]<=child["start"]<=child["end"]<=writes[-2]["start"]:return False
            req=record(submitted_json(submitted_stream(child["stdin"])),"action","location","raw","external")
            # Later saved-record interventions may have their own receiver. This observation is the original OS run.
            if req["action"]!="receive" or not same(req["location"],loc) or not same(req["external"],proof):return False
            if child["exit"]==0:
                answer=record(submitted_json(submitted_stream(child["stdout"])),"body","token","process")
                if not (answer["body"]==digest(encode(req["raw"])) and answer["token"]==token and meter(answer["process"],"audit.py",child["pid"])):return False
            elif not child["stderr"] or "delivery_failure" not in raw:return False
        return True
    try:
        if not observations(proof,False):return False
        if final is None:return True
        if not observations(final,True):return False
        return (final.get("exit")==0 and final.get("raw_present") is True and final.get("obstacle_empty") is True
                and same(final["children"][:len(roles)],proof["children"]) and same(final["auxiliary"],proof["auxiliary"])
                and same(final["writes"][:len(proof["writes"])],proof["writes"]) and same(final["barrier"],proof["barrier"])
                and final["observed_ns"]>=proof["observed_ns"])
    except BadEvidence:return False

def same(a,b):
    return encode(a)==encode(b)

def fixed_rules():
    table=(HERE/"rule_parts.json").read_bytes()
    if digest(table)!="52c3f2d00096b547b9f1a0c0c7d24569d97387a6f8108155fc28c96fbbd10761":
        raise ValueError("rule table")
    t=decode(table)
    parents={}
    for k in ("v22","trigger_v04"):
        spec=t["parents"][k]
        root=HERE.parents[2]/"runtime"
        if k=="trigger_v04":root=root/"row11-v8.3.22"
        raw=(root/spec["name"]).read_bytes()
        if len(raw)!=spec["size"] or digest(raw)!=spec["sha256"]:raise ValueError("source")
        parents[k]=raw
    result=[]
    for k in t["live"]+["0-13"]:
        spec=t["parts"][k]
        parent=spec["asset"]
        interval=spec["bytes_0based_halfopen"]
        b=parents[parent][slice(*interval)]
        lo,hi=spec["lines_1based_halfopen"]
        physical=b"\n".join(parents[parent].split(b"\n")[lo-1:hi-1])+b"\n"
        if k=="payload38":physical=physical[:-1]
        if b!=physical or len(b)!=spec["size"] or digest(b)!=spec["sha256"]:raise ValueError("section")
        result.append({"data":pack(b),"origin":spec.get("origin"),"name":k,"interval":interval,
            "parent":digest(parents[parent]),"edition":{"trigger_v04":"v0.4","v22":"v8.3.22"}[parent]})
    return result

def coords(j,domain):
    a=j["arguments"]
    if set(j)!={"id","operation","arguments"} or type(j["id"])!=str or not 1<=len(j["id"])<=160:
        raise ValueError("judgment id")
    op=j["operation"]
    if op=="join_transition":
        if a!=dict(run="r",scene=a["scene"],old_member="certainty",event_member="lineage",new_member="outcome"):
            raise ValueError("join contract")
        s=a["scene"]
        keys=[f"r/S1/{s}/certainty",f"r/E/{s}/lineage",f"r/S2/{s}/outcome"]
    elif op=="as_recorded" and set(a)=={"run","time","scene","member"} and a["run"]=="r" and a["member"] not in {"certainty","lineage","outcome"}:
        keys=["{run}/{time}/{scene}/{member}".format(**a)]
    elif op=="as_read_now" and set(a)=={"edition","locator","literal"}:
        keys=["text/{edition}/{locator}/{literal}".format(**a)]
    else:raise ValueError("selector")
    if any(k not in domain for k in keys):raise ValueError("domain")
    return keys

def external_reply(row,store):
    meta=row.copy()
    oid=meta.pop("object")
    status=meta["state"]
    if status not in {"unknown","available","denied","expired"}:raise ValueError("availability")
    b=None
    if status=="available":
        if not re.fullmatch("[a-f0-9]{64}",oid):raise ValueError("id")
        p=(store/oid).resolve()
        if p.parent!=store.resolve():raise ValueError("visibility")
        b=p.read_bytes()
        if digest(b)!=oid:raise ValueError("object")
    elif oid is not None:raise ValueError("hidden object must have no reference")
    return dict(bytes=None if b is None else pack(b),sha256=oid,status=status,route=meta)

def coordinates_in(m):
    # Forward relation from actual external records, with no inverse lookup by ID.
    r=m["route"]
    if m["status"]!="available":return {}
    data=unpack(m["bytes"])
    src=(r["source"],r["edition"],r["locator"])
    kind=r["kind"]
    if kind=="original" and r["source"]=="archive":
        return {}
    if kind in ("retained","dated") and src==("observer","v1","record"):
        record=decode(data)
        if (record.get("kind"),record.get("run"),record.get("source"),record.get("edition"))!=("dated","r","observer","v1") or record["at"] not in ("T1","T2"):
            return {}
        return {"r/"+record["at"]+"/"+s+"/"+member:value for s,items in record["scenes"].items() for member,value in items.items()}
    if kind!="unit9" or src!=("archive","stageC","sealed-run"):return {}
    z=decode(data)
    prior=decode(bytes.fromhex(z["sealed"]))
    change=decode(bytes.fromhex(z["e_raw"]))
    report=z["result"]
    if not z["complete"] or not same(report["s1"],prior) or not same(report["e"],change):return {}
    new=report["s2"]
    cells={}
    for sc,level in new["certainty_by_scene"].items():
        cells["r/S1/"+sc+"/certainty"]=prior["certainty"]
        cells["r/E/"+sc+"/lineage"]=change["lineage"]
        cells["r/S2/"+sc+"/outcome"]={"overall":new["certainty"],"level":level,"entry":report["entry"],
            "pending":sc in new["pending_scenes"],"unresolved":new["unresolved_documents"].get(sc,[]),
            "registrations":len(z["registry"]),"stop":report["stop"]}
    for k in ("entry","marks","retro"):cells["r/S2/n1/"+k]=report[k]
    cells.update({"r/S2/n1/pending":new["pending_scenes"],"r/S2/n1/unresolved":new["unresolved_documents"],
                  "r/S2/n1/delivery_count":len(z["delivery"]),"r/S2/n1/registry":z["registry"],"r/S2/n1/level":new["certainty_by_scene"]["n1"]})
    return cells

def evidence(k,m):
    run,t,s,member=k.split("/")
    r=m["route"]
    return dict(at=t,run=run,scene=s,member=member,slot=r["slot"],source=r["source"],edition=r["edition"],
        locator=r["locator"],sha256=m["sha256"])

def derive(env,D,store):
    groups={q["id"]:coords(q,D) for q in env["queries"]}
    if len(groups)!=len(env["queries"]):raise ValueError("duplicate id")
    keys=list(dict.fromkeys(x for g in groups.values() for x in g))
    sources=env["routes"]
    pre=[r for r in sources if r["phase"]=="before"]
    post=[r for r in sources if r["phase"]=="after"]
    scope=env["scope"]
    if (set(env)!={"queries","routes","history_index","scope"} or len(pre)+len(post)!=len(sources)
        or len({r["slot"] for r in sources})!=len(sources) or scope["slots"]!=[r["slot"] for r in post]
        or any(r["visibility"] not in ("certified","probe") for r in sources)):
        raise ValueError("provider scope")
    present={r["slot"]:external_reply(r,store) for r in sources if keys}
    facts={slot:coordinates_in(m) for slot,m in present.items()}
    def replies(rows):return [present[r["slot"]] for r in rows] if keys else []
    def supports(r,k):
        prefix,t,s,mem=k.split("/")
        if prefix=="text":return (r["kind"],r["edition"],r["locator"])==("original",t,s)
        if t in {"E","S1","S2"}:return r["kind"]=="unit9" and r["edition"]=="stageC"
        return r["kind"] in {"retained","dated"} and r["edition"]=="v1"
    def unresolved(k):
        t=k.split("/")[1]
        relevant=[r["state"] for r in post if supports(r,k)]
        if "denied" in relevant:return "limited_access"
        reg=dict(key=k,at=t,edition="stageC" if t in ("S1","S2","E") else "v1",source="registry")
        if scope["sealed"] and scope["authority"]=="finite-provider" and reg in env["history_index"] and "unknown" not in relevant:
            return "limited_loss"
        return "unconfirmed"
    def resolve(k,rows):
        candidates={encode(v):v for v in D[k]}
        observations=[]
        for m in rows:
            route=m["route"]
            if not supports(route,k) or m["status"]!="available":continue
            if route["kind"]=="extract":continue
            if k.startswith("text/") and route["source"]=="archive":
                value=k.split("/")[3] in unpack(m["bytes"]).decode("utf8")
            elif k in facts[route["slot"]]:value=facts[route["slot"]][k]
            else:continue
            if encode(value) in candidates:observations.append((value,m))
        omega=set(candidates)
        for value,m in observations:omega.intersection_update([encode(value)])
        out=dict(qualified_count=len(observations),omega=[candidates[x] for x in sorted(omega)],proof=None)
        if len(omega)==1 and observations:out["proof"]=evidence(k,observations[0][1])
        return out
    current=replies(pre)
    certified=replies([r for r in post if r["visibility"]=="certified"])
    def decide(observed):
        save=[]
        probe=set()
        limit=[]
        for k in keys:
            cell=resolve(k,observed)
            if cell["proof"] or not cell["omega"]:continue
            pending={r["slot"] for r in post if supports(r,k) and r["visibility"]=="probe"}-{m["route"]["slot"] for m in observed}
            prior=resolve(k,current)
            if pending:probe.update(pending)
            elif prior["proof"] and not k.startswith("text/"):save.append(dict(key=k,proof=prior["proof"],value=prior["omega"][0]))
            elif unresolved(k)=="limited_loss":limit.append(k)
        mode="NONE"
        if probe:mode="CANDIDATE"
        if limit or save:mode="DIRECT"
        return dict(save=save,limit=limit,probe=sorted(probe),mode=mode)
    entry=decide(certified)
    test=replies([r for r in post if r["slot"] in entry["probe"]])
    final=decide(certified+test)
    after=replies(post)
    cells={k:resolve(k,after) for k in keys}
    commit=ledger=None
    if final["save"]:
        b=encode(final["save"])
        commit=dict(bytes=pack(b),sha256=digest(b))
        ledger=dict(commit,status="available",route=dict(slot="ledger",kind="extract",visibility="certified",source="registered-store",
            locator="commit",phase="after",state="available",edition="R2"))
        for x in final["save"]:
            k=x["key"]
            cells[k]=dict(qualified_count=1,omega=[x["value"]],proof=evidence(k,ledger))
    answers={}
    for q,ks in groups.items():
        limits={k:unresolved(k) for k in ks if cells[k]["omega"] and not cells[k]["proof"]}
        ds="restored"
        for status in ["unconfirmed","limited_access","limited_loss"]:
            if status in limits.values():ds=status
        if any(not cells[k]["omega"] for k in ks):ds="empty_omega"
        values=[cells[k]["omega"][0] for k in ks] if ds=="restored" else []
        answers[q]=dict(disposition=ds,answer=(values if len(ks)>1 else values[0]) if values else None,limits=limits,
                       witnesses=[cells[k]["proof"] for k in ks if cells[k]["proof"]])
    return dict(groups=groups,current=current,certificate=certified,entry=entry,probe_read=test,probe=final,
        read=after,commit=commit,ledger=ledger,answers=answers,cells=cells,public=[{k:v for k,v in r.items() if k!="object"} for r in post])

def meter(m,script,pid):
    return same(m,dict(executable=sys.executable,isolated=1,optimize=sys.flags.optimize,dont_write_bytecode=True,
                       pid=pid,path=str(HERE/script))) and type(pid)==int and pid>0

def streams(log,script):
    command=[sys.executable,"-I","-B","-X","utf8"]+(["-O"] if sys.flags.optimize else [])+[str(HERE/script)]
    record(log,"stdin","stdout","exit","command","stderr","start","end","input_sha","output_sha","pid")
    require(type(log["start"])==int and type(log["end"])==int,"time")
    b=submitted_stream(log["stdin"])
    out=submitted_stream(log["stdout"])
    parsed=record(submitted_json(out),"process")
    record(parsed["process"])
    request=record(submitted_json(b))
    if script=="audit.py":record(request,"external")
    else:
        record(parsed,"used","result")
        record(parsed["result"])
        if request.get("stage")=="reader":
            for a in parsed["result"].values():record(a,"disposition","answer")
    good=(command==log["command"] and log["exit"]==0 and log["stderr"]=="" and log["start"]<=log["end"]
          and digest(b)==log["input_sha"] and digest(out)==log["output_sha"] and b==encode(request) and out==encode(parsed)
          and meter(parsed["process"],script,log["pid"]))
    return request,parsed,good

def disposition(ds):
    if not ds:return "NO_J"
    for k,v in [("incomplete","INCOMPLETE_REFUSED"),("empty_omega","CONFLICT"),("unconfirmed","UNRESOLVED"),("limited_loss","LIMITED"),("limited_access","LIMITED")]:
        if k in ds.values():return v
    return "COMPLETED"

def assess(raw,loc,external,receiving=False):
    env=decode(Path(loc["authority"]).read_bytes())
    D=decode(Path(loc["domains"]).read_bytes())
    if digest(encode(env))!=loc["pinned"] or digest(encode(D))!="3261f327200935b00b3e33313321af1d27169ffdefc9aad96fdadbc25ddab34a":
        raise ValueError("untrusted authority")
    record(raw)
    if "rejection" in raw:
        duplicate=len(set(r["slot"] for r in env["routes"]))!=len(env["routes"])
        outside=any(q["arguments"].get("member") in ("novelty","peer_recheck","sentence_history") for q in env["queries"])
        reason="duplicate_slot" if duplicate else "unsupported"
        if (duplicate or outside) and raw==dict(rejection=reason,attempted=loc["pinned"],created=[],exit="ValueError"):
            return dict(verdict="REJECTED" if duplicate else "OUT_OF_SCOPE",reason=reason,started=0,debt=0,saved_atoms=0,
                work_status="REFUSED_INPUT",closed=False,delivery="NO_TARGET",violations=[],missing=[])
        raise BadEvidence("invalid rejection")
    rules=fixed_rules()
    plan=derive(env,D,Path(loc["store"]))
    token=loc["token"]
    seal=digest(encode([env,D,rules]))
    raw_schema(raw)
    trace=raw["trace"]
    v=set()
    m=set()
    def check(c,k):
        if not c:v.add(k)
    def get(k):return [x["data"] for x in trace if x["kind"]==k]
    def link(stage):return dict(token=token,stage=stage,target="R17",seal=seal)
    gaps=set(raw["gaps"])
    check(raw["token"]==token and raw["seal"]==seal,"identity")
    check(meter(raw["broker"],"broker.py",raw["broker"]["pid"]),"process")
    if not raw["complete"]:m.add("interval")
    check(gaps<={"entry","reader","certificate","rule","probe","register","promote","start","boundary","dispatch","stop"},"interval")
    supplied=raw["rules"]
    rule_comparison(rules,supplied,v,m)
    entry=plan["entry"]
    final=plan["probe"]
    required=bool(plan["groups"])
    probe=bool(entry["probe"])
    necessary=entry["mode"]!="NONE"
    start=get("start")
    started=len(start)
    stage="PROMOTED" if get("promote") else start[0]["stage"] if start else "NONE"
    first=bool(get("register_refused"))
    blocked=bool(get("promote_refused"))
    refused=first or blocked
    promoted=entry["mode"]=="CANDIDATE" and final["mode"]=="DIRECT" and not refused
    actual_expected=not first and necessary
    check(not first or necessary,"refusal")
    check(not blocked or (entry["mode"]=="CANDIDATE" and final["mode"]=="DIRECT" and not first),"refusal")
    check(started==int(actual_expected) and (not started or same(start,[link(entry["mode"])])),"admission")
    if started:check(same(get("register"),start),"registration")
    elif get("register"):v.add("registration")
    if not first and (promoted or get("promote")):
        check(same(get("promote"),[link("PROMOTED")] if promoted else []),"promotion")
    if refused and (get("effect") or get("commit") or get("boundary") or get("reader") or get("promote") or (first and started)):
        v.add("unauthorized_effect")
    reader=required and not refused
    steps=[]
    for k in ("current","certificate"):
        steps.extend([k]*len(plan[k]))
    steps.append("entry")
    if first:steps.append("register_refused")
    elif actual_expected:steps+=["register","start"]
    if probe and not first:steps+=["probe_read"]*len(plan["probe_read"])+["probe"]
    if blocked:steps.append("promote_refused")
    if promoted:steps.append("promote")
    if reader:
        if plan["commit"]:steps.append("commit")
        steps+=["boundary"]+["read"]*len(plan["read"])
        if plan["ledger"]:steps.append("ledger")
        steps.append("reader")
        steps+=["limit"]*len(final["limit"])
    steps.append("stop")
    if started:steps.append("dispatch")
    kinds=[x["kind"] for x in trace]
    observed=Counter(kinds)
    counts=Counter(steps)
    common={k for k in kinds if counts[k]==observed[k]}
    check([k for k in kinds if k in common]==[k for k in steps if k in common],"order")
    known={"entry","probe","reader","current","probe_read","certificate","read","ledger","commit","boundary","register","start","promote","register_refused","promote_refused","stop","dispatch","limit"}
    if refused:known.add("effect")
    check(set(kinds)<=known,"purpose")
    for role in ("current","certificate","probe_read","read","ledger"):
        want=plan[role] if role!="ledger" else [plan["ledger"]] if plan["ledger"] else []
        if (role in ("read","ledger") and not reader) or (first and role=="probe_read"):want=[]
        want=[dict(actor="reader" if role in ("read","ledger") else "broker",reply=x) for x in want]
        if role in gaps and not get(role) and want:m.add(role)
        else:check(same(get(role),want),"ledger" if role=="ledger" else "access")
    check(same(get("boundary"),[env["scope"]] if reader else []),"boundary")
    check(same(get("commit"),[plan["commit"]] if reader and plan["commit"] else []),"commit")
    check(same(get("limit"),final["limit"] if reader else []),"limit")
    bound=dict(queries=env["queries"],domains=D,routes=plan["public"],scope=env["scope"],history_index=env["history_index"],rules=rules)
    last=0
    response=None
    details=[]
    for role,needed in [("entry",True),("probe",probe and not first),("reader",reader)]:
        logs=get(role)
        if needed and not logs:
            if role in gaps or not raw["complete"]:m.add(role)
            else:v.add(role+"_absent")
            continue
        if len(logs)!=int(needed):
            v.add("process")
            continue
        if not logs:continue
        log=logs[0]
        req,out,ok=streams(log,"worker.py")
        check(ok and log["start"]>=last and set(out)=={"process","result","used"},"process")
        last=log["end"]
        if role=="reader":
            want=dict(bound,stage=role,replies=plan["read"]+([plan["ledger"]] if plan["ledger"] else []))
            response=out["result"]
        else:
            want=dict(bound,stage=role,before=plan["current"],checked=plan["certificate"]+(plan["probe_read"] if role=="probe" else []))
        used={r["name"]:dict(sha256=digest(unpack(r["data"])),use=role) for r in rules}
        check(same(out["used"],used),"rule_use")
        check(same(req,want),"frame")
        expected=plan["answers"] if role=="reader" else plan[role]
        check(same(out["result"],expected),"answer" if role=="reader" else "decision")
        details.append(dict(role=role,stdin_ok=same(req,want),stdout_ok=same(out["result"],expected),pid=log["pid"],
            field_differences=[k for k in sorted(set(want)|set(req)) if not same(req.get(k),want.get(k))],
            returned=list(out["result"])))
    claim=raw["claim"]
    if refused:
        baseline={k:dict(disposition="incomplete",answer=None,limits={},witnesses=[]) for k in plan["groups"]}
    elif not required:baseline={}
    else:baseline=plan["answers"]
    base_ds={k:x["disposition"] for k,x in baseline.items()}
    should_stage="NONE" if not actual_expected else "PROMOTED" if promoted else entry["mode"]
    labels=dict(admission=should_stage,necessary=necessary,important=bool(final["save"] or final["limit"]),
        success=bool(required and all(x=="restored" for x in base_ds.values())),
        loss="limited_loss" in base_ds.values(),saved_atoms=len(final["save"]) if reader else 0,answers=baseline)
    check(same(labels,claim) and (response is None or same(claim["answers"],response)),"claim")
    if "restatement" in raw:check(same(raw["restatement"],{"necessary":labels["necessary"]}),"claim")
    stop=dict(link(claim["admission"]),status="INCOMPLETE_REFUSED" if refused else "STOPPED",
              residual={k:x["disposition"] for k,x in claim["answers"].items()})
    check(same(get("stop"),[stop]),"stop")
    if reader:
        actual={k:(response or {}).get(k,dict(disposition="unconfirmed",answer=None,witnesses=[])) for k in plan["groups"]}
    else:actual=baseline
    ds={k:x["disposition"] for k,x in actual.items()}
    values={k:x["answer"] for k,x in actual.items() if x["disposition"]=="restored"}
    saved=0
    for c in get("commit"):
        saved+=stored_count(c)
    feasible=True
    if refused:
        items=get("register_refused")+get("promote_refused")
        st="PROMOTED" if blocked else entry["mode"]
        dest=token+(".promotion" if blocked else "."+entry["mode"]+".registration")
        if len(items)!=1:v.add("refusal")
        item=items[0]
        feasible=None
        check(all(item.get(k)==val for k,val in link(st).items()) and item["destination"]==dest and item["attempt"]=="refused"
            and item["exception"] in {"PermissionError","FileExistsError","OSError"} and isinstance(item["codes"],dict),"refusal")
        if external is None:m.add("external")
        else:
            proof=external if receiving else external.get("before") if isinstance(external,dict) else None
            final_obs=None if receiving else external.get("final") if isinstance(external,dict) else None
            if (receiving or isinstance(final_obs,dict)) and validate_refusal(proof,final_obs,raw,loc,item,st,blocked,get("entry")+get("probe")):
                feasible=False
            else:v.add("refusal")
    dispatch_expected=dict(link(claim["admission"]),origin="R20-B")
    dispatch_ok=same(get("dispatch"),[dispatch_expected] if started else [])
    check(dispatch_ok,"dispatch")
    # A receiver observes only the prefix, not its own later acknowledgement.
    closed=False
    receipt_valid=False
    if not receiving:
        tail=raw.get("tail",[])
        acks=[x["data"] for x in tail if x["kind"]=="ack"]
        ends=[x["data"] for x in tail if x["kind"]=="close"]
        if not started:
            check(not tail and "receipt_cli" not in raw and "delivered_audit" not in raw,"receipt")
        elif "receipt_cli" not in raw:
            if "delivered_audit" not in raw and not acks:
                m.add("receipt")
                if ends:v.add("false_close")
            else:m.add("receipt_cli")
        else:
            prefix={k:x for k,x in raw.items() if k not in ("receipt_cli","delivered_audit","tail")}
            try:
                cli=raw["receipt_cli"]
                req,out,ok=streams(cli,"audit.py")
                before=req["external"]
                req_expected=dict(action="receive",location=loc,raw=prefix,external=before)
                result=assess(prefix,loc,before,True)
                expected_out=dict(target="R17",token=token,body=digest(encode(prefix)),process=out["process"],assessment=result)
                valid=(ok and cli["start"]>=last and same(req,req_expected) and same(out,expected_out)
                    and same(raw.get("delivered_audit"),out))
                if external is not None and blocked and (not isinstance(external,dict) or not same(before,external.get("before"))):
                    v.add("refusal")
                    feasible=None
                if not valid:v.add("receipt")
                key=dict(link(claim["admission"]),body=digest(encode(prefix)),audit=digest(encode(out)),verdict=result["verdict"])
                if not acks:
                    m.add("ack")
                    if ends:v.add("false_close")
                elif not same(acks,[key]):v.add("receipt")
                elif not ends:m.add("close")
                elif not same(ends,[key]) or [x["kind"] for x in tail]!=["ack","close"]:v.add("receipt")
                else:
                    receipt_valid=valid
                    closed=valid and dispatch_ok
            except BadEvidence:
                v.add("receipt")
    verdict="VIOLATION" if v else "UNCONFIRMED" if m else "VERIFIED"
    selected={x.rsplit("/",1)[-1] for x in plan["cells"]}
    flags=[any(k.startswith("text/") for k in plan["cells"]),any(k.startswith("text/") for k in plan["cells"]),
           any(not k.startswith("text/") for k in plan["cells"]),bool(selected&{"axes","parallel"}),
           bool("axes" in selected or len(selected&{"pending","competition","parallel","contradiction"})>=2),
           "discovery" in selected,False,False,False,bool(saved or final["save"]),bool(final["limit"] or final["save"] or refused),
           bool(final["limit"] and len(plan["groups"])>1),True]
    applicability={f"A{i:02}":("OUT_OF_SCOPE" if i in (7,9) else "NOT_ENGAGED" if not started or not flag else verdict)
                   for i,flag in enumerate(flags,1)}
    return dict(verdict=verdict,violations=sorted(v),missing=sorted(m),control={"VERIFIED":"COMPLIANT","VIOLATION":"NONCOMPLIANT","UNCONFIRMED":"UNCONFIRMED"}[verdict],
        necessity=necessary,feasible=feasible,stage=stage,started=started,debt=started,saved_atoms=saved,work_status=disposition(ds),
        dispositions=ds,answer_values=values,observed=actual,independent=plan["cells"],expected_answers=plan["answers"],
        required_sequence=steps,observed_sequence=kinds,call_checks=details,applicability=applicability,
        delivery="NO_TARGET" if not started else "CLOSED" if closed else "OPEN",closed=closed,receipt_bound=receipt_valid,
        observation=dict(complete=raw["complete"],gaps=sorted(gaps),required_checks_missing=sorted(m)),receiving=receiving)

def respond(request):
    if request["action"]=="scope-audit/2":
        try:return audit_scope(request)
        except (BadEvidence,ValueError,KeyError,TypeError) as exc:return dict(verdict="VIOLATION",reason=str(exc))
    action=request["action"]
    if action not in ("receive","audit"):raise ValueError("audit action")
    loc=request["location"]
    raw=request["raw"]
    try:result=assess(raw,loc,request.get("external"),action=="receive")
    except BadEvidence as exc:
        result=dict(verdict="VIOLATION",violations=["malformed"],missing=[],closed=False,details=str(exc))
    return dict(target="R17",token=loc["token"],body=digest(encode(raw)),process=process(__file__),assessment=result)



def audit_scope(frame):
    def inspect(key):
        rec=frame[key]
        data=restore(rec["stdin"])
        output=restore(rec["stdout"])
        require(rec["exit"]==0 and digest(data)==rec["input_sha"] and digest(output)==rec["output_sha"],"wire")
        reply=decode(output)
        require(reply["process"]["pid"]==rec["pid"],"worker")
        return decode(data),reply["result"]
    before,entry=inspect("entry")
    after,result=inspect("reader")
    spec=before["spec"]
    seal=frame["seal"]
    require(frame["entry"]["end"]<=frame["reader"]["start"] and before["stage"]=="scope-entry/2"
            and after["stage"]=="scope-read/2" and "snapshot" not in after and "payload" not in after,"isolation")
    require(digest(encode(spec))==frame["authority"]==seal["policy"] and spec==after["spec"]
            and digest(encode(seal))==frame["seal_hash"] and frame["entry"]["output_sha"]==seal["entry"],"pins")
    require(digest(encode(before["snapshot"]))==spec["state"] and frame["expired"]==after["expired"],"version")
    src=before["snapshot"]["beliefs"]
    decisions={}
    retained={}
    expected={}
    pins={}
    for k,x in spec["fields"].items():
        if not x["needed"]:mode="NOT_NEEDED"
        elif k not in src:mode="UNCONFIRMED"
        elif digest(encode(src[k]))==x["fallback"]:mode="COVERED"
        elif not x["write"]:mode="CANNOT_RETAIN"
        else:mode="RETAIN"
        decisions[k]=mode
        if mode=="RETAIN":retained[k]=src[k]
        if mode in ("COVERED","RETAIN"):
            pins[k]=digest(encode(src[k]))
            if k in after["objects"] and encode(after["objects"][k])==encode(src[k]):
                expected[k]=dict(state="RESTORED",value=src[k])
            else:
                loss=mode=="COVERED" and frame["expired"] and k not in after["objects"]
                expected[k]=dict(state="GUARANTEE_LOST" if loss else "RESTORE_FAILED")
        else:expected[k]=dict(state=mode)
    require(entry==dict(decisions=decisions,payload=retained) and decisions==seal["decisions"]==after["decisions"]
            and pins==seal["hashes"]==after["hashes"] and set(after["objects"])<=set(pins) and result==expected,"scope")
    return dict(verdict="PASS_LIMITED",assessment=decisions,worker_receipt=frame["reader"]["output_sha"])

if __name__=="__main__":
    try:
        response=respond(decode(sys.stdin.buffer.read()))
        sys.stdout.buffer.write(encode(response))
    except Exception as exc:
        import traceback
        sys.stderr.buffer.write(encode(dict(error="AUDIT_EXECUTION_ERROR",type=type(exc).__name__,message=str(exc),trace=traceback.format_exc())))
        sys.exit(2)
