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


if __name__ == "__main__":
    run()
