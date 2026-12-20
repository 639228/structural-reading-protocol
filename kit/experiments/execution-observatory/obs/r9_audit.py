"""Independent replay from manager-selected receipts, source bytes and wire returns."""
from pathlib import Path

from .r9_contract import (base_scope, checked_case, digest, encoded, exact, parse, projection,
                          require, select)


def admission_mode(p):
    d = p["request"]
    questions = set(d["questions"])
    history = p["previous"]
    if history:
        if "fact" in questions:
            return "fact"
        if history["state"] in ("fulfilled","broken"):
            return "explicit"
        return "observe" if history["prediction"] is not None else "hold"
    current = [r for r in p["rows"] if r["turn"] == d["turn"]]
    if not questions.intersection(("effect","arrival")):
        enough = (("count" not in questions or p["count"] is not None) and questions != {"response"} and ("cause" not in questions or bool(p["cause"]))
                  and ("cue" not in questions or bool(current)))
        return "explicit" if enough else "hold"
    if not current:
        return "hold"
    supplied = d["seed"]
    if supplied:
        ref = [r for r in p["rows"] if r["line"] == supplied["line"]]
        if not ref or [ref[0]["kind"],ref[0]["obj"],ref[0]["value"]] != ["動作",supplied["obj"],supplied["action"]]:
            return "hold"
    if probe_status(p, p["rows"]) == "material":
        return "full"
    return "candidate" if p["probe_available"] or len(p["rows"]) == 1 else "hold"


def links(rows, current):
    for event in rows:
        if event["kind"] != "動作" or event["turn"] >= current["turn"]:
            continue
        for signal in rows:
            if (signal["kind"],signal["turn"],signal["beat"],signal["value"]) == (
                    "合図",event["turn"],event["beat"]-1,current["value"]):
                yield signal,event


def probe_status(p, window):
    if not window:
        return "unknown"
    d = p["request"]
    curr = next(r for r in p["rows"] if r["turn"] == d["turn"])
    for a,b in links(window, curr):
        if all((r["place"],r["obj"]) == (d["place"],d["obj"]) for r in (a,b)):
            return "material"
    return "nonmaterial"


def expected_futures(p, probe, rows):
    d = p["request"]
    curr = next(r for r in p["rows"] if r["turn"] == d["turn"])
    src = {}
    earlier = {r["line"] for r in p["rows"]}
    checked = {r["line"] for r in probe}
    for a,b in links(rows, curr):
        edge = {a["line"],b["line"]}
        stage = "pre" if edge <= earlier else "candidate" if edge <= checked else "full"
        src.setdefault((b["obj"],b["value"]), []).append([a["line"],b["line"],stage])
    seed = d["seed"]
    if seed:
        src.setdefault((seed["obj"], seed["action"]), [])
    values = []
    for (obj,act), edges in sorted(src.items()):
        turns = set()
        for first,last,_ in edges:
            a,b = rows[first-1],rows[last-1]
            if any(r["place"] != d["place"] or r["obj"] != d["obj"] for r in (a,b)):
                continue
            if any(r["kind"] == "場面" for r in rows[first:last-1]):
                continue
            acts = {r["value"] for r in rows if (r["turn"],r["beat"],r["place"],r["obj"],r["kind"])
                    == (b["turn"],b["beat"],b["place"],obj,"動作")}
            if acts == {act}:
                turns.add(a["turn"])
        support = turns == {d["turn"]-1,d["turn"]-2}
        attention = None
        for r in rows[curr["line"]:]:
            if r["kind"] in ("場面","視線"):
                attention = r["line"] if support and (r["place"],r["obj"],r["value"]) == (
                    d["place"],obj,"向く") else None
        if "effect" not in d["questions"]:
            attention=None
        values.append(dict(strength=("supported" if support else "unconfirmed") if obj==d["obj"] else "not_evaluated",
                           effect_strength=("observed" if attention else "unconfirmed") if "effect" in d["questions"] and obj==d["obj"] else "not_evaluated",
                           obj=obj,action=act,current=curr["line"],due=curr["beat"]+1,
                           paths=sorted(edges),external=seed["line"] if seed and
                           (seed["obj"],seed["action"]) == (obj,act) else None,
                           relevant=obj==d["obj"],supported=support,attention=attention))
    return values


def later_state(p, rows, coverage):
    last = p["previous"]
    f, d = last["prediction"], p["request"]
    elapsed, hits, removed = [], [], []
    active = last["active"]
    saw_gaze = False
    interrupted = False
    switched = False
    for r in rows:
        local = r["place"] == d["place"] and r["obj"] == d["obj"]
        if r["kind"] == "場面":
            switched = True
            active = r["value"] == "復帰" and d["place"] == r["place"]
        if r["kind"] == "視線":
            saw_gaze = True
            if not local or r["value"] != "向く":
                interrupted = True
        if active and local:
            if r["kind"] == "動作" and r["value"] == f["action"]:
                hits.append(r["line"])
            if r["value"] == "経過":
                elapsed.append(r["line"])
            if r["value"] == "取り外す":
                removed.append(r["line"])
    attention = bool(last["attention"] and active and not switched and saw_gaze and not interrupted)
    inside = coverage["complete"] and coverage["beat"] == f["due"] and active and not switched
    absent = bool(inside and elapsed and not hits)
    state = last["state"]
    if state not in ("fulfilled","broken"):
        if hits and (coverage["beat"] == f["due"] or last["state"] == "delayed" or (not last["active"] and active)):
            state = "fulfilled"
        elif removed and inside and f["action"] == "開く":
            state = "broken"
        elif absent and attention:
            state = "delayed"
        else:
            state = "unconfirmed"
    return dict(before=last["state"],after=state,active=active,attention=attention,nonarrival=absent,
                gaze=[[r["line"],r["place"],r["obj"],r["value"]] for r in rows if r["kind"]=="視線"],
                elapsed=elapsed,arrived=hits,removal=removed,references=[r["line"] for r in rows],coverage=coverage)


def expected_product(pre, rows, case):
    d = pre["request"]
    mode = admission_mode(pre)
    stages, futures, update, remainder, limited = [], [], None, None, None
    probe = []
    if mode == "candidate":
        stages.append(mode)
        probe = select(rows,case["probe"])
        limited = probe_status(pre,probe)
    if mode == "full" or limited == "material":
        stages.append("full")
        futures = expected_futures(pre,probe,rows)
    if mode == "observe":
        stages.append(mode)
        update = later_state(pre,rows,case["coverage"])
        if not update["active"] and update["after"] == "unconfirmed":
            remainder = dict(question="同じ回・場所に復帰するか",scope=[d["excerpt"],d["turn"]],authorized=False)
    if mode == "fact":
        update = dict(facts=rows,coverage=case["coverage"])
    explicit = None
    if d["questions"] == ["count"]:
        explicit = pre["count"]
    if d["questions"] == ["cue"]:
        explicit = next((r["value"] for r in pre["rows"] if r["turn"]==d["turn"]),None)
    if "update" in d["questions"] and mode=="explicit":
        explicit=pre["previous"]["state"]
    identified = {"cause":bool(pre["cause"]), "arrival":any(f["strength"]=="supported" for f in futures),
                  "effect":any(f["effect_strength"]=="observed" for f in futures),
                  "response":False,"cue":explicit is not None,"count":explicit is not None,
                  "fact":bool(update and update.get("facts")),
                  "update":bool(explicit or (update and update.get("after") in ("delayed","fulfilled","broken")))}
    judgments={q:"identified" if identified[q] else "held" for q in d["questions"]}
    candidates = {}
    current = next((r for r in pre["rows"] if r["turn"]==d["turn"]),None)
    if current:
        for phase,window in (("pre",pre["rows"]),("candidate",probe),("full",rows if "full" in stages else [])):
            for a,b in links(window,current):
                pair=(a["line"],b["line"])
                candidates.setdefault(pair,dict(obj=b["obj"],action=b["value"],refs=list(pair),phase=phase))
    return dict(judgments=judgments,unseen_paths="not_evaluated",actual_at_t0="not_evaluated",decision=mode,candidates=[candidates[pair] for pair in sorted(candidates)],stages=stages,inspection=limited,futures=futures,observation=update,
                explicit=explicit,cause=pre["cause"],remainder=remainder,stop="bounded" if stages else mode,
                delivery=[["R20-B","R9",stage] for stage in stages])


def carry(result, old):
    if old is None:
        f = [x for x in result["futures"] if x["supported"] and x["relevant"]]
        prediction = f[0] if len(f)==1 else None
        return dict(prediction=prediction,state="predicted" if prediction else "unconfirmed",
                    attention=bool(prediction and prediction["attention"]),active=True)
    o = result["observation"]
    if o and "after" in o:
        return dict(prediction=old["prediction"],state=o["after"],attention=o["attention"],active=o["active"])
    return old


def delivery_report(pre, rows, case, product):
    """Report only checks actually reached on this output, after independent reconstruction."""
    expected = expected_product(pre,rows,case)
    require(exact(expected,product), "R9_SEMANTIC_REPLAY")
    routes = expected["delivery"]
    stages = expected["stages"]
    if not stages:
        return dict(routes=[],checks=[],scope="no_R9_registration")
    f = expected["futures"]
    o = expected["observation"]
    return dict(routes=routes,scope="reader/local/narrative",checks=[
        [1,"conditional_vs_arrival",{"prediction":f,"observed":o.get("arrived") if o else None}],
        [2,"history" if o else "not_applicable",pre["previous"]],
        [3,"scope_only",[pre["request"]["viewpoint"],pre["request"]["scope"]]],
        [4,"supplied_paths_only",expected["candidates"]],
        [5,"positional_comparison" if "full" in stages else "not_applicable",[x["paths"] for x in f]],
        [6,"speed_outside_contract",None],[7,"event_density_speed_outside_contract",None],
        [8,"transition_check" if o else "not_applicable",o.get("after") if o else None],
        [9,"no_prescription_or_automatic_dispatch",expected["delivery"]]])


def slot(authority, branch, seq):
    from .r9_contract import ident, integer
    require(ident(branch) and integer(seq,0,64), "LOCATOR")
    return Path(authority) / branch / str(seq)


def load_chain(authority, branch, end):
    tip, root, state, scope, beat = None,None,None,None,None
    for i in range(end+1):
        loc = slot(authority,branch,i)
        terminal = parse((loc/"terminal.json").read_bytes())
        snap = parse((loc/"admission.json").read_bytes())
        require(terminal["branch"]==branch and type(terminal["seq"]) is int and terminal["seq"]==i
                and terminal["parent"]==tip and terminal["root"]==root, "PARENT_RECEIPT")
        require(terminal["admission"]==digest(encoded(snap)), "ADMISSION_CHANGED")
        case = snap["case"]
        original = bytes.fromhex(snap["case_raw"])
        require(digest(original)==snap["expected"] and exact(parse(original),case)
                and exact(case["chain"],[branch,i,root,tip]), "PINNED_MANIFEST")
        require(i==0 or scope==base_scope(case["request"]), "SCOPE_TRANSPLANT")
        require(exact(snap["previous"],state) and snap["parent"]==tip and snap["root"]==root, "HISTORY_OBSERVATION")
        require(terminal["source_version"]==case["sha"] and
                exact(terminal["original_prediction"],(state or {}).get("prediction")) and
                terminal["before"]==(state or {}).get("state"), "OBSERVATION_BINDING")
        receipt=snap["r8_receipt"]
        if receipt:
            old=receipt["case"]
            t=receipt["terminal"]
            require(exact(parse(bytes.fromhex(receipt["case_bytes"])),old)
                    and digest(bytes.fromhex(receipt["case_bytes"]))==receipt["expected_case"]
                    and receipt["verification"]["verdict"]=="PASS_LIMITED" and t["sufficient"] is True
                    and t["journal_sha"]==receipt["journal_sha"] and t["outcome_sha"]==digest(encoded(receipt["outcome"]))
                    and t["result_sha"]==digest(encoded(receipt["result"]))
                    and receipt["history_key"]==receipt["result"]["key"],"R8_CUSTODY")
            d=case["request"]
            binding=dict(condition=receipt["outcome"]["condition"],scope=old["scope"],
                         item=old["premise"].splitlines()[0].split("|")[3],operation="custody_and_presentation")
            require(old["scope"]==[d["actor"],d["place"],d["day"]] and binding["item"]==d["obj"]
                    and exact(binding,snap["cause"]), "R8_TARGET")
        else:
            require(snap["cause"] is None, "UNSOURCED_R8")
        rows = checked_case(case, bytes.fromhex(snap["raw"]), i)
        require(i==0 or case["coverage"]["beat"]>beat, "OBSERVATION_ORDER")
        require(digest(snap["procedure"].encode("utf8"))=="9f695a0a144e30bcfce5f303ad4caafa94b838e41c81af4a677e05665b2e778e","REFERENCE_GATE")
        p = projection(case,rows,snap["cause"],state)
        result = expected_product(p,rows,case)
        require(terminal["product"]==digest(encoded(result)) and exact(terminal["observation"],result["observation"]), "PRODUCT_BINDING")
        wire = parse((loc/"wire.json").read_bytes())
        require(terminal["wire"]==digest(encoded(wire)) and
                exact(wire,[parse(line) for line in (loc/"supply.jsonl").read_bytes().splitlines()]), "WIRE_BINDING")
        grants=[parse(line) for line in (loc/"grants.jsonl").read_bytes().splitlines()]
        require(exact(grants,[[parse(bytes.fromhex(w["request"]))[0],digest(bytes.fromhex(w["reply"]))] for w in wire]),"GRANT_ORDER")
        check_wire(p,rows,case,result,wire,snap["procedure"])
        assessment=parse((loc/"routed-audit.json").read_bytes())
        require(exact(assessment,delivery_report(p,rows,case,result)) and terminal["assessment"]==digest(encoded(assessment)), "AUDIT_DELIVERY")
        require(exact(terminal["delivery"],result["delivery"]), "DELIVERY")
        state = carry(result,state)
        require(exact(terminal["state"],state), "STATE_BINDING")
        tip = digest(encoded(terminal))
        if root is None:
            root = tip
        scope = base_scope(case["request"])
        beat = case["coverage"]["beat"] if i else scope["beat"]
    return tip,root,state,scope,beat


def check_wire(pre,rows,case,product,wire,procedure):
    wanted = [("pre",None,pre),("decision",product["decision"],None)]
    for stage in product["stages"]:
        wanted.append(("register",stage,procedure))
        if stage=="candidate":
            wanted.append(("probe",None,select(rows,case["probe"])))
            wanted.append(("inspection",product["inspection"],None))
        elif stage=="full":
            wanted.append(("body",None,rows))
        else:
            wanted.append(("later",None,dict(rows=rows,coverage=case["coverage"])))
    if product["decision"]=="fact":
        wanted.append(("later",None,dict(rows=rows,coverage=case["coverage"])))
    wanted.append(("finish",product,None))
    accepted = []
    for record in wire:
        op,arg = parse(bytes.fromhex(record["request"]))
        response = parse(bytes.fromhex(record["reply"]))
        if response["ok"] is True:
            accepted.append([op,arg,response["data"]])
        else:
            require(exact(response,{"ok":False,"data":None}), "DENIED_PAYLOAD")
    require(exact(accepted,wanted), "WIRE_PROJECTION_OR_ORDER")


def inspect_run(authority, branch, seq, output):
    try:
        loc=slot(authority,branch,seq)
        saved=parse((Path(output)/"run.json").read_bytes())
        if (loc/"failure.json").exists():
            failure=parse((loc/"failure.json").read_bytes())
            if failure["retained_run"]:
                require(digest(encoded(saved))==failure["retained_run"], "INCOMPLETE_SAVE_CHANGED")
            else:
                require(exact(saved,failure), "FAILURE_CHANGED")
            return {"verdict":failure["verdict"],"reason":failure["stage"]}
        load_chain(authority,branch,seq)
        t=parse((loc/"terminal.json").read_bytes())
        require(digest(encoded(saved))==t["saved"] and saved["branch"]==branch and saved["seq"]==seq
                and saved["parent"]==t["parent"] and saved["root"]==t["root"]
                and digest(encoded(saved["result"]))==t["product"], "SAVED_RUN")
        return {"verdict":"PASS_LIMITED","reason":"independent_replay"}
    except (FileNotFoundError,PermissionError):
        return {"verdict":"UNCONFIRMED","reason":"AUTHORITY_OR_RECORD_UNAVAILABLE"}
    except (ValueError,KeyError,TypeError,IndexError,OSError) as e:
        return {"verdict":"VIOLATION","reason":str(e)}


def audit_paths(q,r):
    from .text_evidence import checked,stamp
    facts={x["id"]:stamp(x["quote"]) for x in checked(q)}
    require(type(q["turn"])==int and q["turn"]>0 and q["paths"] and
            len(r["paths"])==len(q["paths"])==len(set(x["id"] for x in q["paths"])),"FUTURE_COUNT")
    for a in q["paths"]:
        require(set(a)<=set("id perspective scale expected pressure basis condition test".split()) and
                all(isinstance(a[k],str) and a[k].strip() for k in ("id","expected","perspective","scale","pressure"))
                and isinstance(a["basis"],list) and a["basis"],"FUTURE_DEFINITION")
        require(r["paths"][a["id"]]==dict(opened=a,anchors=[facts[k] for k in a["basis"]],
                changes=[],still_open=True,actual=None),"HINDSIGHT")
    require(r==dict(scope=q["scope"],model="paths",origin=stamp(q),opened=q["turn"],
            through=q["turn"],paths=r["paths"],qualification="situated expectations, not requirements",
            basis=q.get("hypothesis")),"FUTURE_PIN")


def audit_movements(q,r):
    from .text_evidence import checked,stamp
    from .full_audit import read_journal
    # Walk the actual receipts, including unaltered paths. No calls into the worker.
    chain=[]
    while True:
        chain.append((q,r))
        t=q["prior"]
        j=read_journal(Path(t["root"]))
        require([a for a,_,_ in j]==["REQUEST","REGISTER","RESULT","AUDIT_RECEIVED"] and
                j[-1][2]==t["head"] and j[1][1]==dict(unit=t["unit"],request=t["request"]) and
                j[-1][1]==dict(unit=t["unit"],body=t["result"],meaning="NOT_CERTIFIED"),"FUTURE_TICKET")
        q,r=j[0][1],j[2][1]
        require(stamp(q)==t["request"] and stamp(r)==t["result"] and q["turn"]<chain[-1][0]["turn"],"FUTURE_TIME")
        if t["unit"]=="U4":break
        require(t["unit"]=="U4-follow","FUTURE_OWNER")
    audit_paths(q,r)
    last=r
    for q,r in reversed(chain):
        facts={a["id"]:a for a in checked(q)}
        changes={m["path"]:m for m in q["movements"]}
        require(len(changes)==len(q["movements"])>0 and changes.keys()<=last["paths"].keys() and
                last["paths"].keys()==r["paths"].keys() and last["scope"]==q["scope"],"FUTURE_BRANCH")
        require(r==dict(last,paths=r["paths"],through=q["turn"],carried=sorted(last["paths"].keys()-changes.keys()),
                changed=sorted(changes),parent=stamp(last),branch=q.get("branch")),"FUTURE_INHERIT")
        for key,before in last["paths"].items():
            after=r["paths"][key]
            if key not in changes:
                require(before==after,"FUTURE_CARRY")
                continue
            v=changes[key]
            require(isinstance(v["basis"],list) and v["basis"] and all(v[a].strip() for a in ("change","reason")) and
                    set(v)<=set("path basis change reason actual open reopen transformation condition_met condition_basis actual_basis frame".split()) and
                    all(type(v[a]) in (bool,type(None)) for a in ("actual","open")),"MOTION")
            require(v.get("condition_met") is None or type(v["condition_met"]) is bool,"MOTION_CONDITION")
            if "frame" in v:require(isinstance(v["frame"],str) and v["frame"].strip(),"MOTION_FRAME")
            for name,judgment in [("actual_basis","actual"),("condition_basis","condition_met")]:
                if name not in v:continue
                group=v[name]
                require(isinstance(group,list) and (v.get(judgment) is None or len(group)>0)
                        and all(isinstance(i,str) for i in group) and set(group)<=set(v["basis"]),"MOTION_BASIS")
            if before["still_open"] is False and v["open"] is True:require(v["reopen"].strip(),"REOPEN")
            data=[facts[k] for k in v["basis"]]
            require(all(type(x["first"])==int and 0<x["first"]<=q["turn"] for x in data),"READER_TIME")
            fresh=[x["id"] for x in data if x["first"]>last["through"]]
            phase="retrospective" if not fresh else ("mixed" if len(fresh)<len(data) else "later_material")
            delta=dict(turn=q["turn"],reading=v,later=fresh,exposure=phase,witnesses=[stamp(x["quote"]) for x in data])
            if q.get("clock")=="path":
                since=max([last["opened"]]+[d["turn"] for d in before["changes"]])
                after_cut=[]
                segment_map={}
                fresh=[]
                for fact in data:
                    first=[]
                    ref=fact["quote"]
                    cursor=ref["begin"]
                    for a,b,t in fact["segments"]:
                        require(all(type(u)==int for u in [a,b,t]) and a==cursor and a<b<=ref["end"]
                                and 0<t<=q["turn"] and (not first or t!=first[-1]),"PRESENTATION_PART")
                        ref["text"].encode()[a-ref["begin"]:b-ref["begin"]].decode()
                        first.append(t)
                        cursor=b
                    require(cursor==ref["end"] and min(first)==fact["first"],"PRESENTATION_EXTENT")
                    if all(t>since for t in first):fresh.append(fact["id"])
                    after_cut.extend(t>since for t in first)
                    segment_map[fact["id"]]=fact["segments"]
                delta.update(since=since,segments=segment_map,later=fresh,
                    exposure="mixed" if len(set(after_cut))>1 else "later_material" if after_cut[0] else "retrospective")
            require(after==dict(before,changes=before["changes"]+[delta],still_open=v["open"],actual=v["actual"]),"FUTURE_HISTORY")
        last=r


def check_forecast(q,r):
    if q.get("model")=="paths":return audit_paths(q,r)
    from .text_evidence import stamp,receive
    from .full_audit import check_text_binding
    if q.get("cause"):
        c=receive(q["cause"],"U3",check_text_binding)
        require((c["condition"],c["actor"],c["scope"])==("BOUND",q["actor"],q["scope"]) and c["at"]<=q["now"],"CAUSE")
    events={}
    for row in q["interpretations"]:
        require(row["at"]<=q["now"]<q["due"],"POST")
        if any(row[x]!=q[x] for x in ("actor","place","obj")):continue
        events.setdefault(row["at"],[]).append((row["role"],row["value"]))
    result={}
    require(q["now"]<q["due"]<=q.get("until",q["due"]) and q["minimum"]>=1,"WINDOW")
    if "links" in q:
        require(q["links"] and q["step"] is None,"CALENDAR")
        for src,dst in q["links"]:
            points=[row for row in q["interpretations"] if row["id"] in (src,dst) and
                    all(row[field]==q[field] for field in ("place","obj","actor"))]
            require(len(points)==2,"WITNESSES")
            left,right=sorted(points,key=lambda r:r["at"])
            require(left["id"]==src and right["id"]==dst and left["at"]<right["at"] and
                    (left["role"],right["role"],left["value"])==("cue","outcome",q["signal"]),"LINK")
            values=result.setdefault(str(left["at"]),[])
            if right["value"] not in values:values.append(right["value"]);values.sort()
    else:require(q["step"]>0,"STEP")
    for t,items in ([] if "links" in q else events.items()):
        causes=events.get(t-q["step"],[])
        if ("cue",q["signal"]) in causes:
            values=sorted({v for tag,v in items if tag=="outcome"})
            if values:result[str(t-q["step"])]=values
    unique=set(sum(result.values(),[]))
    enough=len(result)>=q["minimum"] and len(unique)==1
    require(r==dict(scope=q["scope"],pre=stamp(q),due=q["due"],forecast=unique.pop() if enough else None,
                    support=result,state="EXPECTED" if enough else "UNRESOLVED",actual=None),"PREDICTION")


def check_follow(q,r):
    if q.get("model")=="paths":return audit_movements(q,r)
    from .text_evidence import receive
    from .full_audit import read_journal
    f=receive(q["prior"],"U4",check_forecast)
    old=read_journal(Path(q["prior"]["root"]))[0][1]
    require(f["scope"]==q["scope"] and all(q["site"][k]==old[k] for k in ("place","obj","actor")),"SCOPE")
    facts=[]
    for row in q["interpretations"]:
        require(old["now"]<row["at"]<=q["at"],"HINDSIGHT")
        if f["due"]<=row["at"]<=old.get("until",f["due"]) and all(row[k]==old[k] for k in ("place","obj","actor")):facts.append(row)
    active=not any(row["role"]=="interrupted" for row in facts)
    tags={v["role"] for v in facts if v["value"]==f["forecast"]}
    value="UNRESOLVED"
    if active and f["forecast"]:
        if "outcome" in tags:
            if "excluded" not in tags:value="FULFILLED"
        elif q["complete"] and q["at"]>=old.get("until",f["due"]):
            if "excluded" in tags:value="BROKEN"
            elif any(v["role"]=="elapsed" for v in facts):value="DELAYED"
    require(r==dict(prediction=f,active=active,after=value,observed=[v["id"] for v in facts]),"OBSERVATION")
