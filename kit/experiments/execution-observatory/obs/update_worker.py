import sys
sys.dont_write_bytecode = True

from .update_format import statement, fingerprint, raw, validate_e, validate_s1, check
from .update_supply import verify

from itertools import combinations
from typing import NamedTuple


class Origin(NamedTuple):
    chain: frozenset
    source: str | None
    channel: str | None
    withdrawn: bool

    @property
    def confirmed(self):
        return self.source is not None and self.channel is not None


def trace_origin(doc, records):
    path = set()
    while doc in records and doc not in path:
        path.add(doc)
        node = records[doc]
        if node.get("withdrawn"):
            return Origin(frozenset(path), None, None, True)
        if node["parent"] is None:
            return Origin(frozenset(path), node["source"], node["channel"], False)
        doc = node["parent"]
    path.add(doc)
    return Origin(frozenset(path), None, None, False)


def pair_possible(left, right):
    if left.withdrawn or right.withdrawn or left.chain & right.chain:
        return False
    same_source = left.source is not None and left.source == right.source
    same_channel = left.channel is not None and left.channel == right.channel
    return not (same_source or same_channel)


def old_support_lost(before, after, strength):
    confirmed = {doc for doc, origin in before.items() if origin.confirmed}
    if strength == 2:
        possible = [(a, b) for a, b in combinations(before, 2)
                    if pair_possible(before[a], before[b])]
        established = [(a, b) for a, b in possible if a in confirmed and b in confirmed]
        # A provisional pair can be tested when S1 carries no established pair.
        old_pairs = established or possible
        if old_pairs:
            return not any(pair_possible(after[a], after[b]) for a, b in old_pairs)
    return bool(confirmed) and all(after[doc].withdrawn for doc in confirmed)


def support(s,e,words):
    old=statement(s["judgment"])
    scenes={cell:s["certainty"] for cell in old[-1]}
    witnesses={cell:[] for cell in scenes}
    marks=set()
    prior={r["doc"]:r for r in s["evidence"]}
    arrivals={r["doc"]:r for r in e["lineage"]}
    graph=prior|arrivals
    def extent(lines):
        cells=set()
        for line in lines:
            target,voice,path,axis,value,scope=statement(line)
            if (target,path,axis,value)==(old[0],*old[2:5]) and voice not in ("pointer","hypothesis") and scope:
                cells.update(scope & old[-1])
        return cells
    old_cells={k:extent(r.get("rows",[s["judgment"]])) for k,r in prior.items()}
    added={}
    pending=set()
    uncertain={cell:set() for cell in scenes}
    unknown_at={}
    changed=False
    for k,r in arrivals.items():
        if k in prior: continue
        rows=r.get("rows",words if len(arrivals)==1 else None)
        if rows is None or any(t not in words for t in rows):
            for cell in extent(words): uncertain[cell].add(k)
            continue
        added[k]=extent([line for line in rows if line in words])
    for cell,previous in list(scenes.items()):
        active={k for k,where in old_cells.items() if cell in where}
        incoming={k for k,where in added.items() if cell in where}
        witnesses[cell]=sorted(incoming)
        old_origins = {doc: trace_origin(doc, prior) for doc in active}
        if not incoming and not uncertain[cell] and not any(
            origin.chain.intersection(arrivals) for origin in old_origins.values()
        ):
            continue
        new_origins = {doc: trace_origin(doc, graph) for doc in active | incoming}
        old_roots = {(v.source, v.channel) for v in old_origins.values() if v.confirmed}
        roots = {(v.source, v.channel) for v in new_origins.values() if v.confirmed}
        old_unknown = {doc for doc, v in old_origins.items() if not v.confirmed and not v.withdrawn}
        unresolved = {doc for doc, v in new_origins.items() if not v.confirmed and not v.withdrawn}
        independent=any(a!=b and c!=d for a,c in roots for b,d in roots)
        # Test loss against the former basis even when a single witness survives.
        lost = not independent and old_support_lost(old_origins, new_origins, previous)
        changed |= (old_roots, old_unknown) != (roots, unresolved) or lost
        unresolved |= uncertain[cell]
        if unresolved:
            unknown_at[cell]=sorted(unresolved)
        if unresolved and not independent:
            pending.add(cell)
            marks.add("unverified_origin")
        if not roots:
            if lost:
                scenes[cell] = None
                marks.add("fall")
            continue
        if len({channel for _,channel in roots})==1 and len(roots)>1:
            marks.add("known_shared_channel")
        level=2 if independent else 1
        scenes[cell]=level
        marks.add("rise" if level>previous else "fall" if level<previous else "unchanged")
    return scenes,witnesses,marks,sorted(pending),unknown_at,changed

def admission(s,e):
    if e["request"]=="current observation": return "NONE","CURRENT"
    if e["request"]=="locate record": return "NONE","OTHER_REQUEST"
    if s["subject"]!=e["subject"]: return "NONE","IRRELEVANT"
    if set(e["lost"]) & set(e["required"]) or e["catalog"]=="unavailable": return "NONE","LIMITED"
    if e["peer"] and not e["reference"]: return "NONE","PEER_ONLY"
    if not e["words"] and not e["reference"]:
        if e["lineage"] and support(s,e,[])[5]:
            return ("CANDIDATE" if e["source_form"]=="index" else "DIRECT"),None
        return "NONE","NO_MATERIAL"
    if e["source_form"]=="index" or e["peer"]: return "CANDIDATE",None
    old=statement(s["judgment"])
    parsed=[statement(x) for x in e["words"]]
    if all(x[0:1]+x[2:]==old[0:1]+old[2:] for x in parsed) and len(s["recognized"])==1 and support(s,e,e["words"])[2]=={"unchanged"}: return "NONE","UNCHANGED"
    if all(x[1]=="pointer" or x[-1] is None or (x[3]=="tone" and not e["confirmed"]) for x in parsed): return "CANDIDATE",None
    return "DIRECT",None

def retrospect(s):
    if s["question"] not in ("state","storage"): return "outside_retrospect"
    available,acquired,used=[s[k] for k in ("available_at_t1","acquired_at_t1","used_at_t1")]
    if any(x is None for x in (available,acquired,used)): return "unreconstructible"
    old=statement(s["judgment"])
    def opposes(r):
        t=statement(r)
        return t[1] in ("instrument","correction") and t[0]==old[0] and t[2:4]==old[2:4] and t[4]!=old[4] and bool(t[5] and t[5]&old[5])
    if any(opposes(r) for r in used): return "inappropriate"
    if any(opposes(r) for r in available) or s["judgment"] not in used: return "reserved"
    return "appropriate"

def inspect_rule(wire,authority):
    state=verify(wire,authority)
    if state!="received": return {"error":state}
    n=wire["part"]; b=bytes.fromhex(wire["data"])
    tokens={"ROW39":"観察可能な発火徴候","R18":"重要な更新では更新対象の過去本文を実際に読み直す","cp17f3":"実質的な更新は存在しないのか","cp32f3":"証拠状態・確定度","0-9":"履歴を上書きしない","0-19":"関係的成立と射程","R3":"四択にしない"}
    word=tokens[n].encode(); offset=b.find(word)
    if offset<0: return {"error":"unresolved norm"}
    return dict(part=n,sha256=fingerprint(b),offset=offset,clause=word.decode())

def compare(old_raw,s,e,words):
    check(fingerprint(old_raw)==s["past_sha"],"wrong previous edition")
    old_lines=[line.decode() for line in old_raw.rstrip(b"\n").split(b"\n")]
    check(s["judgment"] in old_lines,"unattested old judgment")
    old=statement(s["judgment"])
    items=[]
    for line in words:
        t,voice,path,axis,value,new=statement(line)
        if t!=old[0]: continue
        prev=old[-1]; common=prev&new if new is not None else set()
        marks=[]
        rel="undetermined" if new is None else "equal" if new==prev else "disjoint" if not common else "contains" if new<prev else "within" if prev<new else "overlap"
        marks.append(rel)
        dropped=False
        if new is None: pass
        elif voice=="pointer": marks.append("unverified_path")
        elif path!=old[2] or not common: marks.append("parallel")
        elif axis!=old[3]:
            if axis=="tone":
                def attested(body,version):
                    return any(c["version"]==version and c["sha256"]==fingerprint(body) and c["length"]==len(body) and set(c["condition"])==new for c in e["confirmed"])
                current=("\n".join(words)+"\n").encode()
                if attested(current,e["version"]):
                    known=attested(old_raw,s["version"])
                    marks+=["addition","old_attested" if known and line in old_lines else "later_attested" if known else "old_undetermined"]
                else: marks.append("outside_meaning")
            else: marks.append("addition")
        elif value==old[4]: marks.append("survives")
        elif voice in ("instrument","correction") and {value,old[4]}=={"open","closed"}:
            marks.append("refuted" if voice=="instrument" else "corrected");dropped=True
        else:
            marks.append("competition")
            if voice=="assertion" and {value,old[4]}=={"open","closed"}: marks.append("contradiction")
        rivals=[]
        for source in old_lines:
            rival=statement(source)
            signature="/".join(rival[2:5])
            if rival[1]=="hypothesis" and rival[2:4]==old[2:4] and rival[4]!=old[4] and signature in s["recognized"] and rival[5]:
                rivals.append(rival[5]&prev)
        resolved=set();remaining=set()
        for scope in rivals:
            affected=scope & common if voice=="instrument" and value==old[4] and path==old[2] and axis==old[3] else set()
            affected={c for c in affected if s["certainty"]==1 and support(s,e,words)[0][c]==2}
            resolved.update(affected);remaining.update(scope-affected)
        if resolved: marks.append("resolved_competition")
        if remaining: marks.append("residual_competition")
        if new is not None and prev-new: marks.append("survives")
        items.append(dict(row=line,resolved=sorted(resolved),competing=sorted(remaining),relation=rel,intersection=sorted(common) if new is not None else None,old_only=sorted(prev-new) if new is not None else None,new_only=sorted(new-prev) if new is not None else None,old_in_intersection="withdrawn" if dropped else "unidentified" if new is None else "retained",marks=sorted(set(marks)),partitions={"intersection":sorted(set(marks)-{"survives"}) if common else [],"old_only":"survives" if new is not None and prev-new else None,"new_only":line if new is not None and new-prev else None}))
    return items

def execute(s,e,rpc,authority):
    validate_s1(s);validate_e(e)
    route,stop=admission(s,e)
    marks=set();items=[];rules=[];past=None;peer_steps=[];now=s["certainty"]
    confidence_by_scene={cell:s["certainty"] for cell in statement(s["judgment"])[-1]}
    unknown_at={}
    pending=[]
    witnesses={k:[] for k in confidence_by_scene}
    if e["lost"]: marks.add("loss")
    if stop=="CURRENT": marks.add("current_independent")
    if stop=="LIMITED": marks.add("0-6")
    if stop=="UNCHANGED": marks.add("unchanged")
    if e["peer"]: peer_steps=[s["judgment"],e["peer"]]
    if stop=="PEER_ONLY": marks.add("peer_unchecked")
    if route!="NONE":
        rpc("register",route)
        needed=["ROW39","R18","0-9","cp17f3","cp32f3","0-19"]
        if len(e["words"])>1 or any(statement(w)[1] in ("hypothesis","assertion") for w in e["words"]): needed.append("R3")
        for n in needed:
            wire=rpc("rule",n);used=inspect_rule(wire,authority)
            if "error" in used:
                stop="LIMITED";marks.add("rule_"+used["error"]);break
            rules.append(used)
        if not stop:
            reply=rpc("past",s["version"])
            if reply[0]!="text" or reply[2]!=s["version"] or fingerprint(bytes.fromhex(reply[1]))!=s["past_sha"]:
                stop="LIMITED";marks.add("0-6")
            else:
                old=bytes.fromhex(reply[1]);past=fingerprint(old);words=e["words"]
                if e["peer"]:
                    own=rpc("current",e["version"])
                    if own[0]=="text" and own[2]==e["version"] and fingerprint(bytes.fromhex(own[1]))==e["reference"]:
                        words=[v.decode() for v in bytes.fromhex(own[1]).rstrip(b"\n").split(b"\n")];marks.add("self_checked");peer_steps.append(e["reference"])
                    else: stop="LIMITED";marks.add("peer_unchecked")
                if not stop:
                    material=e
                    if e["confirmed"]:
                        # Separate operation's bounded receipts arrive over their own broker request.
                        external=rpc("confirmation",e["version"])
                        material=dict(e,confirmed=[c for c in e["confirmed"] if c in external])
                    items=compare(old,s,material,words)
                    for it in items: marks.update(it["marks"])
                    confidence_by_scene,witnesses,changes,pending,unknown_at,_=support(s,e,words)
                    marks.update(changes)
                    substantive=marks & {"corrected","refuted","rise","fall","parallel","competition","addition"}
                    stop="UPDATED" if substantive else "LIMITED" if marks & {"unverified_path","outside_meaning","undetermined","unverified_origin"} else "UNCHANGED"
                    if route=="CANDIDATE" and stop=="UPDATED": rpc("promote","DIRECT")
                    if "self_checked" in marks: peer_steps.append(items)
    retro=retrospect(s) if route!="NONE" else None
    if retro: marks.add(retro)
    values=set(confidence_by_scene.values())
    now=next(iter(values)) if len(values)==1 else None
    limit=None
    if "0-6" in marks:
        limit=dict(edition=s["version"],target=s["past_sha"],attempted=route!="NONE",missing=sorted(set(e["lost"])&set(e["required"])) or ["past text"],independent_current=e["current_observation"])
    snapshot=dict(unresolved_documents=unknown_at,pending_scenes=pending,new_witness=witnesses,limit=limit,certainty_by_scene=confidence_by_scene,old_judgment=s["judgment"],certainty=now,items=items,loss=e["lost"],current=e["current_observation"],peer_steps=peer_steps)
    return dict(entry=route,stop=stop,marks=sorted(marks),s1=s,e=e,retro=retro,s2=snapshot,update=dict(s1=fingerprint(raw(s)),e=fingerprint(raw(e)),s2=fingerprint(raw(snapshot)),past=past,items=items,rule_basis=rules),priority="MONITORED_RECEIPT_REQUIRED")


def scoped_change(q):
    from .text_evidence import stamp,checked
    from copy import deepcopy
    before=q["before"]
    check(stamp(before)==q["seal"] and q["at"]>before["at"],"PRIOR_STATE")
    after=deepcopy(before)
    after.update(at=q["at"],parent=q["seal"])
    effects={}
    rows=checked(q)
    if "retrieval" in q:
        from .text_evidence import receive
        from .r4_range_audit import validate
        if "scope_change" in q:
            bridge=q["scope_change"]
            check(bridge["after"]==q["scope"] and bridge["relation"].strip()
                    and bridge["earlier"]==q["question"] and bridge["current"].strip(),"UPDATE_SCOPE")
        packet=receive(q["retrieval"],"U7",validate)
        check(packet["question"]==q["question"],"OTHER_QUESTION")
        observed={e["id"]:e for e in packet["ranges"]}
        admitted=[]
        for r in rows:
            event=observed[r.get("range",r["id"])]
            ref=r["quote"]
            check(event["subject"]==q.get("scope_change",{}).get("before",q["scope"])
                  and all(ref[k]==event[k] for k in ("edition","source","begin","end")),"RANGE_SCOPE")
            if "bridge" in r:
                b=r["bridge"]
                check(b["role"]==event["role"] and b["reason"].strip() and b["excerpt"].strip()
                      and b["excerpt"] in ref["text"] and event["state"]=="RETURNED"
                      and r["axis"] in before["beliefs"] and r["target"]==q["scope"]
                      and r["extent"]==before["beliefs"][r["axis"]]["extent"]
                      and any(a["key"]==r["axis"] for a in q["axes"]),"RANGE_BRIDGE")
            else:check(event["role"]==r["axis"],"RANGE_SCOPE")
            if event["state"]=="RETURNED":
                check(ref["text"]==event["text"],"RANGE_TEXT")
                admitted.append(r)
        rows=admitted
    for axis in q["axes"]:
        key=axis["key"]
        check(key in before["beliefs"] and key not in effects,"AXIS")
        prior=before["beliefs"][key]
        candidates=[r for r in rows if r["axis"]==key and r["target"]==q["scope"]
                    and r["extent"]==prior["extent"] and before["at"]<r["at"]<=q["at"]]
        named={}
        for r in candidates:
            doc=r["quote"]["source"]
            origin=trace_origin(doc,q["provenance"])
            if origin.confirmed and origin.source and origin.channel and not origin.withdrawn:
                named.setdefault(r["value"],[]).append((doc,origin))
        minimum=axis["independent"]
        check(type(minimum)==int and minimum>0,"SUPPORT_POLICY")
        allowed=[]
        if len(named)==1:
            from math import comb
            val,roots=next(iter(named.items()))
            origins=list(dict(roots).values())
            if minimum<=len(origins):
                if comb(len(origins),minimum)*max(1,comb(minimum,2))>1000000:
                    effects[key]="SUPPORT_BUDGET"
                    continue
                if any(all(pair_possible(a,b) for a,b in combinations(group,2))
                       for group in combinations(origins,minimum)):
                    allowed.append(val)
        if len(allowed)==1 and len(named)==1:
            val=allowed[0]
            effects[key]="CONFIRMED" if prior["value"]==val else "REVISED"
            after["beliefs"][key]=dict(value=val,extent=prior["extent"],basis=sorted({v[0]for v in named[val]}))
        else:effects[key]="COMPETING" if len(named)>1 else "INSUFFICIENT"
    result=dict(s1=before,s2=after,effects=effects,seal=stamp(after))
    if any("bridge" in r or "range" in r for r in rows):
        check("retrieval" in q,"MISSING_RETURN")
        result["links"]=[dict(id=r["id"],segment=r.get("range",r["id"]),axis=r["axis"],
                              extent=r["extent"],binding=stamp(r["quote"]),interpretation=r.get("bridge"))
                         for r in rows if "bridge" in r or "range" in r]
    return result
