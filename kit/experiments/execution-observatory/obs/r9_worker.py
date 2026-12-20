"""Child evaluator. Its entire semantic input arrives on stdin, one window at a time."""
import json
import sys

from .r9_contract import same_site, source_pair


def exchange(op, value=None):
    print(json.dumps([op, value], ensure_ascii=True), flush=True)
    reply = json.loads(sys.stdin.readline())
    if not reply["ok"]:
        raise ValueError("denied " + op)
    return reply["data"]


def current_row(pre):
    return next((r for r in pre["rows"] if r["turn"] == pre["request"]["turn"]), None)


def pairs(rows, current):
    if current is None:
        return []
    return [(a, b) for a in rows for b in rows if source_pair(a, b, current)]


def gate(pre):
    d, q, current = pre["request"], pre["request"]["questions"], current_row(pre)
    if "update" in q:
        if pre["previous"]["state"] in ("fulfilled","broken"):
            return "explicit"
        return "observe" if pre["previous"]["prediction"] else "hold"
    if "fact" in q:
        return "fact"
    if not set(q) & {"arrival", "effect"}:
        if ("count" in q and pre["count"] is None) or "response" in q or ("cause" in q and not pre["cause"]) or ("cue" in q and not current):
            return "hold"
        return "explicit"
    if not current:
        return "hold"
    seed = d["seed"]
    if seed and not any(r["line"] == seed["line"] and r["kind"] == "動作" and
                        (r["obj"], r["value"]) == (seed["obj"], seed["action"]) for r in pre["rows"]):
        return "hold"
    if any(same_site(a, d) and same_site(b, d) for a, b in pairs(pre["rows"], current)):
        return "full"
    return "candidate" if pre["probe_available"] or len(pre["rows"]) == 1 else "hold"


def inspect(pre, rows):
    if not rows:
        return "unknown"
    links = pairs(rows, current_row(pre))
    return "material" if any(same_site(a, pre["request"]) and same_site(b, pre["request"])
                             for a, b in links) else "nonmaterial"


def identify(pre, probe, body):
    d, c = pre["request"], current_row(pre)
    paths = {}
    for phase, rows in (("pre", pre["rows"]), ("candidate", probe), ("full", body)):
        for a, b in pairs(rows, c):
            family = (b["obj"], b["value"])
            paths.setdefault(family, {}).setdefault((a["line"], b["line"]), phase)
    seed = d["seed"]
    if seed:
        paths.setdefault((seed["obj"], seed["action"]), {})
    result = []
    for (obj, action), evidence in sorted(paths.items()):
        supporting = set()
        for first, last in evidence:
            a, b = body[first-1], body[last-1]
            competing = any(x["turn"] == b["turn"] and x["beat"] == b["beat"] and
                            same_site(x, d) and x["kind"] == "動作" and x["value"] != action for x in body)
            cut = any(x["kind"] == "場面" and first < x["line"] < last for x in body)
            if same_site(a, d) and same_site(b, d) and not competing and not cut:
                supporting.add(a["turn"])
        supported = len(supporting) == 2
        looks = [x for x in body if x["line"] > c["line"] and x["kind"] in ("視線", "場面")]
        last = looks[-1] if looks else None
        attention = last["line"] if supported and last and last["value"] == "向く" and same_site(last, d) else None
        if "effect" not in d["questions"]:
            attention=None
        result.append(dict(strength=("supported" if supported else "unconfirmed") if obj==d["obj"] else "not_evaluated",
                           effect_strength=("observed" if attention else "unconfirmed") if "effect" in d["questions"] and obj==d["obj"] else "not_evaluated",
                           obj=obj, action=action, due=c["beat"]+1, current=c["line"],
                           paths=[[a,b,phase] for (a,b),phase in sorted(evidence.items())],
                           external=seed["line"] if seed and (obj,action)==(seed["obj"],seed["action"]) else None,
                           relevant=obj == d["obj"], supported=supported, attention=attention))
    return result


def observe(pre, packet):
    d, previous = pre["request"], pre["previous"]
    f = previous["prediction"]
    rows, coverage = packet["rows"], packet["coverage"]
    active = previous["active"]
    site = []
    for r in rows:
        if r["kind"] == "場面":
            active = r["value"] == "復帰" and r["place"] == d["place"]
        elif active and same_site(r, d):
            site.append(r)
    scope_clear = active and not any(r["kind"] == "場面" for r in rows)
    at_due = bool(f and coverage["beat"] == f["due"])
    elapsed = [r["line"] for r in site if r["value"] == "経過"]
    hit = [r["line"] for r in site if f and r["kind"] == "動作" and r["value"] == f["action"]]
    removed = [r["line"] for r in site if r["value"] == "取り外す"]
    gazes = [r for r in rows if r["kind"] == "視線"]
    continuing = bool(previous["attention"] and scope_clear and gazes
                      and all(r["value"] == "向く" and same_site(r, d) for r in gazes))
    nonarrival = bool(f and at_due and coverage["complete"] and scope_clear and elapsed and not hit)
    state = "unconfirmed"
    if f and previous["state"] in ("fulfilled", "broken"):
        state = previous["state"]
    elif f and hit and (at_due or previous["state"]=="delayed" or not previous["active"] and active):
        state = "fulfilled"
    elif f and at_due and removed and f["action"] == "開く" and coverage["complete"] and scope_clear:
        state = "broken"
    elif nonarrival and continuing:
        state = "delayed"
    return dict(before=previous["state"], after=state, active=active, attention=continuing,
                gaze=[[r["line"],r["place"],r["obj"],r["value"]] for r in rows if r["kind"]=="視線"],
                nonarrival=nonarrival, elapsed=elapsed, arrived=hit, removal=removed,
                references=[r["line"] for r in rows], coverage=coverage)


def run():
    pre = exchange("pre")
    decision = gate(pre)
    exchange("decision",decision)
    stages, probe, futures, update, notice = [], [], [], None, None
    if decision == "candidate":
        exchange("register", "candidate")
        stages.append("candidate")
        probe = exchange("probe")
        notice = inspect(pre, probe)
        exchange("inspection",notice)
    if decision == "full" or notice == "material":
        exchange("register", "full")
        stages.append("full")
        futures = identify(pre, probe, exchange("body"))
    if decision in ("observe", "fact"):
        if decision == "observe":
            exchange("register", "observe")
            stages.append("observe")
        packet = exchange("later")
        if decision == "observe":
            update = observe(pre, packet)
        else:
            update = {"facts":packet["rows"], "coverage":packet["coverage"]}
    current = current_row(pre)
    q = pre["request"]["questions"]
    answer = pre["count"] if "count" in q else current["value"] if "cue" in q and current else None
    if "update" in q and decision=="explicit":
        answer=pre["previous"]["state"]
    answers={}
    for question in q:
        if question=="cause":
            answered=pre["cause"] is not None
        elif question in ("arrival","effect"):
            answered=any(f["supported"] and (question=="arrival" or f["attention"] is not None) for f in futures)
        elif question=="update":
            answered=answer is not None or (update is not None and update.get("after")!="unconfirmed")
        elif question=="fact":
            answered=bool(update and update["facts"])
        else:
            answered=answer is not None
        answers[question]="identified" if answered else "held"
    remainder = None
    if update and update.get("active") is False and update.get("after") == "unconfirmed":
        remainder = {"question":"同じ回・場所に復帰するか", "scope":[pre["request"]["excerpt"],pre["request"]["turn"]],
                     "authorized":False}
    candidates = {}
    for phase,window in (("pre",pre["rows"]),("candidate",probe)):
        for a,b in pairs(window,current):
            refs = (a["line"],b["line"])
            candidates.setdefault(refs,dict(obj=b["obj"],action=b["value"],refs=list(refs),phase=phase))
    for f in futures:
        for a,b,phase in f["paths"]:
            if phase=="full":
                candidates[(a,b)] = dict(obj=f["obj"],action=f["action"],refs=[a,b],phase=phase)
    result = dict(judgments=answers,unseen_paths="not_evaluated",actual_at_t0="not_evaluated",decision=decision,candidates=[candidates[k] for k in sorted(candidates)], stages=stages, inspection=notice, futures=futures, observation=update,
                  explicit=answer, cause=pre["cause"], remainder=remainder, stop="bounded" if stages else decision,
                  delivery=[["R20-B","R9",s] for s in stages])
    exchange("finish", result)



def horizons(q):
    """A held direction has a location and a present effect, not necessarily a period."""
    from .text_evidence import checked,stamp
    from .material_contract import require
    by={o["id"]:o for o in checked(q)}
    paths={}
    for p in q["paths"]:
        k=p["id"]
        require(isinstance(k,str) and k.strip() and k not in paths,"FUTURE_ID")
        require(all(type(p[a])==str and p[a].strip() for a in ("perspective","scale","expected","pressure")),"FUTURE_POSITION")
        require(set(p)<={"id","perspective","scale","expected","pressure","basis","condition","test"},"NOT_AN_OUTCOME")
        require(type(p["basis"]) is list and p["basis"] and set(p["basis"])<=by.keys(),"FUTURE_GROUND")
        paths[k]=dict(opened=p,anchors=[stamp(by[x]["quote"]) for x in p["basis"]],
                      changes=[],still_open=True,actual=None)
    require(paths and type(q["turn"])==int and q["turn"]>=1,"NO_FUTURE")
    return dict(scope=q["scope"],model="paths",origin=stamp(q),opened=q["turn"],through=q["turn"],
                paths=paths,qualification="situated expectations, not requirements",basis=q.get("hypothesis"))


def later_paths(q):
    from .text_evidence import checked,stamp,receive
    from .r9_audit import check_forecast,check_follow
    from .material_contract import require
    previous=q["prior"]
    root=previous["unit"]=="U4"
    earlier=receive(previous,"U4" if root else "U4-follow",check_forecast if root else check_follow)
    require(q["scope"]==earlier["scope"] and earlier["model"]=="paths" and q["turn"]>earlier["through"],"HORIZON_SCOPE")
    evidence={r["id"]:r for r in checked(q)}
    changed=set()
    for v in q["movements"]:
        k=v["path"]
        require(k not in changed and k in earlier["paths"],"PATH_TARGET")
        changed.add(k)
        current=earlier["paths"][k]
        require(set(v)<={"path","basis","change","reason","open","actual","reopen","transformation",
                         "condition_met","condition_basis","actual_basis","frame"} and
                type(v["basis"]) is list and v["basis"] and set(v["basis"])<=evidence.keys(),"PATH_EVIDENCE")
        require(type(v["open"]) in (bool,type(None)) and type(v["actual"]) in (bool,type(None)),"PATH_STATE")
        require(all(isinstance(v[a],str) and v[a].strip() for a in ("change","reason")),"PATH_REASON")
        require(type(v.get("condition_met")) in (bool,type(None)),"PATH_CONDITION")
        for axis,field in (("condition","condition_met"),("actual","actual")):
            label=axis+"_basis"
            if label in v:
                ids=v[label]
                require(type(ids)==list and all(type(x)==str and x in v["basis"] for x in ids)
                        and (ids or v.get(field) is None),"PATH_ALLOCATION")
        if "frame" in v:require(type(v["frame"])==str and v["frame"].strip(),"PATH_FRAME_TEXT")
        if current["still_open"] is False and v["open"] is True:
            require(type(v.get("reopen")) is str and v["reopen"].strip(),"REOPEN_BASIS")
        episode=[evidence[i] for i in v["basis"]]
        timed=q.get("clock")=="path"
        boundary=earlier["through"]
        if timed:
            boundary=current["changes"][-1]["turn"] if current["changes"] else earlier["opened"]
        new=[i["id"] for i in episode if i["first"]>boundary]
        detail={}
        later=bool(new)
        if timed:
            detail=dict(since=boundary,segments={f["id"]:f["segments"] for f in episode})
            later=any(t>boundary for f in episode for _,_,t in f["segments"])
        current["changes"].append(dict(turn=q["turn"],reading=v,**detail,
            witnesses=[stamp(i["quote"]) for i in episode],later=new,
            exposure="later_material" if len(new)==len(episode) else ("mixed" if later else "retrospective")))
        current.update(still_open=v["open"],actual=v["actual"])
    require(changed,"NO_FOLLOW")
    return dict(earlier,through=q["turn"],parent=previous["result"],branch=q.get("branch"),
                changed=sorted(changed),carried=sorted(set(earlier["paths"])-changed))


def text_forecast(q):
    if q.get("model")=="paths":return horizons(q)
    from .text_evidence import checked,receive,stamp
    from .material_contract import require
    from .full_audit import check_text_binding
    cause=q.get("cause")
    if cause:
        condition=receive(cause,"U3",check_text_binding)
        require(condition["condition"]=="BOUND" and condition["scope"]==q["scope"] and
                condition["actor"]==q["actor"] and condition["at"]<=q["now"],"WRONG_CAUSE")
    rows=checked(q)
    require(all(v["at"]<=q["now"] for v in rows) and q["due"]>q["now"]
            and q["minimum"]>=1 and ("links" in q or q["step"]>0)
            and q.get("until",q["due"])>=q["due"],"FUTURE_LEAK")
    near=[v for v in rows if same_site(v,q) and v["actor"]==q["actor"]]
    samples={}
    if "links" in q:
        by_id={o["id"]:o for o in near}
        require(q["links"] and q["step"] is None,"INTERVAL_CONFLICT")
        for left,right in q["links"]:
            a,b=by_id[left],by_id[right]
            require(a["role"]=="cue" and a["value"]==q["signal"] and b["role"]=="outcome"
                    and a["at"]<b["at"],"REVERSED_LINK")
            key=str(a["at"])
            samples[key]=sorted(set(samples.get(key,[]))|{b["value"]})
    for row in ([] if "links" in q else near):
        if row["role"]=="cue" and row["value"]==q["signal"]:
            values={x["value"] for x in near if x["role"]=="outcome" and x["at"]==row["at"]+q["step"]}
            if values:samples[str(row["at"])]=sorted(values)
    possible={v for vs in samples.values() for v in vs}
    future=next(iter(possible)) if len(possible)==1 and len(samples)>=q["minimum"] else None
    return dict(scope=q["scope"],pre=stamp(q),due=q["due"],forecast=future,support=samples,
                state="EXPECTED" if future else "UNRESOLVED",actual=None)


def text_follow(q):
    if q.get("model")=="paths":return later_paths(q)
    from .text_evidence import receive,checked
    from .r9_audit import check_forecast
    from .material_contract import require
    f=receive(q["prior"],"U4",check_forecast)
    req=q["site"]
    from .full_audit import read_journal
    from pathlib import Path
    old=read_journal(Path(q["prior"]["root"]))[0][1]
    require(q["scope"]==f["scope"] and same_site(req,old) and req["actor"]==old["actor"] and
            q["at"]>old["now"] and all(old["now"]<r["at"]<=q["at"] for r in checked(q)),"TIME_OR_SUBJECT")
    local=[v for v in q["interpretations"] if same_site(v,req) and v["actor"]==req["actor"] and f["due"]<=v["at"]<=old.get("until",f["due"])]
    active=all(v["role"]!="interrupted" for v in local)
    hit=any(v["role"]=="outcome" and v["value"]==f["forecast"] for v in local)
    blocked=any(v["role"]=="excluded" and v["value"]==f["forecast"] for v in local)
    state="UNRESOLVED"
    if f["forecast"] and active and not (hit and blocked):
        if hit:state="FULFILLED"
        elif q["at"]<old.get("until",f["due"]):pass
        elif blocked and q["complete"]:state="BROKEN"
        elif q["complete"] and any(v["role"]=="elapsed" for v in local):state="DELAYED"
    return dict(prediction=f,active=active,after=state,observed=[v["id"]for v in local])

if __name__ == "__main__":
    run()
