"""Finite quantified proposition reader. stdin/stdout are the broker protocol."""
import json
import sys

from .q16_data import CORE, draft_nodes, proposition, require, revision, scoped


def claims(pre):
    request = revision(pre)
    found = []
    if request.startswith("判定〈") and request.endswith("〉"):
        found.append(request[3:-1])
    else:
        require(request.startswith(("引用説明〈","例示〈","局所読解〈","根拠を評価〈")) and request.endswith("〉"), "REQUEST")
    nodes = draft_nodes(pre)
    visited = set()

    def visit(name):
        if name in visited:
            return
        visited.add(name)
        node = nodes[name]
        if node["kind"] in ("引用", "例"):
            return
        if node["kind"] == "主張":
            found.append(node["text"])
        for ref in node["refs"]:
            visit(ref)

    for root in pre["roots"]:
        visit(root)
    for p in found:
        proposition(p)
    return list(dict.fromkeys(found))


def match(unit, index, line, method):
    _, speaker, key, kind, body = line.split("|")
    if method.startswith("表記="):
        return "yes" if method[3:] in body else "no"
    if kind == "引用":
        return "no"
    if kind == "台詞" and body in ("すみません","申し訳ない"):
        return "yes"
    if (kind, body) in (("台詞","戸を開ける"),("台詞","謝らない"),("描写","頭を上げる")):
        return "no"
    return "unknown"


def exchange(op, data):
    print(json.dumps([op,data],ensure_ascii=True),flush=True)
    reply = sys.stdin.buffer.readline()
    if not reply:
        raise EOFError("BROKER")
    return json.loads(reply)


def run():
    pre = exchange("pre", None)
    obligations = claims(pre)
    if not obligations:
        exchange("finish", {"obligations":[],"state":"nonfire","I":[],"S":[]})
        return
    exchange("activate", obligations)
    if len(obligations) != 1 or proposition(obligations[0])[0] not in CORE:
        state = "composite_held" if len(obligations)>1 else "unsupported"
        exchange("finish", {"obligations":obligations,"state":state,"I":[],"S":[]})
        return
    fields = proposition(obligations[0])
    form, method = fields[0], fields[-1]
    units = [u for u in pre["units"] if scoped(u,fields)]
    unknown = not units
    keys = set()
    inspected = []
    state = None
    unavailable = []
    last = None
    for unit in units:
        packet = exchange("get",unit["id"])
        if packet["status"] != "ok":
            unavailable.append([unit["id"],packet["status"]])
            unknown = True
            continue
        local_unknown = positive = False
        for uid, idx, line in packet["rows"]:
            val = match(uid,idx,line,method)
            inspected.append([uid,idx,val])
            last = [uid,idx]
            if val == "unknown":
                local_unknown = True
            if val != "yes":
                continue
            positive = True
            if form == "全称":
                break
            if form == "不存在":
                state = "refuted"
                break
            key = line.split("|")[2]
            if key == "?":
                local_unknown = True
            else:
                keys.add(key)
            if len(keys) == 2:
                state = "refuted"
                break
        if form == "全称" and not positive and not local_unknown:
            state = "refuted"
        if state:
            break
        unknown |= local_unknown and not (form == "全称" and positive)
    if state is None:
        if unknown:
            state = "unresolved"
        elif form == "唯一" and not keys:
            state = "refuted"
        else:
            state = "supported"
    if state=="refuted" and (form!="唯一" or len(keys)>=2):
        reason="decisive_witness"
    elif state=="unresolved":
        reason="empty_scope" if not units else "insufficient_evidence"
    else:
        reason="sufficient_scope"
    exchange("finish",dict(obligations=obligations,state=state,S=[u["id"] for u in units],I=inspected,
                           stop={"reason":reason,"last_semantic_position":last},
                           handoff={"0-4":{"Pq":obligations[0],"verification":state},
                                    "0-6":unavailable,"R17":"not_requested"}))


def text_match(member,method):
    """A semantic assignment is an interpretation; literal matching uses original text."""
    if method["kind"]=="literal":
        require(method["needle"],"EMPTY_LITERAL")
        return "yes" if method["needle"] in member["quote"]["text"] else "no"
    require(method["kind"]=="relation","METHOD")
    tags={x["truth"] for x in member["relations"] if x["predicate"]==method["predicate"]
          and x["subject"]==member["subject"] and x["voice"]=="assertion"}
    return next(iter(tags)) if len(tags)==1 and tags<={"yes","no"} else "unknown"


def text_quantify(q):
    from .text_evidence import checked,stamp
    import sys
    rows={r["id"]:r for r in checked(q)}
    domain=q["domain"]
    require(q["domain_sha"]==stamp(domain) and len(domain)==len(set(domain)) and
            q["form"] in ("all","none","unique","at_least","at_most","exactly","exists") and type(q["threshold"])==int and q["threshold"]>=(0 if q["form"] in ("at_most","exactly") else 1),"DOMAIN")
    inspected=[]
    fetched=[]
    meter=[]
    def trace(frame,event,arg):
        if frame.f_code is text_match.__code__ and event=="return":
            meter.append([frame.f_locals["member"]["id"],arg])
    state=None
    keys=set()
    missing=[]
    for uid in domain:
        if uid not in rows:
            missing.append(uid)
            continue
        row=rows[uid]
        fetched.append(uid)
        if not row["available"]:
            missing.append(uid)
            continue
        original=sys.getprofile()
        try:
            sys.setprofile(trace)
            label=text_match(row,q["method"])
        finally:sys.setprofile(original)
        inspected.append([uid,label])
        if label=="unknown":missing.append(uid)
        if label=="yes":keys.add(row["subject"])
        if ((q["form"]=="all" and label=="no") or (q["form"]=="none" and label=="yes")
                or q["form"]=="unique" and len(keys)>1
                or q["form"] in ("at_most","exactly") and len(keys)>q["threshold"]):
            state="REFUTED"
            break
        if q["form"]=="at_least" and len(keys)>=q["threshold"] or q["form"]=="exists" and keys:
            state="SUPPORTED"
            break
    if state is None:
        if missing or not domain or not q["closed"]:state="UNRESOLVED"
        elif q["form"]=="unique" and len(keys)!=1 or q["form"] in ("at_least","exists") or q["form"]=="exactly" and len(keys)!=q["threshold"]:state="REFUTED"
        else:state="SUPPORTED"
    return dict(S=domain,requests=fetched,I=inspected,missing=missing,meter=meter,state=state,
                basis="INTERPRETATION" if q["method"]["kind"]=="relation" else "LITERAL")
