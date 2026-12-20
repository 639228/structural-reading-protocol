"""Compile reader interpretations against host-owned sources, then call existing owners."""
from pathlib import Path
from copy import deepcopy
from . import (nl_exchange as x,full_record,full_start,full_audit,r9_worker,r9_audit,
               q16_worker,q16_audit,r13_text,r13_text_audit,r4_ranges,r4_range_audit,
               inquiry_relation,inquiry_audit,update_worker,update_audit)
from .material_contract import require
from .text_evidence import stamp,quote,record,receive
from .events import read_json,encoded
from .source_loader import sha
from unit10 import broker as keep, audit as keep_audit
from unit10.wire import decode,restore,digest

CALLS={
 "futures":("U3",full_start.open_futures,full_audit.inspect_futures),
 "binding":("U3",full_start.text_binding,full_audit.check_text_binding),
 "forecast":("U4",r9_worker.text_forecast,r9_audit.check_forecast),
 "observe":("U4-follow",r9_worker.text_follow,r9_audit.check_follow),
 "quantify":("U5",q16_worker.text_quantify,q16_audit.audit_text_quantify),
 "obligations":("U6",r13_text.execute,r13_text_audit.inspect),
 "return":("U7",None,r4_range_audit.validate),
 "support":("U7-R4",r4_ranges.historical_support,r4_range_audit.audit_historical),
 "inquiry":("U8",inquiry_relation.text_inquiry,inquiry_audit.audit_text_inquiry),
 "revise":("U9",update_worker.scoped_change,update_audit.audit_scoped_change)}
def text(v):
    require(type(v)==str and v.strip(),"TEXT_REQUIRED")
    return v

def literal(value):
    """A nonempty quotation may consist solely of indentation or line breaks."""
    require(type(value) is str and value,"EMPTY_LITERAL")
    return value

def source(docs,o,allow_archive=False):
    key=o["doc"]
    meta=docs[key]
    if "received_end" in meta and "received" in o:
        require(o["received"] is True,"RECEIVED_SELECTOR")
        lo,hi=meta["window"]
        require(0<=lo<=meta["received_end"],"PRESENTATION_GAP")
        meta=dict(meta,window=[0,max(hi,meta["received_end"])])
    require("permit" not in meta,"FETCH_REQUIRED")
    require(allow_archive or meta["visibility"]=="current","RETURN_REQUIRED")
    require(not meta.get("unseen"),"NOT_PRESENTED_USE_RESUME_DOCS")
    if meta.get("strict_received") and "received" in o:
        require("received_end" in meta,"SERIAL_ONLY")
    value=meta["body"]
    require(sha(value.encode())==meta["edition"],"EDITION")
    if meta.get("horizon"):
        require("at_byte" not in o or "excerpt" in o,"OFFSET_NEEDS_EXCERPT")
        require("stop" not in o or "begin" in o,"NO_BEGIN")
    if "begin" in o:
        a,b=o["begin"],o["stop"]
        if meta.get("horizon"):
            require("at_byte" not in o or (type(o["at_byte"])==int and a==o["at_byte"]),"EXCERPT_OFFSET")
        require(type(a)==type(b)==int and 0<=a<b<=len(value.encode()),"SPAN")
        low,high=meta.get("window",(0,len(value.encode())))
        require(b<=high and (allow_archive or a>=low),"READER_TIME")
        ref=quote(key,value,a,b)
        require("excerpt" not in o or o["excerpt"]==ref["text"],"EXCERPT")
        return ref
    seq=value.encode().splitlines(True)
    lo=o["line"]
    hi=o.get("end",lo)
    require(type(lo) is type(hi) is int and 1<=lo<=hi<=len(seq),"LINE_RANGE")
    start=sum(map(len,seq[:lo-1]))
    data=b"".join(seq[lo-1:hi]).rstrip(b"\r\n")
    if "excerpt" in o and meta.get("horizon"):
        # Decide uniqueness inside this accessible interval only. Looking
        # ahead even to reject a repeated excerpt leaks the future.
        low,high=meta.get("window",(0,len(value.encode())))
        left=max(start,0 if allow_archive else low)
        right=min(high,start+sum(map(len,seq[lo-1:hi])))
        require(left<right,"READER_TIME")
        require(type(o["excerpt"]) is str and o["excerpt"],"EMPTY_SPAN")
        part=o["excerpt"].encode()
        block=value.encode()[left:right]
        if "at_byte" in o:
            pos=o["at_byte"]
            require(type(pos) is int and left<=pos and pos+len(part)<=right and
                    block.startswith(part,pos-left),"EXCERPT_OFFSET")
        else:
            off=block.find(part)
            require(off>=0 and block.find(part,off+1)<0,"AMBIGUOUS_OR_MISSING")
            pos=left+off
        return quote(key,value,pos,pos+len(part))
    if "excerpt" in o:
        part=text(o["excerpt"]).encode()
        require(data.count(part)==1,"AMBIGUOUS_OR_MISSING")
        start+=data.index(part)
        data=part
    require(data,"EMPTY_SPAN")
    if "window" in meta:
        low,high=meta["window"]
        require(start+len(data)<=high and (allow_archive or start>=low),"READER_TIME")
    return quote(key,value,start,start+len(data))

def fact(q,item,ref,docs,**attributes):
    k=ref["source"]
    q["sources"][k]=docs[k]["body"]
    q["interpretations"].append(dict(id=text(item["id"]),quote=ref,**attributes))

def recheck(entry):
    path=full_audit.receipt_path(entry["path"])
    name=entry["op"]
    ticket=entry["ticket"]
    if name in CALLS:
        owner,_,audit=CALLS[name]
        require(full_audit.recorded_path(ticket["root"])==full_audit.recorded_path(entry["path"])/"owner","OWNER_PATH")
        result=receive(ticket,owner,audit)
    elif name=="probe":
        result=x.projection(path,ticket["job"])
    else:
        require(full_audit.recorded_path(ticket["store"])==full_audit.recorded_path(entry["path"])/("storage" if name=="keep" else "restored"),"R17_LOCATION")
        folder=full_audit.receipt_path(ticket["store"])
        require(digest((folder/"seal.json").read_bytes())==ticket["seal"] and
                digest((folder/"authority.json").read_bytes())==ticket["pin"],"R17_SEAL")
        if name=="keep":
            log=read_json(folder/"entry.json")
            packet=decode(restore(log["stdin"]))
            reply=decode(restore(log["stdout"]))
            require(log["exit"]==0 and digest(restore(log["stdout"]))==read_json(folder/"seal.json")["entry"]
                    and digest(encode_wire(packet["spec"]))==ticket["pin"]
                    and digest(encode_wire(packet["snapshot"]))==packet["spec"]["state"],"R17_ENTRY")
            result=dict(decisions=reply["result"]["decisions"],seal=ticket["seal"])
        else:
            log=read_json(folder/"audit.json")
            frame=decode(restore(log["stdin"]))
            answer=keep_audit.respond(frame)
            require(log["exit"]==0 and answer==decode(restore(log["stdout"])) and answer["verdict"]=="PASS_LIMITED"
                    and frame["seal_hash"]==ticket["seal"] and frame["reader"]==read_json(folder/"reader.json")
                    and frame["entry"]==read_json(folder/"entry.json"),"R17_AUDIT")
            result=dict(values=decode(restore(frame["reader"]["stdout"]))["result"],audit=answer)
    require(stamp(result)==entry["result_hash"],"RESULT_CHANGED")
    return result

from unit10.wire import encode as encode_wire

def project(entry):
    r=recheck(entry)
    name=entry["op"]
    if name=="return":
        r={k:v for k,v in r.items() if k!="root"}
    if name=="probe":
        # Keep result, observed fields, intact hypothesis list, decision and own audit.
        r={k:v for k,v in r.items() if k not in ("event_head","route_head")}
    return dict(id=entry["id"],op=name,owners=entry["owners"],scope=entry["scope"],question=entry["question"],
                result=r,receipt=entry["result_hash"],judgment_scope=entry["limit"],
                sources=entry["citations"],links=entry["links"],**({"scope_change":entry["scope_change"]} if "scope_change" in entry else {}))

class Run:
    def __init__(self,index,docs,entries,beliefs,turn,path,session=None):
        self.session=session
        self.index,self.docs,self.entries=index,docs,entries
        self.beliefs,self.turn,self.path=beliefs,turn,path
        self.links=[]
        self.sources=[]
    def previous(self,id_,kind=None,same=True):
        e=self.entries[id_]
        require(e["turn"]<self.turn and (kind is None or e["op"]==kind),"WRONG_PRIOR")
        if same:require(e["scope"]==self.scope,"UNRELATED")
        r=recheck(e)
        self.links.append(dict(id=id_,result=e["result_hash"]))
        if e["op"] in CALLS:
            q=full_audit.read_journal(Path(e["ticket"]["root"]))[0][1]
        else:q=None
        return e,r,q

    def run(self,identifier,signal,decision,log):
        self.scope=scope=text(signal["scope"])
        name=decision["operation"]
        args=decision["args"]
        question=text(signal["question"])
        q=dict(scope=scope,question=question,sources={},interpretations=[])
        self.sources.append(signal["origin"])
        root=self.path
        mode="SPECIFIC_AUDIT"
        if name=="probe":
            ticket,r=self.probe(signal,decision)
            units=["U1"]
            if r["decision"]=="LIMITED_PROBE":units.append("U2")
            mode=r["audit"]["verdict"]+"/"+r["decision"]
        elif name in ("keep","restore"):
            ticket,r=self.retention(name,args,q)
            units=["U10"]
            mode="PERSISTED_ENTRY_ONLY" if name=="keep" else "PASS_LIMITED"
        else:
            owner,fn,audit=CALLS[name]
            self.compile(name,args,q,signal)
            if name=="return":
                def fn(v):
                    res=r4_ranges.compare(v,r4_ranges.retrieve(v,root/"windows"))
                    res.update(then_reported=v["then"],current_hypothesis=v["now"],earlier_record=v["earlier_record"])
                    return res
            self.sources.extend([o["quote"] for o in q["interpretations"]] if name!="return" else
                 [{k:v for k,v in o["quote"].items() if k!="text"} for o in q["interpretations"]])
            ticket=record(root/"owner",owner,q,fn,audit)
            r=receive(ticket,owner,audit)
            units=[owner.split("-")[0]]
        entry=dict(id=identifier,op=name,owners=units,scope=scope,question=question,turn=self.turn,
                   ticket=ticket,result_hash=stamp(r),citations=self.sources,links=self.links,path=str(root),limit=mode)
        if name in ("support","revise") and "scope_change" in q:entry["scope_change"]=q["scope_change"]
        published=project(entry)
        x.put(root/"entry.json",entry)
        log.append("AUDIT",dict(result=stamp(published),limit=mode,ticket=stamp(ticket)))
        return entry,published

    def probe(self,s,d):
        a=d["args"]
        premise=s["origin"]["text"]
        spans={"premise":dict(offset=0,length=len(premise.encode()),sha256=sha(premise.encode()))}
        raw=b""
        compare,impacts={},{}
        tests=a["tests"]
        literal=a.get("literal") is True
        require((not tests and literal) or (tests and not literal),"PROBE_SCOPE")
        for i,field in enumerate(tests):
            ref=source(self.docs,field)
            self.sources.append(ref)
            data=ref["text"].encode()
            key=f"field{i}"
            spans[key]=dict(offset=len(raw),length=len(data),sha256=sha(data),edition=ref["edition"],
                            original=ref["source"],origin_bytes=[ref["begin"],ref["end"]])
            raw+=data
            compare[key]=text(field["expected"])
            impacts[key]=dict(equal=text(field["same"]),different=text(field["other"]))
        if literal:
            # No operation is requested. No inspection takes place on this path.
            compare["literal"]=premise
            impacts["literal"]=dict(equal="transcription",different="hold")
            spans["literal"]=dict(spans["premise"])
            raw=premise.encode()
        cat=dict(id=stamp(spans),version="ROW28_WINDOW_1",location="external",access="granted",windows=spans)
        folder=self.path/"source"
        pin=x.put(folder/"catalog.json",cat)
        x.put(folder/"entry.txt",raw)
        x.put(folder/"passage.txt",premise.encode())
        j=dict(id="local",protocol="ROW28_OPEN_2",scope=self.scope,question=s["question"],text=premise,
               history=dict(settled={}),task="quote" if literal else "constraint",catalog_sha=pin,
               index=dict(id=cat["id"],inputs=[]),access="granted",
               probe=dict(kind="text",fields=list(compare),impacts=impacts,compare=compare,budget=100000))
        o=dict(id="local",quote=premise,sign=s["sign"],need="enough" if literal else "inspect",
               operation="NONE" if literal else "R8",missing=cat["id"],reason=d["why"],alternatives=a.get("alternatives",[]))
        refs,policy=self.index.evidence()
        x.unit(self.path,folder,self.index.src,j,o,refs,policy)
        return dict(job=j),x.projection(self.path,j)

    def retention(self,name,a,q):
        if name=="restore":
            old,_,_=self.previous(a["prior"],"keep",False)
            t=dict(old["ticket"])
            src=full_audit.receipt_path(t["store"])
            dest=self.path/"restored"
            dest.mkdir()
            for fn in ["authority.json","entry.json","seal.json"]:
                x.put(dest/fn,(src/fn).read_bytes())
            for k in read_json(dest/"seal.json")["hashes"]:
                path=src/digest(k.encode())
                if path.is_file():x.put(dest/path.name,path.read_bytes())
            t["store"]=str(dest)
            r=keep.restore_text(dest,t["pin"],t["seal"],{})
            return t,r
        ids=a["references"]
        require(ids and len(set(ids))==len(ids) and set(a.get("optional",[]))<=set(ids),"HISTORY_SCOPE")
        claims={k:self.previous(k,None,False)[0]["result_hash"] for k in ids}
        def reader(refs):
            content={}
            for k,pin in refs.items():
                item=self.entries[k]
                require(item["result_hash"]==pin,"HISTORY_PIN")
                content[k]=project(item)
            return dict(at=self.turn,beliefs=content)
        policy=dict(basis="audited-history/1",ticket=stamp(claims),question=q["question"],state=stamp(reader(claims)),
                    fields={k:dict(needed=k not in a.get("optional",[]),write=True,fallback=None) for k in ids})
        folder=self.path/"storage"
        pin=stamp(policy)
        seal=keep.retain_text(folder,claims,policy,pin,history_reader=reader)
        bundle=read_json(folder/"seal.json")
        return dict(store=str(folder),pin=pin,seal=seal),dict(decisions=bundle["decisions"],seal=seal)
    def compile(self,name,a,q,s):
        docs=self.docs
        scope=self.scope
        facts=a.get("facts",[])
        def local(o,**kw):fact(q,o,source(docs,o),docs,**kw)
        def prior(op):return self.previous(a["prior"],op)
        modern=self.session and self.session.seed.get("fidelity",0)>=4
        if modern and name in ("support","revise"):
            from .reading_protocol import scope_change
            transition=scope_change(self.session,s,a)
            if transition:q["scope_change"]=transition
        if name=="futures":
            q.update(actor=text(a["actor"]),at=a["at"])
            if "prior" in a:
                e,r,_=prior("futures")
                require(r["actor"]==q["actor"],"FUTURE_ACTOR")
                branches=[k for k,v in self.entries.items() if v["op"]=="futures" and
                          any(m["id"]==e["id"] for m in v["links"])]
                q.update(earlier=dict(id=e["id"],receipt=e["result_hash"],at=r["at"],open=r["open"],
                            options=r.get("options",r["open"]),uncertain=r.get("uncertain",[])),
                         branch=text(a["branch"]) if branches else None)
            for o in facts:
                if "option" in o:
                    local(o,option=text(o["option"]),available=o["available"],effect=text(o["effect"]))
                else:local(o,possibility=text(o["possibility"]))
        elif name=="binding":
            p=None
            if a.get("prior"):
                e,r,_=prior("probe")
                require("U2" in e["owners"] and r["audit"]["verdict"]=="PASS_LIMITED","PRIOR_NOT_EXECUTED")
                p=full_record.bind_probe(full_audit.receipt_path(e["path"])/"local",e["ticket"]["job"]["catalog_sha"],scope)
            q.update(actor=text(a["actor"]),when=a["when"],authority=True,only_prior=False,
                     prior=p,prior_seal=stamp(p) if p else None)
            if self.session and self.session.seed.get("causal"):
                q["occurrence"]=True
            if "relation" in a:
                require(q.get("occurrence"),"USE_CURRENT_READER")
                q["relation"]=a["relation"]
                for o in facts:
                    require(not set(o).intersection({"role","start","endTime","relates","target","actor"}),"MIXED_BINDING")
                    local(o,at=o.get("at"))
                return
            for o in facts:
                local(o,actor=o.get("actor",q["actor"]),target=o.get("target",scope),role=o["role"],
                      start=o["start"],end=o["endTime"],relates=o.get("relates"))
        elif name in ("forecast","observe") and ("paths" in a or "movements" in a):
            from .reading_sources import timing
            from . import reading_protocol as rp
            from .reading_links import usable
            require(self.session.seed.get("reader")=="R6","USE_CURRENT_READER")
            q.update(model="paths",turn=self.turn)
            if self.session.seed.get("continuity"):q["clock"]="path"
            if name=="forecast":
                require(set(a)<=set(("paths","facts","hypothesis")),"PATH_FRAME")
                q["paths"]=a["paths"]
                if "hypothesis" in a:
                    k=a["hypothesis"]
                    st=rp.state(self.session)
                    usable(st,[k])
                    p=st["products"][k]
                    require(p["row"] in (35,36,37) and p["scope"]==scope and p["interpretation"]["stop"]=="resolved"
                        and p.get("fact") is not False,"FORECAST_HYPOTHESIS")
                    q["hypothesis"]=dict(id=k,digest=stamp(p),reading=p["result"])
                    self.sources.append(dict(result=k,text=p["result"],edition=stamp(p)))
            else:
                require(set(a)<=set(("prior","movements","branch","facts")),"OBSERVATION_FRAME")
                e,r,old=prior(None)
                require(e["op"] in ("forecast","observe") and r.get("model")=="paths","NOT_PATH_HISTORY")
                fork=any(t["op"]=="observe" and any(h["id"]==e["id"] for h in t["links"]) for t in self.entries.values())
                require(not fork or isinstance(a.get("branch"),str) and a["branch"].strip(),"BRANCH_REQUIRED")
                q.update(prior=e["ticket"],movements=a["movements"],branch=a.get("branch"))
            for o in facts:
                require(set(o)<=set(("id","doc","line","end","excerpt","begin","stop")),"EVIDENCE_NOT_JUDGMENT")
                ref=source(docs,o)
                fact(q,o,ref,docs,**timing(self.session,ref))
        elif name in ("forecast","observe"):
            if name=="forecast":
                site={k:text(a[k])for k in ("actor","obj","place")}
                q.update(**site,signal=text(a["signal"]),step=a.get("step"),now=a["now"],due=a["due"],minimum=a["minimum"],
                         cause=self.previous(a["cause"],"binding")[0]["ticket"] if a.get("cause") else None)
                if "links" in a:q["links"]=a["links"]
                if "until" in a:q["until"]=a["until"]
                roles=("cue","outcome")
            else:
                e,r,old=prior("forecast")
                site={k:old[k]for k in ("actor","obj","place")}
                require(type(a["complete"]) is bool,"COVERAGE")
                q.update(site=site,prior=e["ticket"],at=a["at"],complete=a["complete"])
                roles=("interrupted","excluded","elapsed","outcome")
            for o in facts:
                require(o["role"] in roles,"FORECAST_ROLE")
                local(o,at=o["at"],role=o["role"],value=text(o["value"]),**{k:o.get(k,v)for k,v in site.items()})
        elif name=="quantify":
            require(type(a["closed"]) is bool and a["domain"] and type(a["threshold"] if "threshold" in a else 1)==int,"QUANTIFIER")
            q.update(form=a["form"],threshold=a.get("threshold",1),domain=a["domain"],domain_sha=stamp(a["domain"]),
                     closed=a["closed"],method=dict(kind="relation",predicate=text(a["predicate"])))
            for o in facts:
                require(o["id"] in q["domain"] and o["truth"] in ("yes","no","unknown"),"OUTSIDE_DOMAIN")
                local(o,subject=text(o["subject"]),available=True,relations=[dict(voice=o.get("voice","assertion"),
                      predicate=a["predicate"],truth=o["truth"],subject=o["subject"])])
        elif name=="obligations":
            recipient=a.get("recipient")
            if self.session and self.session.seed.get("lineage"):
                q["response_frame"]=1
            elif recipient is None:require(all(f["role"]=="pending" for f in facts),"RECIPIENT")
            q.update(recipient=text(recipient) if recipient is not None else None,at=a["at"])
            if a.get("prior"):
                _,_,old=prior("obligations")
                require(q["recipient"]==old["recipient"] and q["at"]>=old["at"] and all(o["at"]>old["at"] for o in facts),"PAST_OBLIGATION")
                q.update(sources=deepcopy(old["sources"]),interpretations=deepcopy(old["interpretations"]))
            for o in facts:
                local(o,subject=o.get("subject",scope),recipient=o.get("recipient",recipient),at=o["at"],
                      role=o["role"],parent=o.get("parent"))
                if q.get("response_frame"):
                    for key in ("target","response","remaining","note"):
                        if key in o:q["interpretations"][-1][key]=text(o[key])
        elif name=="return":
            require(a["ranges"],"NO_REFERENCE")
            if a.get("action"):
                e,r,old=self.previous(a["action"],"inquiry")
                plan=next(z for z in old["actions"] if z["id"]==r["next_action"])
                require(all(z["doc"]==plan["doc"] for z in a["ranges"]),"WRONG_ACTION")
                q.update(inquiry=e["id"],selected=plan["id"])
            earlier=None
            if "earlier" in a:
                earlier=self.beliefs[a["earlier"]][scope]
                require(earlier["at"]<self.turn,"FUTURE_HISTORY")
            q.update(then=text(a["then"]),now=text(a["now"]),earlier_record=earlier,allowed=list(docs),byte_budget=48000,prior={})
            for o in a["ranges"]:
                ref=source(docs,o,True)
                fact(q,o,ref,docs,role=text(o["role"]),subject=scope,reason=text(o["reason"]))
        elif name=="support":
            e,r,old=self.previous(a["prior"],"return",not modern)
            q["scope"]=e["scope"]
            require(a["assessments"],"EMPTY_R4")
            q.update(ticket=e["ticket"],then=old["then"],now=old["now"])
            for o in a["assessments"]:
                target=o.get("range",o["id"]) if modern else o["id"]
                segment=next((v for v in r["ranges"] if v["id"]==target and v["state"]=="RETURNED"),None)
                require(segment,"R4_RANGE assessments[].range または id は返却済の範囲ID")
                k=segment["source"]
                body=segment["text"].encode()
                exact=self.session and self.session.seed.get("witness")
                part=(literal if exact else text)(o["quote"]).encode()
                if exact:
                    pos=body.find(part)
                    lo=o.get("at_byte",segment["begin"]+pos)
                    require(type(lo)==int and segment["begin"]<=lo and lo+len(part)<=segment["end"] and
                            body.startswith(part,lo-segment["begin"]) and
                            ("at_byte" in o or body.find(part,pos+1)<0),"WITNESS")
                else:
                    require(body.count(part)==1,"WITNESS")
                    lo=segment["begin"]+body.index(part)
                fact(q,o,quote(k,docs[k]["body"],lo,lo+len(part)),docs,relation=o["relation"],reason=text(o["reason"]),**({"range":target} if modern and "range" in o else {}))
        elif name=="inquiry":
            j={"対象":scope,"変数":text(a["variable"]),"条件":a["conditions"],"版":stamp([scope,a["variable"]])}
            require((s["row"]!=11 or a.get("prior")) and set(a["closed"])<=set(a["conditions"]),"QUESTION_HISTORY")
            old=None
            if a.get("prior"):
                e,r,p=prior("inquiry")
                old=dict(p["judgment"],members={k:v["members"]for k,v in r["changes"].items()})
                remove=set(a.get("remove",[]))
                require(remove<={o["id"]for o in p["interpretations"]},"NOT_PRIOR")
                q["interpretations"]=[o for o in p["interpretations"] if o["id"] not in remove]
                q["sources"].update(p["sources"])
            q.update(judgment=j,old=old,actions=a.get("actions",[]),closed=a["closed"])
            if s["row"]==12 and ("select" in a or a.get("must_move")):
                q.update(select=a.get("select"),withhold="select" in a and a["select"] is None,must_move=a.get("must_move",False),rationale=text(a["rationale"]))
            for plan in q["actions"]:
                require(type(plan["predict"])==dict and ("step" in plan or plan.get("doc") in docs),"PLAN_SOURCE")
            if s["row"]==12:require(q["actions"],"NO_NEXT_STEP")
            returned=None
            if a.get("returned"):
                e,r,p=self.previous(a["returned"],"return")
                require(p.get("inquiry") and p["inquiry"]==a.get("prior"),"UNSELECTED_RETURN")
                returned=[o for o in r["ranges"] if o["state"]=="RETURNED"]
            linked=False
            for o in facts:
                ref=source(docs,o,returned is not None)
                if returned is not None:
                    require(any(v["source"]==ref["source"] and v["edition"]==ref["edition"] and
                            v["begin"]<=ref["begin"]<ref["end"]<=v["end"] for v in returned),"NOT_RETURNED")
                    linked=True
                require(o["condition"] in a["conditions"],"UNRELATED_CONDITION")
                fact(q,o,ref,docs,person=text(o["person"]),version=j["版"],target=scope,condition=o["condition"],relation=o["relation"])
            require(returned is None or linked,"NO_USE_OF_RETURN")
        elif name=="revise":
            if a.get("prior"):
                e,r,_=prior("revise")
                before=r["s2"]
            else:
                before=self.beliefs[a["earlier"]][scope]
            t,result,p=self.previous(a["retrieval"],"return",not modern)
            require(before["at"]<t["turn"]<self.turn and a["axes"] and facts,"TEMPORAL_ORDER")
            if p.get("earlier_record") is not None:require(before==p["earlier_record"],"OTHER_HISTORY")
            provenance={k:dict(source=d["origin"],channel=d["channel"],parent=None,withdrawn=False) for k,d in docs.items()}
            q.update(at=self.turn,before=before,seal=stamp(before),retrieval=t["ticket"],axes=a["axes"],provenance=provenance,
                     question=p["question"])
            for o in facts:
                segment=text(o.get("range",o["id"]))
                ref=next(v["quote"] for v in p["interpretations"] if v["id"]==segment)
                require(any(z["id"]==segment and z["state"]=="RETURNED" for z in result["ranges"]),"NO_INSPECTION")
                route={}
                if "bridge" in o:
                    b=o["bridge"]
                    route["bridge"]=dict(role=text(b["role"]),excerpt=text(b["excerpt"]),reason=text(b["reason"]))
                if "range" in o:route["range"]=segment
                fact(q,o,ref,docs,axis=text(o["axis"]),extent=text(o["extent"]),value=text(o["value"]),
                     at=t["turn"],target=scope,**route)
        else:raise ValueError("UNIMPLEMENTED")
        require(q["interpretations"] or name=="quantify","NO_EVIDENCE")
