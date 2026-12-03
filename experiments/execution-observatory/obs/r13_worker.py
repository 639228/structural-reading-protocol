"""Child controller. Its only material source is the parent's line protocol."""
import sys
from . import r13_match as match
from .r13_data import (BEAT, BLANK, BYPASS, DEFER, ENDS, HOLD, KNOWN, OPEN, PROCESS,
                       SIDE, STATE, WAIT, decoded, digest, encode, parse)


def rpc(op, value=None):
    sys.stdout.buffer.write(encode([op,value])+b"\n")
    sys.stdout.buffer.flush()
    ok, result = parse(sys.stdin.buffer.readline())
    if not ok:
        raise ValueError(result)
    return result


def run():
    pre = rpc("pre")
    q, rows = pre["request"], pre["rows"]
    ctx = {k:q[k] for k in ("version","scene","u","t","main")}
    cache = {p["n"]:p for p in pre["focus"]}
    facts, route = {}, []
    receipt = {n:["pre",pre["nonce"],n,p["sha"]] for n,p in cache.items()}
    calls = {}
    cited = []
    pending = []
    def finish(state, reason, owner=None):
        companions = [k for k in q["known"] if k["kind"] in ("cause","prediction","desire")]
        checks = [] if not route else ["checked" if state in ("required","negative","handoff") else "limited",
                   "checked" if state in ("required","negative") else "not-applicable" if state=="pending" else "not-reached",
                   "checked" if q["note"] or reason=="quote" or state=="required" else "not-applicable"]
        origins = [decoded(cache[i])[4] for i in cited if decoded(cache[i])[3] not in ("N","Q")]
        kind = None
        if len(origins)==1 and origins[0] in ("AかBか",q["u"]+"案を採決にかけたい"):
            kind = "answer" if origins[0]=="AかBか" else "proposal"
        explicit = [decoded(cache[i])[4] for i in cited if decoded(cache[i])[3]=="N" and decoded(cache[i])[4] in ENDS]
        report = dict(target=q["u"], point=q["t"], main=q["main"], basis=q["known"],
                      response_target=q["u"] if state=="required" or reason=="processed" else None,
                      **{"class":kind if state=="required" or reason=="processed" else None},
                      processing=explicit[-1] if explicit and reason=="processed" else None,
                      prior_requirement_processed=False, route=route, outcome=state, reason=reason, owner=owner, pending=pending,
                      companions=companions, evidence=cited, delivery=[] if not route else [["R20-B","R13",checks]])
        items = []
        if route:
            for item,verdict in zip(("distinction","target-and-class","desire"),checks):
                items.append(dict(item=item,status=verdict,target=q["u"],
                                  positions=list(cited) if verdict in ("checked","limited") else []))
        report["items"] = items
        rpc("finish",report)

    def register(phase):
        rpc("register",phase)
        route.append(phase)

    def identify(n):
        if n in facts:
            packet = cache[n]
            ref = {k:packet[k] for k in ("n","offset","size","sha","version","scene","u")}
            ref.update(received=receipt[n],point=q["t"])
            rpc("raw-ref",ref)
            rpc("reuse",dict(ref,function="F",call=calls[n],source=pre["source"],runtime=pre["runtime"],
                             args=digest(encode([ctx,packet])),result=facts[n][0],binding=facts[n][1]))
            return facts[n][0]
        if n not in cache:
            if n in q["focus"]:
                return None
            packet = rpc("get",n)
            if packet is None:
                return None
            cache[n] = packet
            receipt[n] = ["ack",pre["nonce"],n,digest(bytes.fromhex(packet["raw"]))]
            rpc("ack",receipt[n])
        packet = cache[n]
        value = match.F(ctx,packet)
        key = digest(encode(["F",ctx,packet,value]))
        calls[n] = len(calls)+1
        facts[n] = (value,key)
        if n not in cited:
            cited.append(n)
        return value

    relevant = [r for r in rows if r["u"] == q["u"]]
    main = q["main"]
    if main == "全件が処理されたか":
        return finish("unsupported","quantifier","0-16")
    if main in KNOWN:
        typ = ("fact","prediction","cause")[KNOWN.index(main)]
        return finish("no-start","known" if any(k["kind"]==typ for k in q["known"]) else "premise-missing")
    if main == STATE and any(k["kind"]=="fact" and k["quote"] in (DEFER,BLANK) for k in q["known"]):
        return finish("no-start","known")
    focus = q["focus"]
    initial = [decoded(p) for p in pre["focus"]]
    has_open = any(r[3:] == ["N",OPEN] for r in initial) or any(k["kind"]=="fact" and k["quote"]==OPEN for k in q["known"])
    direct = (main == STATE and any(r["lane"]=="状態" for r in relevant)) or (
        main not in (STATE,WAIT) and has_open and any(r[3] not in ("Q","N") for r in initial))
    if not direct:
        visible = any((a not in ("Q","N") and (w=="AかBか" or w.endswith("案を採決にかけたい") or w in ("返してほしい","異議を申し立てる","和解したい"))) or
                      (a=="N" and w in (OPEN,BLANK,DEFER,HOLD)) for _,_,_,a,w in initial)
        attribution = bool(q["note"]) and any(rows[i-1]["lane"] in ("引用","発話") for i in pre["links"])
        if not pre["links"] or not (visible or attribution):
            return finish("no-start","no-candidate")
        register("candidate")
        for n in focus:
            if identify(n) is None:
                return finish("unconfirmed","inaccessible")
        for n in pre["links"][:2]:
            if n not in facts and identify(n) is None:
                return finish("unconfirmed","inaccessible")
            # Attribution alone can settle this claim only with its relevant positions covered.
            quote_scope = (pre["complete"] and all(i in facts for i in pre["links"])
                           and not any(r["lane"] in ("状態","手続") for r in relevant)
                           and (q["note"] or all(value[0]=="quote" for value in facts.values())))
            pair = match.R(ctx,"candidate",[cache[i] for i in sorted(facts)],None,
                           "attribution-only" if quote_scope else "limited")
            if pair[0] == "handoff":
                return finish("handoff","other-owner",pair[1])
            if pair[0] == "nonmaterial":
                return finish(*pair)
            if pair[0] == "material":
                break
        else:
            reason = "window-limit" if len(pre["links"])>2 else "no-additional" if pre["complete"] else "location-unknown"
            return finish("unconfirmed",reason)
    register("full")
    lanes = ("状態","発話","手続") if main==STATE else ("発話","状態","手続","引用")
    selected = [r["n"] for r in relevant if r["lane"] in lanes]
    if len(selected)>8:
        return finish("unconfirmed","window-limit")
    coverage = "complete" if pre["complete"] else "location-unknown"
    # Rebind the necessary previously identified rows first, then acquire new rows.
    order = [i for i in selected if i in facts]+[i for i in selected if i not in facts]
    for n in order:
        if identify(n) is None:
            coverage = "inaccessible"
    material = [cache[i] for i in selected if i in cache]
    state_rows = [p for p in material if p["lane"] in ("状態","手続") or main==STATE and p["lane"]=="発話"]
    state = match.S(ctx,state_rows,coverage)
    pending.extend(state["positions"])
    if main == STATE:
        answer = state["status"]
        if answer in ("pending","blank-vote-closed"):
            return finish("pending","state" if answer=="pending" else answer)
        if answer in ("answer-recorded","closed-without-answer","proposal-decided"):
            return finish("resolved",answer)
        return finish("unconfirmed",answer)
    result = match.R(ctx,"full",material,state,coverage)
    return finish(*result)
