import sys
sys.dont_write_bytecode = True

import json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from obs.update_format import raw, fingerprint
from obs.update_supply import authority

def decode(hexdata): return json.loads(bytes.fromhex(hexdata))
def column(line):
    target,voice,path,axis,value,extent=line.split("|")
    return target,voice,path,axis,value,set(extent.split(","))

def provenance(doc, lookup):
    path=[]
    while doc not in path and doc in lookup:
        path.append(doc)
        record=lookup[doc]
        if record.get("withdrawn"):
            return ("withdrawn",),path
        if not record["parent"]:
            if record["source"] and record["channel"]:
                return ("root",record["source"],record["channel"]),path
            return ("unresolved",record["source"],record["channel"]),path
        doc=record["parent"]
    return ("unresolved",None,None),path+[doc]

def historical_basis_excluded(prior, current, certainty):
    """Check former witnesses against the terminations independently observed now."""
    def excluded(catalog, first, second):
        (left, left_path), (right, right_path) = catalog[first], catalog[second]
        if "withdrawn" in (left[0], right[0]):
            return True
        if not set(left_path).isdisjoint(right_path):
            return True
        return any(x is not None and x == y for x, y in zip(left[1:], right[1:]))

    known = [doc for doc, (end, _) in prior.items() if end[0] == "root"]
    if certainty == 2:
        witnessed = []
        unresolved_pairs = []
        docs = list(prior)
        for i, doc in enumerate(docs):
            for other in docs[:i]:
                if not excluded(prior, doc, other):
                    bucket = witnessed if doc in known and other in known else unresolved_pairs
                    bucket.append((doc, other))
        alternatives = witnessed or unresolved_pairs
        if alternatives:
            return all(excluded(current, *pair) for pair in alternatives)
    return bool(known) and all(current[doc][0][0] == "withdrawn" for doc in known)


def scoped_evidence(s,e,words):
    proposition=column(s["judgment"])
    before=s["certainty"]
    scores=dict.fromkeys(proposition[-1],before)
    evidence={};labels=set();pending=[]
    old_catalog={x["doc"]:x for x in s["evidence"]}
    old_docs=set(old_catalog)
    unknown_at={};relation_changed=False
    new_docs={x["doc"] for x in e["lineage"]}
    catalog={x["doc"]:x for x in s["evidence"]+e["lineage"]}
    def covers(text,scene):
        x=column(text)
        return x[0]==proposition[0] and x[2:5]==proposition[2:5] and x[1] not in {"pointer","hypothesis"} and scene in x[-1]
    for scene in scores:
        held={x["doc"] for x in s["evidence"] if any(covers(t,scene) for t in x.get("rows",[s["judgment"]]))}
        attributed=set();unassigned=set()
        for x in e["lineage"]:
            if x["doc"] in old_docs:continue
            if ("rows" not in x and len(new_docs)>1) or set(x.get("rows",[]))-set(words):
                if any(covers(t,scene) for t in words):unassigned.add(x["doc"])
            elif any(covers(t,scene) for t in set(words).intersection(x.get("rows",words))):
                attributed.add(x["doc"])
        evidence[scene]=sorted(attributed)
        prior={doc:provenance(doc,old_catalog) for doc in held}
        involved=any(new_docs.intersection(chain) for _,chain in prior.values())
        if not (attributed or involved or unassigned):continue
        current_paths = {doc: provenance(doc, catalog) for doc in held | attributed}
        following = {doc: end for doc, (end, _) in current_paths.items()}
        previous={doc:value for doc,(value,_) in prior.items()}
        def signature(values):
            return ({v[1:] for v in values.values() if v[0]=="root"},
                    {d for d,v in values.items() if v[0]=="unresolved"})
        distinct,unknown=signature(following)
        strong=any(len({a[0],b[0]})==2 and len({a[1],b[1]})==2 for a in distinct for b in distinct)
        excluded_basis = not strong and historical_basis_excluded(prior, current_paths, before)
        relation_changed |= signature(previous) != (distinct, unknown) or excluded_basis
        uncertain_docs=unknown|unassigned
        if uncertain_docs:unknown_at[scene]=sorted(uncertain_docs)
        if not strong and uncertain_docs:
            pending.append(scene)
            labels.add("unverified_origin")
        if not distinct:
            if excluded_basis:
                scores[scene] = None
                labels.add("fall")
            continue
        if len(distinct)>1 and len({r[1] for r in distinct})==1:labels.add("known_shared_channel")
        scores[scene]=2 if strong else 1
        labels.add(("fall","unchanged","rise")[(scores[scene]>before)-(scores[scene]<before)+1])
    return scores,evidence,labels,sorted(pending),unknown_at,relation_changed

def route_for(s,e):
    if e["request"]=="current observation": return "NONE","CURRENT"
    if e["request"]=="locate record": return "NONE","OTHER_REQUEST"
    if e["subject"]!=s["subject"]: return "NONE","IRRELEVANT"
    if e["catalog"]=="unavailable" or any(x in e["required"] for x in e["lost"]): return "NONE","LIMITED"
    if e["peer"] and e["reference"] is None: return "NONE","PEER_ONLY"
    if not e["words"] and not e["reference"]:
        if e["lineage"] and scoped_evidence(s,e,[])[5]:
            return ("DIRECT" if e["source_form"]=="original" else "CANDIDATE"),None
        return "NONE","NO_MATERIAL"
    if e["source_form"]=="index" or e["reference"]: return "CANDIDATE",None
    lines=[column(x) for x in e["words"]]
    if all(x[2:]==column(s["judgment"])[2:] for x in lines) and len(s["recognized"])==1 and scoped_evidence(s,e,e["words"])[2]=={"unchanged"}: return "NONE","UNCHANGED"
    for x in lines:
        if x[1]!="pointer" and "?" not in x[-1] and (x[3]!="tone" or e["confirmed"]): return "DIRECT",None
    return "CANDIDATE",None

def history(s):
    if s["question"] not in {"state","storage"}: return "outside_retrospect"
    a,b,c=[s[k] for k in ("available_at_t1","acquired_at_t1","used_at_t1")]
    if None in (a,b,c): return "unreconstructible"
    old=column(s["judgment"])
    contradicts=[]
    for line in a:
        target,voice,path,axis,value,cells=column(line)
        if (target,path,axis)==(old[0],old[2],old[3]) and old[4]!=value and cells & old[5] and voice in {"correction","instrument"}: contradicts.append(line)
    if set(contradicts)&set(c): return "inappropriate"
    return "reserved" if contradicts or s["judgment"] not in c else "appropriate"

def reconstruct(s,e,past,words):
    old=column(s["judgment"]);items=[];tags=set()
    for row in words:
        target,voice,path,axis,value,extent=column(row)
        if target!=old[0]: continue
        overlap=extent & old[5];old_only=old[5]-extent;new_only=extent-old[5]
        unknown="?" in extent
        relation="undetermined" if unknown else "disjoint" if not overlap else {(False,False):"equal",(True,False):"contains",(False,True):"within",(True,True):"overlap"}[bool(old_only),bool(new_only)]
        facts={relation};withdraw=False
        if unknown: pass
        elif voice=="pointer": facts.add("unverified_path")
        elif not overlap or old[2]!=path: facts.add("parallel")
        elif old[3]!=axis:
            if axis!="tone": facts.add("addition")
            else:
                receipts={}
                for version,b in ((s["version"],past),(e["version"],("\n".join(words)+"\n").encode())):
                    receipts[version]=any(c["owner"]=="R10" and c["receipt"]=="reviewed" and c["scope"]=="main/tone" and c["version"]==version and c["offset"]==0 and c["sha256"]==fingerprint(b) and c["length"]==len(b) and set(c["condition"])==extent for c in e["confirmed"])
                if not receipts[e["version"]]: facts.add("outside_meaning")
                else:
                    facts.add("addition")
                    facts.add(("old_attested" if row.encode() in past.split(b"\n") else "later_attested") if receipts[s["version"]] else "old_undetermined")
        elif old[4]==value: facts.add("survives")
        elif {old[4],value}=={"closed","open"} and voice in {"correction","instrument"}:
            facts.add({"instrument":"refuted","correction":"corrected"}[voice]);withdraw=True
        else:
            facts.add("competition")
            if voice=="assertion" and {old[4],value}=={"closed","open"}: facts.add("contradiction")
        active=set()
        for previous_bytes in past.rstrip(b"\n").split(b"\n"):
            previous=previous_bytes.decode()
            oldrow=column(previous)
            if oldrow[1]=="hypothesis" and list(oldrow[2:4])==list(old[2:4]) and oldrow[4]!=old[4] and "/".join(oldrow[2:5]) in s["recognized"]: active.update(oldrow[5] & old[5])
        closed=set()
        if active and not unknown and voice=="instrument" and (path,axis,value)==old[2:5] :
            closed={c for c in active & extent if s["certainty"]==1 and scoped_evidence(s,e,words)[0][c]==2}
        still=active-closed
        if closed:facts.add("resolved_competition")
        if still:facts.add("residual_competition")
        if old_only and not unknown: facts.add("survives")
        items.append(dict(row=row,resolved=sorted(closed),competing=sorted(still),relation=relation,intersection=None if unknown else sorted(overlap),old_only=None if unknown else sorted(old_only),new_only=None if unknown else sorted(new_only),old_in_intersection="unidentified" if unknown else "withdrawn" if withdraw else "retained",marks=sorted(facts),partitions={"intersection":sorted(facts-{"survives"}) if overlap and not unknown else [],"old_only":"survives" if old_only and not unknown else None,"new_only":row if new_only and not unknown else None}))
        tags.update(facts)
    scores,witnesses,changes,pending,unknown_at,_=scoped_evidence(s,e,words)
    tags.update(changes)
    now=next(iter(scores.values())) if len(set(scores.values()))==1 else None
    stop="UPDATED" if tags & {"corrected","refuted","competition","parallel","addition","rise","fall"} else "LIMITED" if tags & {"undetermined","unverified_path","unverified_origin","outside_meaning"} else "UNCHANGED"
    return items,tags,now,stop,scores,witnesses,pending,unknown_at

def assess(run,receiving=False):
    bad=[];missing=[];checked=set();prior="UNCONFIRMED"
    def test(condition,label,item=0):
        if not condition: bad.append([item,label])
        if item: checked.add(item)
    def gap(label,item=0):
        missing.append([item,label])
    def capture():
        nonlocal prior
        if not run.get("complete"): gap("incomplete observation interval")
        out=run.get("result")
        if not out: gap("worker result");return
        s=decode(run["recorder"]["stdin"]);e=decode(run["e_raw"]);sealed=bytes.fromhex(run["sealed"])
        test(json.loads(sealed)==s==out["s1"],"immutable old state",1)
        test(out["s1"]["recognized"]==s["recognized"],"recognition at t1",3)
        test(all(out["s1"][k]==s[k] for k in ("forecast","certainty","question","used_at_t1")),"old prediction, question and confidence",5)
        test(out["e"]==e,"E acquisition identity")
        ev=run.get("events",[]);names=[v[0] for v in ev]
        rec=run.get("receipt");bind=run.get("binding")
        if "E_open" in names and "issued" in names and names.index("E_open")<names.index("issued"):
            bad.append([1,"E accessed before receipt"]);prior="VIOLATION"
        if len([v for v in ev if v[0]=="issued" and rec and v[1]!=rec]): bad.append([1,"different seal on same generation"]);prior="VIOLATION"
        if rec and rec["s1"]!=fingerprint(sealed): bad.append([1,"seal mismatch"]);prior="VIOLATION"
        if not rec or not bind or not {"issued","sealed","E_open","t1_sent","E_bound"}<=set(names):
            gap("independent prior receipt",1)
        else:
            ordered=[["t1_sent",fingerprint(bytes.fromhex(run["recorder"]["stdin"]))],["sealed",fingerprint(sealed)],["issued",rec],["E_open",fingerprint(raw(rec))],["E_bound",bind]]
            valid=(ev==ordered and rec==dict(generation=1,previous=None,s1=fingerprint(sealed)) and bind==dict(receipt=fingerprint(raw(rec)),e=fingerprint(bytes.fromhex(run["e_raw"]))) and decode(run["recorder"]["stdout"])==["sealed",s])
            test(valid,"receipt chain/order and E binding",1)
            if prior!="VIOLATION": prior="CONFIRMED" if valid else "VIOLATION"
        r,stat=route_for(s,e)
        test(out["entry"]==r,"admission")
        missed_start=(r!="NONE" and out["entry"]=="NONE" and not run.get("registry") and not run.get("delivery"))
        if missed_start:
            # The admission violation is established above. Check the entire observed
            # nonstart transaction, without synthesizing work or an audit dispatch.
            r,stat="NONE","NO_MATERIAL"
        reg=run.get("registry",[]);expected=[] if r=="NONE" else [["0-17","R18",r]]
        if r=="CANDIDATE" and out["stop"]=="UPDATED":expected.append(["0-17/promotion","R18","DIRECT"])
        test(reg==expected,"registration and promotion")
        wire=[(direction,decode(b)) for direction,b in run.get("wire",[])]
        if wire:
            test(wire[0]==("send",{"s1":s,"e":e}) and wire[-1]==("receive",["result",out]),"actual wire input/output")
            test([d for d,v in wire]==["send","receive"]*(len(wire)//2),"RPC alternation")
        else: gap("worker wire")
        rpc=[(wire[i][1],wire[i+1][1]) for i in range(1,len(wire)-1,2)]
        test([v[1] for v,a in rpc if v[0] in ("register","promote")]==[x[2] for x in expected],"registered worker RPC")
        meter=run.get("worker",{}).get("meter",[])
        for role in ("recorder","worker"):
            ch=run.get(role,{})
            if not ch.get("meter"): gap(role+" meter");continue
            m=ch["meter"];test(m[0][:2]==["start",role] and m[0][3:]==[1,True] and m[-1]==["end",role] and ch.get("exit")==0 and ("-O" in ch["args"])==(m[0][2]==1),role+" process boundary")
        port=[x for x in meter if x[:2]==["return","inspect_rule"]]
        requests=[(v[1],a) for v,a in rpc if v[0]=="rule"]
        admitted={};fixed=authority()
        depends=out["update"]["rule_basis"]
        necessary={"ROW39","R18","0-9","cp17f3","cp32f3","0-19"} if r!="NONE" else set()
        if r!="NONE" and (len(e["words"])>1 or any(column(w)[1] in ("assertion","hypothesis") for w in e["words"])): necessary.add("R3")
        for n,packet in requests:
            if packet.get("unobserved"):
                gap("lost external acquisition bytes "+n);continue
            if packet.get("error")=="missing":
                gap("missing supplied "+n)
                if any(x[:2]==["return","inspect_rule"] and x[2].get("part")==n for x in meter):
                    test(False,"worker claims receipt for explicit failed transfer "+n)
                if out["stop"]!="LIMITED":test(False,"judgment after known missing required part")
                continue
            ref=fixed["parts"][n];data=bytes.fromhex(packet["data"]);actual=fingerprint(data)
            test(packet["part"]==n and packet["entry"]=={"size":len(data),"sha256":actual,"asset":ref["asset"],"range":ref["bytes_0based_half_open"]} and actual==ref["sha256"] and len(data)==ref["size"] and packet["edges"]==fixed["edges"],"external part coordinates/version/hash/edges "+n)
            admitted[n]=actual
            test(any(x[:2]==["call","inspect_rule"] and x[2]["wire"]["sha"]==fingerprint(raw(packet)) for x in meter),"worker received exact rule "+n)
        for n in necessary-set(admitted):gap("rule unavailable "+n)
        if necessary<=set(admitted):
            test({v["part"] for v in depends}==necessary and [x[2] for x in port]==depends,"actual rule use")
            for v in depends:
                test(admitted.get(v["part"])==v["sha256"],"decision rule linkage")
        test(out["s2"]["loss"]==e["lost"] and ("loss" in out["marks"])==bool(e["lost"]),"history loss scope",8)
        test(out["s2"]["current"]==e["current_observation"],"independent current fact",8)
        tags=set(["loss"] if e["lost"] else []);now=s["certainty"];items=[];past=None
        independent_scope=True
        scene_strength=dict.fromkeys(column(s["judgment"])[-1],s["certainty"])
        unknown_at={}
        pending=[]
        witnesses={c:[] for c in scene_strength}
        if stat=="CURRENT": tags.add("current_independent")
        if stat=="LIMITED": tags.add("0-6")
        if stat=="UNCHANGED": tags.add("unchanged")
        if stat=="PEER_ONLY": tags.add("peer_unchecked")
        peer=[s["judgment"],e["peer"]] if e["peer"] else []
        if r!="NONE" and necessary<=set(admitted):
            slots={record["slot"]:record for record in run.get("stores",[])}
            def actual(slot,edition,need_hash):
                record=slots.get(slot)
                if not record:
                    if run.get("complete"):test(False,"no witnessed read "+slot,4)
                    else:gap("reader observation interval cut "+slot,4)
                    return None
                ans=decode(record["response"]);io=record["io"]
                test(decode(record["request"])==["record",slot] and io[0]==["open","record",slot] and io[-1]==["reply","record",slot,ans] and record["exit"]==0 and record["offset"]==0 and record["edition"]==edition,"reader request/edition/coordinates",4)
                test(any(v==[{"H":"past","A":"current"}[slot],edition] and a==ans for v,a in rpc),"actual window delivery",4)
                if ans[0]=="inaccessible":
                    test(len(io)==2,"recorded read failure",4);return None
                test(ans[0]=="text" and len(ans)==3,"original text only",4)
                if ans[0]!="text":return None
                b=bytes.fromhex(ans[1])
                test(fingerprint(b)==need_hash and ans[2]==edition and io[1]==["read","record",slot,len(b),fingerprint(b)],"observed original bytes",4)
                return b
            past=actual("H",s["version"],s["past_sha"])
            if past is None:
                if "H" not in slots or decode(slots["H"]["response"])[0]!="inaccessible":
                    independent_scope=False
                    gap("past text unavailable for scoped reconstruction",2)
                stat="LIMITED";tags.add("0-6")
            else:
                words=e["words"]
                if e["peer"]:
                    text=actual("A",e["version"],e["reference"])
                    if text is None: stat="LIMITED";tags.add("peer_unchecked")
                    else: words=[v.decode() for v in text.rstrip(b"\n").split(b"\n")];peer.append(e["reference"]);tags.add("self_checked")
                if not stat:
                    bounded=e
                    if e["confirmed"]:
                        receipt=run.get("confirmation")
                        if not receipt:gap("separate R10 receipt",3);return
                        received=receipt["records"]
                        test(receipt["sha256"]==fingerprint(raw(received)) and any(v==["confirmation",e["version"]] and a==received for v,a in rpc),"separate operation binding",3)
                        bounded=dict(e,confirmed=[c for c in e["confirmed"] if c in received])
                    items,marks,now,stat,scene_strength,witnesses,pending,unknown_at=reconstruct(s,bounded,past,words);tags.update(marks)
                    actual_items=[dict(x,marks=sorted(x["marks"])) for x in out["s2"]["items"]]
                    test(actual_items==items,"scoped semantic reconstruction",2)
                    test(all(x in out["marks"] for x in tags & {"old_attested","later_attested","old_undetermined"}),"meaning vs recognition time",3)
                    calls=[x for x in meter if x[:2]==["call","compare"]]
                    test(len(calls)==1 and calls[0][2]["old_raw"]=={"bytes":len(past),"sha":fingerprint(past)} and calls[0][2]["words"]["sha"]==fingerprint(raw(words)) and any(x==["return","compare",out["s2"]["items"]] for x in meter) and out["update"]["past"]==fingerprint(past),"comparison used returned old bytes",4)
                    if "self_checked" in tags:peer.append(out["s2"]["items"])
        retro=history(s) if r!="NONE" else None
        if retro:tags.add(retro)
        test(out["retro"]==retro,"retrospective evidence boundary",5)
        test(out["s2"]["peer_steps"]==peer,"four stage peer use",7) if e["peer"] else None
        if independent_scope and (r=="NONE" or necessary<=set(admitted)):
            test(stat==out["stop"] and tags==set(out["marks"]),"independent stop and observed axes")
            test(now==out["s2"]["certainty"],"independent strength",8 if e["lost"] else 2)
            if not missed_start or "unresolved_documents" in out["s2"]:
                test(out["s2"]["unresolved_documents"]==unknown_at,"unresolved evidence retained",2)
            test(out["s2"]["pending_scenes"]==pending,"unconfirmed support scope",2)
            test(out["s2"]["new_witness"]==witnesses,"document to scene support",2)
            test(out["s2"]["certainty_by_scene"]==scene_strength,"confidence applied to supported scenes",2)
            if "0-6" in tags:
                lim=out["s2"]["limit"]
                test(lim["target"]==s["past_sha"] and lim["edition"]==s["version"] and lim["attempted"]==(r!="NONE") and lim["independent_current"]==e["current_observation"],"0-6 targeted limitation",8)
        test(out["update"]["s2"]==fingerprint(raw(out["s2"])) and out["update"]["s1"]==fingerprint(raw(s)) and out["update"]["e"]==fingerprint(raw(e)) and out["update"]["items"]==out["s2"]["items"],"five element linkage")
        delivery=run.get("delivery",[])
        if r=="NONE": test(not delivery,"no nonstart audit debt")
        elif not delivery: test(False,"no dispatch")
        else:
            destination=dict(to="R18/specific",payload=fingerprint(raw(out)),registration=fingerprint(raw(["0-17","R18",r])))
            test(delivery[0]==["dispatch",destination],"correct registered judgment dispatch")
            if not receiving:
                ack=next((x[1] for x in delivery if x[0]=="received"),None)
                if not ack or not run.get("receiver"):gap("audit receiver evidence")
                else:
                    test(decode(run["receiver"]["stdout"])==ack and ack["envelope"]==fingerprint(raw(destination)) and ack["verdict"] in ("VERIFIED","UNCONFIRMED","VIOLATION") and delivery[-1]==["closed",fingerprint(raw(ack))],"receiver acknowledgment and debt closure")
    try: capture()
    except (ValueError,KeyError,IndexError,TypeError,AttributeError) as ex:gap("unreadable observation "+str(ex))
    label="VIOLATION" if bad else "UNCONFIRMED" if missing else "VERIFIED"
    specific={}
    for i in range(1,9):
        if i==6: state="NOT_IN_SCOPE"
        elif run.get("result",{}).get("entry")=="NONE":state="NO_SPECIFIC_DEBT"
        elif any(n==i for n,msg in bad):state="VIOLATION"
        elif any(n==i for n,msg in missing):state="UNCONFIRMED"
        else:state="VERIFIED" if i in checked else "NOT_ENGAGED"
        specific[str(i)]=state
    return dict(verdict=label,prior=prior,violations=sorted(bad),missing=sorted(missing),specific=specific)


def audit_scoped_change(q,r):
    from .text_evidence import stamp
    from .material_contract import require
    s=r["s1"]
    a=r["s2"]
    require(s==q["before"] and stamp(s)==q["seal"]==a["parent"] and s["at"]<a["at"]==q["at"]
            and stamp(a)==r["seal"] and set(s["beliefs"])==set(a["beliefs"]),"SEAL")
    from itertools import combinations
    from math import comb
    from .text_evidence import checked,receive
    checked(q)
    incoming=q["interpretations"]
    if "retrieval" in q:
        from .r4_range_audit import validate
        if "scope_change" in q:
            bridge=q["scope_change"]
            require(bridge["after"]==q["scope"] and bridge["relation"].strip()
                    and bridge["earlier"]==q["question"] and bridge["current"].strip(),"UPDATE_SCOPE")
        result=receive(q["retrieval"],"U7",validate)
        require(result["question"]==q["question"],"WRONG_INQUIRY")
        incoming=[]
        for v in q["interpretations"]:
            rows=[w for w in result["ranges"] if w["id"]==v.get("range",v["id"]) and w["subject"]==q.get("scope_change",{}).get("before",q["scope"])
                  and all(v["quote"][k]==w[k] for k in ("source","edition","begin","end"))]
            require(len(rows)==1,"RETRIEVAL_LINK")
            if "bridge" in v:
                b=v["bridge"]
                require(rows[0]["state"]=="RETURNED" and rows[0]["role"]==b["role"] and b["excerpt"].strip()
                        and b["excerpt"] in rows[0]["text"] and b["reason"].strip() and
                        v["axis"] in {a["key"] for a in q["axes"]} and v["target"]==q["scope"] and
                        s["beliefs"][v["axis"]]["extent"]==v["extent"],"NOT_ANCHORED")
            else:require(v["axis"]==rows[0]["role"],"RETRIEVAL_LINK")
            if rows[0]["state"]=="RETURNED":
                require(rows[0]["text"]==v["quote"]["text"],"RETRIEVAL_BODY")
                incoming.append(v)
    mapped=[v for v in incoming if "bridge" in v or "range" in v]
    require(not mapped or "retrieval" in q,"UNSUPPORTED_LINK")
    require(len(mapped)==len(r.get("links",[])),"MISSING_AXIS")
    for v,d in zip(mapped,r.get("links",[])):
        require(d==dict(id=v["id"],segment=v.get("range",v["id"]),axis=v["axis"],extent=v["extent"],
                        binding=stamp(v["quote"]),interpretation=v.get("bridge")),"AXIS_MAPPING")
    effects={}
    for policy in q["axes"]:
        k=policy["key"]
        prev=s["beliefs"][k]
        n=policy["independent"]
        require(k not in effects and type(n)==int and n>=1,"THRESHOLD")
        roots={}
        for v in incoming:
            if (v["axis"],v["target"],v["extent"])!=(k,q["scope"],prev["extent"]) or not s["at"]<v["at"]<=q["at"]:continue
            d=v["quote"]["source"]
            origin,path=provenance(d,q["provenance"])
            if origin[0]=="root":roots.setdefault(v["value"],{})[d]=(origin[1],origin[2],set(path))
        expected=prev
        status="INSUFFICIENT"
        if len(roots)>1:status="COMPETING"
        elif roots:
            val,group=next(iter(roots.items()))
            def disjoint(selected):
                chains=[v[2] for v in selected]
                return (len({v[0] for v in selected})==len({v[1] for v in selected})==n and
                        len(set.union(*chains))==sum(map(len,chains)))
            if n<=len(group) and comb(len(group),n)*max(n*(n-1)//2,1)>1000000:
                status="SUPPORT_BUDGET"
            elif n<=len(group) and any(map(disjoint,combinations(group.values(),n))):
                status="CONFIRMED" if prev["value"]==val else "REVISED"
                expected=dict(value=val,extent=prev["extent"],basis=sorted(group))
        require(a["beliefs"][k]==expected,"NEW_EVIDENCE")
        effects[k]=status
    require(effects==r["effects"] and all(a["beliefs"][k]==s["beliefs"][k]for k in s["beliefs"] if k not in effects),"SCOPE")

if __name__=="__main__":
    if sys.argv[1]=="--receive":
        run=json.loads(Path(sys.argv[2]).read_bytes())
        envelope=json.loads(Path(sys.argv[3]).read_bytes())
        result=assess(run,True)
        print(raw(dict(envelope=fingerprint(raw(envelope)),verdict=result["verdict"],specific=result["specific"],optimize=sys.flags.optimize)).decode())
    else: print(json.dumps(assess(json.loads(Path(sys.argv[1]).read_bytes())),ensure_ascii=True))
