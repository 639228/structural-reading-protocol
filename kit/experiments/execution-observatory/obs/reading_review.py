"""Offline review of durable transport and actual owner receipts. Never issues an operation."""
from .reading import Session,get,sha,stamp,require,read_journal,x,uses_for
from .reading_ops import project
from pathlib import Path
from .full_audit import receipt_path,recorded_path
from . import reading_protocol as rp
from .protocol_review import check_activity
from . import reading_sources as library


def inspect_probe(view,cmd,sign,entry,root,rendered):
    """Independently match the U1/U2 witness to the occurrence the reader requested."""
    from .reading_ops import source
    a=cmd["args"]
    job=entry["ticket"]["job"]
    packet=rendered["result"]
    home=root/"source"
    catalog=get(home/"catalog.json")
    windows=catalog["windows"]
    premise=sign["origin"]["text"].encode()
    literal=a.get("literal") is True
    require(not entry["links"] and literal==(not a["tests"]) and job["id"]=="local" and
            job["scope"]==sign["scope"] and job["question"]==sign["question"] and
            job["task"]==("quote" if literal else "constraint") and
            job["text"].encode()==premise==(home/"passage.txt").read_bytes() and
            sha((home/"catalog.json").read_bytes())==job["catalog_sha"] and
            catalog["id"]==stamp(windows)==job["index"]["id"],"PROBE_FRAME")
    expected=dict(id="local",sign=sign["sign"],quote=job["text"],alternatives=a.get("alternatives",[]),
                  need="enough" if literal else "inspect",operation="NONE" if literal else "R8",
                  missing=catalog["id"],reason=cmd["why"])
    require(stamp(packet["candidate"])==stamp(expected),"PROBE_PROPOSAL")
    base=dict(offset=0,length=len(premise),sha256=sha(premise))
    refs=[sign["origin"]]
    raw=(home/"entry.txt").read_bytes()
    p=job["probe"]
    require(windows["premise"]==base and set(windows)==set(p["fields"])|{"premise"}
            and set(p["fields"])==set(p["compare"])==set(p["impacts"]),"PROBE_WINDOWS")
    if literal:
        require(p["fields"]==["literal"] and raw==premise and windows["literal"]==base and
                p["compare"]["literal"]==job["text"] and packet["decision"]=="NO_START"
                and "U2" not in entry["owners"],"LITERAL_INSPECTION")
    else:
        require(len(p["fields"])==len(a["tests"]),"PROBE_COUNT")
        pos=0
        for i,test in enumerate(a["tests"]):
            name=p["fields"][i]
            ref=source(library.view(view),test)
            refs.append(ref)
            chunk=ref["text"].encode()
            end=pos+len(chunk)
            require(name=="field"+str(i) and raw[pos:end]==chunk and
                    windows[name]==dict(offset=pos,length=len(chunk),sha256=sha(chunk),original=ref["source"],
                                        edition=ref["edition"],origin_bytes=[ref["begin"],ref["end"]]) and
                    p["compare"][name]==test["expected"] and
                    p["impacts"][name]==dict(equal=test["same"],different=test["other"]),"PROBE_OBSERVATION")
            pos=end
        require(pos==len(raw),"PROBE_EXTENT")
    require(entry["citations"]==refs,"PROBE_SOURCE")


def inspect_obligations(view,cmd,sign,entry,root):
    """Compare the original response to U6's sealed registration including carried observations."""
    from .reading_ops import source
    a=cmd["args"]
    doc=library.view(view)
    actual=read_journal(root/"owner")[0][1]
    from .reading_ops import text
    if a.get("recipient") is not None:text(a["recipient"])
    req=dict(question=sign["question"],scope=sign["scope"],at=a["at"],recipient=a.get("recipient"),
             response_frame=1,sources={},interpretations=[])
    links=[]
    if a.get("prior"):
        p=view.entries[a["prior"]]
        old=read_journal(receipt_path(p["path"])/"owner")[0][1]
        require(p["op"]=="obligations" and p["scope"]==sign["scope"] and old["recipient"]==req["recipient"]
                and old["at"]<=a["at"] and all(i["at"]>old["at"] for i in a["facts"]),"RESPONSE_PRIOR")
        links=[dict(id=p["id"],result=p["result_hash"])]
        req["sources"].update(old["sources"])
        req["interpretations"].extend(old["interpretations"])
    for f in a["facts"]:
        span=source(doc,f)
        req["sources"][span["source"]]=doc[span["source"]]["body"]
        rec=dict(id=f["id"],quote=span,subject=f.get("subject",sign["scope"]),parent=f.get("parent"),
                 recipient=f.get("recipient",a.get("recipient")),role=f["role"],at=f["at"])
        for key in ("target","response","remaining","note"):
            if key in f:rec[key]=text(f[key])
        req["interpretations"].append(rec)
    require(entry["links"]==links and stamp(req)==stamp(actual) and
            entry["citations"]==[sign["origin"]]+[i["quote"] for i in req["interpretations"]],"RESPONSE_FRAME")


def inspect_binding(view,cmd,sign,entry,root):
    from .reading_ops import source
    from .full_record import bind_probe
    a=cmd["args"]
    req=read_journal(root/"owner")[0][1]
    prior=None
    if a.get("prior"):
        old=view.entries[a["prior"]]
        require(old["op"]=="probe" and old["scope"]==sign["scope"] and "U2" in old["owners"] and
                project(old)["result"]["audit"]["verdict"]=="PASS_LIMITED" and
                entry["links"]==[dict(id=old["id"],result=old["result_hash"])],"BINDING_HISTORY")
        prior=bind_probe(receipt_path(old["path"])/"local",old["ticket"]["job"]["catalog_sha"],sign["scope"])
        prior=dict(prior,path=str(recorded_path(old["path"])/"local"))
    else:require(not entry["links"],"BINDING_HISTORY")
    docs=library.view(view)
    observations=[]
    sources={}
    for item in a["facts"]:
        ref=source(docs,item)
        sources[ref["source"]]=docs[ref["source"]]["body"]
        if "relation" in a:
            require(not set(item).intersection({"role","start","endTime","relates","target","actor"}),"BINDING_TYPE")
            values=dict(at=item.get("at"))
        else:
            values=dict(actor=item.get("actor",a["actor"]),target=item.get("target",sign["scope"]),
                        role=item["role"],start=item["start"],end=item["endTime"],relates=item.get("relates"))
        observations.append(dict(id=item["id"],quote=ref,**values))
    expected=dict(scope=sign["scope"],question=sign["question"],sources=sources,interpretations=observations,
                  actor=a["actor"],when=a["when"],authority=True,only_prior=False,prior=prior,
                  prior_seal=stamp(prior) if prior else None,occurrence=True)
    if "relation" in a:expected["relation"]=a["relation"]
    require(stamp(req)==stamp(expected) and
            entry["citations"]==[sign["origin"]]+[r["quote"] for r in observations],"BINDING_FRAME")


def check_draft_changes(s,turns,page):
    from .nl_exchange import one_reply
    require(len(page["versions"])==len(turns)==2 and 0<turns[0]<turns[1]<=s.turn,"CHANGE_TIME")
    expected=set()
    edges={}
    for t,entry,label in zip(turns,page["versions"],["before","after"]):
        tx=s.history[t-1]
        file=s.root/f"t{t:07d}"/"response.json"
        raw=file.read_bytes()
        answer=one_reply(raw)
        proposal=answer["draft"]
        require(sha(raw)==entry["record"]==tx["files"]["response.json"] and
                entry["turn"]==t and entry["transport"]==tx["source"] and
                entry["statement"]==answer["thought"] and entry["digest"]==stamp(proposal) and
                entry["grounds"]==proposal.get("grounds",[]),"CHANGE_ORIGIN")
        published=[]
        for i,other in enumerate(s.history[t-1:],t):
            if other["kind"]!="TURN":continue
            if i>t:
                reply=(s.root/f"t{i:07d}"/"response.json").read_bytes()
                require(sha(reply)==other["files"]["response.json"],"NEXT_DRAFT_PIN")
                if "draft" in one_reply(reply):break
            if other["done"]:
                if other["activity"]["closed"][-1]["draft"]==proposal:published=[i]
                break
        require(entry["published_at"]==published,"DRAFT_TIME_SUBSTITUTION")
        for side in ("reading","evaluation"):
            if side not in proposal:
                require(page["intervals"].get(side,{}).get(label) is None,"CHANGE_LAYER")
                continue
            expected.add(side)
            part=page["intervals"][side][label]
            data=proposal[side].encode()
            i,j=part["begin"],part["end"]
            require(type(i)==type(j)==int and 0<=i<=j<=len(data) and sha(data)==part["edition"]
                    and data[i:j]==part["text"].encode(),"CHANGE_WORDS")
            pair=(data[:i],data[j:])
            require(pair==edges.setdefault(side,pair),"CHANGE_OMISSION")
    require(expected==set(page["intervals"]),"CHANGE_LAYER")


def verify_timing(s,ref):
    if not s.seed.get("continuity"):return dict(first=library.first_seen(s,ref))
    # Independent partition by all edges, including a partial return.
    l,r=ref["begin"],ref["end"]
    windows=[(n,max(l,a),min(r,b)) for n,a,b in library.deliveries(s,ref["edition"]) if b>l and a<r]
    bounds=sorted({l,r}|{i for _,a,b in windows for i in (a,b)})
    cut=[]
    for a,b in zip(bounds,bounds[1:]):
        n=min(t for t,x,y in windows if x<=a and b<=y)
        if cut and cut[-1][2]==n:cut[-1][1]=b
        else:cut.append([a,b,n])
    return dict(first=min(t for a,b,t in cut),segments=cut)

def inspect_transition(view,sign,args,transition):
    k=args["retrieval"] if "retrieval" in args else args["prior"]
    e=view.entries[k]
    require(e["op"]=="return" and e["turn"]<=view.turn,"RETURN_HISTORY")
    if e["scope"]==sign["scope"] and "scope_link" not in args:
        require(transition is None,"EXTRA_TRANSITION")
        return
    origin=sign["origin"]
    if "scope_link" not in args:
        require(origin.get("result")==k and origin.get("witness"),"UNBOUND_SCOPE")
    reason=args.get("scope_link",sign["sign"])
    require(isinstance(reason,str) and reason.strip() and transition==dict(prior=k,
        receipt=e["result_hash"],before=e["scope"],after=sign["scope"],earlier=e["question"],
        current=sign["question"],relation=reason,origin=stamp(origin)),"SCOPE_CHANGE")

def inspect_prediction(s,cmd,sign,entry,root,product):
    from .reading_ops import source
    args=cmd["args"]
    q=read_journal(root/"owner")[0][1]
    tag=entry["op"]
    paths="paths" in args or "movements" in args
    require(q["scope"]==sign["scope"] and q["question"]==sign["question"] and
            (q.get("model")=="paths")==paths and len(q["interpretations"])==len(args["facts"]),"PREDICTION_FRAME")
    expected=[sign["origin"]]
    if tag=="observe":
        previous=s.entries[args["prior"]]
        require(previous["ticket"]==q["prior"] and previous["scope"]==sign["scope"] and
                previous["turn"]<entry["turn"] and entry["links"]==[dict(id=previous["id"],result=previous["result_hash"])],"OBSERVATION_PARENT")
        if paths:
            fork=any(t["op"]=="observe" and any(r["id"]==previous["id"] for r in t["links"]) for t in s.entries.values())
            require(args["movements"]==q["movements"] and args.get("branch")==q.get("branch") and
                    (not fork or args["branch"].strip()),"MOVEMENT_REQUEST")
        else:require((args["at"],args["complete"])==(q["at"],q["complete"]),"FOLLOW_FRAME")
    elif paths:
        require(q["paths"]==args["paths"] and not entry["links"],"FORECAST_PATHS")
        if "hypothesis" in args:
            k=args["hypothesis"]
            p=rp.state(s)["products"][k]
            require(p["scope"]==q["scope"] and p["row"] in {35,36,37} and
                    k not in rp.state(s).get("superseded",{}) and k not in rp.state(s).get("stale",{}) and
                    p["interpretation"]["stop"]=="resolved" and p.get("fact") is not False and
                    q["hypothesis"]==dict(id=k,digest=stamp(p),reading=p["result"]),"HYPOTHESIS_PIN")
            expected.append(dict(result=k,text=p["result"],edition=stamp(p)))
        else:require("hypothesis" not in q,"INVENTED_HYPOTHESIS")
    else:
        require(all(q.get(k)==args.get(k) for k in ("signal","actor","obj","place","now","due","until","minimum","step","links"))
            and q["cause"]==(s.entries[args["cause"]]["ticket"] if args.get("cause") else None),"RHYTHM_FRAME")
    docs=library.view(s)
    for v,spec in zip(q["interpretations"],args["facts"]):
        m=source(docs,spec)
        expected.append(m)
        if paths:
            require(q.get("clock")==("path" if s.seed.get("continuity") else None),"TIMING_VERSION")
            require(entry["turn"]==q["turn"]==s.turn+1 and v==dict(id=spec["id"],quote=m,**verify_timing(s,m)),"TIMING_EVIDENCE")
        else:
            src=q if tag=="forecast" else q["site"]
            require(v==dict(id=spec["id"],quote=m,at=spec["at"],value=spec["value"],role=spec["role"],
                     **{k:spec.get(k,src[k]) for k in ("actor","place","obj")}),"EVENT_BINDING")
    require(expected==entry["citations"],"PREDICTION_EVIDENCE")

def verify_layout(s,packet):
    # Reconstruct the reader's source from the transmitted form, independently
    # of layout() and scene(). No text normalisation is permitted.
    endings={"B":b"\r\n","N":b"\n","R":b"\r","-":b""}
    layout=packet["layout"]["sources"]
    require(layout.keys()==packet["current"].keys(),"LAYOUT_SET")
    for k,rows in packet["current"].items():
        v=layout[k]
        raw=s.docs[k]["body"].encode()
        a,b=v["begin"],v["end"]
        require(0<=a<=b<=len(raw) and len(rows)==len(v["endings"]) and
                all(m in endings for m in v["endings"]) and "-" not in v["endings"][:-1],"LAYOUT_SIZE")
        ln=1+raw.count(b"\n",0,a)+raw.count(b"\r",0,a)-raw.count(b"\r\n",0,a)
        require(v["continued"]==bool(a and not raw[:a].endswith((b"\r",b"\n"))) and
                all(num==ln+i and "\n" not in line and "\r" not in line
                    for i,(num,line) in enumerate(rows)),"LAYOUT_LINES")
        rebuilt=b"".join(line.encode()+endings[t] for (_,line),t in zip(rows,v["endings"]))
        require(rebuilt==raw[a:b] and sha(rebuilt)==v["sha256"] and
                [s.docs[k]["edition"],a,b]==library.exposed(s)[k] and
                all(not j or raw[j-1:j+1]!=b"\r\n" for j in (a,b)),"LAYOUT_BYTES")

def verify_transport(tx,journal,path,ctx,transport):
    # Journal integrity alone does not attest that mandatory records exist.
    gap=tx["kind"]=="DELIVERY_GAP"
    require(gap or tx["kind"]=="TURN","EXCHANGE_TYPE")
    files={"request.json","response.json","transport.json"}
    if not gap:files.add("packet.json")
    require(set(tx["files"])==files,"EXCHANGE_PINS")
    exchange=dict(receipt=ctx["receipt"],network=transport["network"],
                  request=sha((path/"request.json").read_bytes()),
                  response=sha((path/"response.json").read_bytes()))
    require(type(transport["network"])==bool and journal[1][:2]==("EXCHANGE",exchange),
            "EXCHANGE_BINDING")
    if gap:
        require(len(journal)==3 and "activity" not in tx and "progress" not in tx,
                "GAP_RECORDS")
    else:
        require(tx.get("source")==transport["kind"] and
                journal[2][:2]==("ACK",dict(receipt=ctx["receipt"],uses=tx["uses"])),
                "ACK_RECORD")
        require(not any(k in {"PRE","EXCHANGE","ACK","COMMIT","PEER_RECEIVED"}
                        for k,v,h in journal[3:-1]),"DUPLICATE_TRANSPORT")

def verify_document_time(s,page):
    # Search the accepted prefix backwards, partitioning by earlier right
    # edges. Never impute delivery from a different source of the same bytes.
    ref=page["passage"]
    a,b=ref["begin"],ref["end"]
    intervals=[]
    for n,t in enumerate(s.history[:page["through"]],1):
        if t["kind"]!="TURN":continue
        cut=t["exposure"].get(ref["source"])
        if cut and cut[0]==ref["edition"] and cut[1]<b and cut[2]>a:
            intervals.append((n,cut[1],cut[2]))
    expected=[]
    while a<b:
        valid=[r for r in intervals if r[1]<b<=r[2]]
        require(valid,"UNRECEIVED_PASSAGE")
        n,lo,_=min(valid)
        start=max([a,lo]+[end for i,left,end in intervals if i<n and end<b])
        expected.append([start,b,n])
        b=start
    require(expected and page.get("document_timing")==dict(first=expected[-1][2],
            segments=list(reversed(expected))),"DOCUMENT_TIMING")

def check_documents(docs):
    require(type(docs)==dict,"SOURCE_OBJECT")
    for name,d in docs.items():
        require(type(name)==str and name.strip() and type(d)==dict and
                type(d.get("body"))==str and d.get("visibility") in ("current","archive") and
                sha(d["body"].encode())==d["edition"] and
                ("permit" not in d or d["visibility"]=="archive"),"SOURCE_EDITION")

def check_sequence(seq,docs):
    require(type(seq)==list and all(type(k)==str for k in seq) and
            len(seq)==len(docs) and set(seq)==set(docs),"SOURCE_IDS")

def check_addition(view,path,tx,journal):
    # Reconstruct from the attached input. In old records only visible
    # preserves a mixed/current sequence, not an independent second order.
    require(set(tx["files"])==({"additional.json","seat.json"} if "peer" in tx else {"additional.json"})
            and [k for k,v,h in journal[1:-1]]==(["PEER_RECEIVED"] if "peer" in tx else [])
            and "activity" not in tx and "progress" not in tx and "exposure" not in tx,"ADD_RECORDS")
    data=get(path/"additional.json")
    docs=data["docs"]
    check_documents(docs)
    require("additional.json" in tx["files"] and not set(docs).intersection(view.docs)
            and docs==tx["additional"] and data["instruction"]==tx["instruction"],"SOURCE_EVENT")
    require(not tx["entries"] and not tx["beliefs"] and not tx["uses"] and tx["done"] is False
            and tx["output"]==view.last and tx["pending"]==view.pending,"ADD_STATE")
    require(bool(docs or tx["instruction"] or tx.get("peer")),"EMPTY_ADD")
    require(("peer" in tx)==("seat.json" in tx["files"]) and
            sum(k=="PEER_RECEIVED" for k,v,h in journal)==int("peer" in tx),"ADD_PEER")
    modern=view.seed.get("fidelity",0)>=6 or "order" in data or "registration" in tx
    if modern:
        seq=data.get("order")
        check_sequence(seq,docs)
        require(seq==tx.get("registration"),"SOURCE_ORDER")
    else:seq=None
    require(set(data)==({"docs","instruction","order"} if modern else {"docs","instruction"}),"ADD_INPUT")
    archived=bool(view.seed.get("navigation") and docs and
                  all(v["visibility"]=="archive" for v in docs.values()))
    if tx.get("projection")=="R6.2":
        require(archived and tx["visible"]==view.visible,"ARCHIVE_CHANGED_DISPLAY")
    else:
        # R6 introduced preservation of an existing scene for archive-only
        # additions. Earlier R5b transactions may instead replace the scene.
        require(tx["projection"]=="R5b" and not (archived and
                (modern or view.seed.get("fidelity"))),"ADD_PROJECTION")
        if not docs:require(tx["visible"]==view.visible,"VISIBILITY")
        else:
            check_sequence(tx["visible"],docs)
            if modern:require(tx["visible"]==seq,"VISIBILITY")
    return dict(turn=view.turn+1,selection=tx["visible"],registration=seq,
                evidence="INPUT_AND_COMMIT" if modern else "COMMIT_SELECTION_ONLY",
                current=[k for k in tx["visible"] if (docs if k in docs else view.docs)[k]["visibility"]=="current"])

def examine(original):
    s=Session(original.root,original.index)
    require(s.head==original.head,"STALE_CURSOR")
    if s.seed.get("decisions"):
        # Do not attest a caller's changed state merely because its log head
        # still names the persisted transaction.
        for key in ("turn","seed","history","beliefs","docs","pending","visible","last","entries","finished"):
            require(getattr(s,key)==getattr(original,key),"STATE_DIVERGED "+key)
    view=Session.__new__(Session)
    view.__dict__.update(s.__dict__)
    view.head=read_journal(s.root/"origin")[0][2]
    view.docs=dict(s.seed["documents"])
    view.visible=list(view.seed.get("document_order",view.docs))
    additions=[]
    if view.seed.get("reader")=="R6":
        check_documents(view.docs)
        if view.seed.get("fidelity",0)>=6:
            check_sequence(view.seed.get("document_order"),view.docs)
    view.turn=0
    view.history=[]
    view.beliefs={}
    view.entries={}
    view.pending={}
    view.last=dict(results=[],outcomes=[],thought="",edition=view.head)
    displays=[]
    progress={}
    products={}
    gaps=[]
    rejected=[]
    routes={}
    citations=[]
    for i,tx in enumerate(s.history,1):
        path=s.root/f"t{i:07d}"
        journal=read_journal(path)
        if view.seed.get("horizon"):
            from .reading import interruption,LOCAL
            if tx["kind"]=="ADD" or get(path/"transport.json").get("kind")!=LOCAL:
                event=interruption(view).get("interrupted")
                require(tx.get("interrupted")==event,"INTERRUPTED_VIEW_DRIFT")
                if event:displays.append(dict(turn=i,sections=event["opened"],frames=len(event["views"]),
                                               interrupted=True,acknowledged=False))
            else:require("interrupted" not in tx,"FALSE_INTERRUPT")
        if tx["kind"]=="ADD":
            if view.seed.get("reader")=="R6":
                checked=check_addition(view,path,tx,journal)
                if checked["registration"] is not None or len(tx["additional"])>1:
                    additions.append(checked)
            if "peer" in tx:
                require(tx["peer"]==library.peer_input(view,get(path/"seat.json")) and any(k=="PEER_RECEIVED" and v["digest"]==stamp(tx["peer"]) for k,v,_ in journal),"PEER_PIN")
            if view.seed.get("reader")!="R6":
                data=get(path/"additional.json")
                seq=tx.get("registration")
                if seq is not None:check_sequence(seq,tx["additional"])
                require(data==dict(docs=tx["additional"],instruction=tx["instruction"],
                                   **({"order":seq} if seq is not None else {})) and
                        not set(view.docs)&set(tx["additional"]),"SOURCE_EVENT")
        else:
            ctx,msgs,body=view.plan()
            if view.seed.get("horizon"):verify_layout(view,ctx)
            if view.seed.get("reader")=="R6":
                require(tx["exposure"]==library.exposed(view) and
                        set(ctx["current"])==set(tx["exposure"]),"EXPOSURE_DRIFT")
            if view.seed.get("fidelity",0)>=6:
                require(ctx.get("current_order")==[key for key in view.visible
                        if view.docs[key]["visibility"]=="current"],"DISPLAY_ORDER")
            require(body==(path/"request.json").read_bytes(),"DELIVERY")
            from .reading import LOCAL,inspect_views,new_scene,local_wire
            transport=get(path/"transport.json")
            if view.seed.get("reader")=="R6":verify_transport(tx,journal,path,ctx,transport)
            if transport.get("kind")==LOCAL or tx.get("source")==LOCAL:
                pins,opened=inspect_views(view,ctx)
                wire=(path/"response.json").read_bytes()
                content=get(path/"response.json")["choices"][0]["message"]["content"].encode()
                if view.seed.get("fidelity",0)>=6 and view.history and view.history[-1].get("source")==LOCAL:
                    prev=get(path.parent/f"t{i-1:07d}"/"request.json")
                    from .material_contract import parse
                    before=parse(prev["messages"][1]["content"])
                    if ctx["current"] and before.get("current_order")!=ctx["current_order"]:
                        require("current" in opened,"UNSEEN_SELECTION")
                require(transport==dict(network=False,kind=LOCAL,views=pins,authored=sha(content))
                        and wire==local_wire(content) and {"request","last"}<=opened and
                        (not view.seed.get("horizon") or not ctx["further"] or "further" in opened) and
                        (not new_scene(view,ctx) or "current" in opened) and
                        (tx["kind"]=="DELIVERY_GAP" or tx["source"]==LOCAL),"UNATTESTED_DISPLAY")
                displays.append(dict(turn=i,sections=sorted(opened),frames=len(pins),authored=sha(content)))
            if tx["kind"]=="DELIVERY_GAP":
                require(tx["visible"]==view.visible,"GAP_VISIBILITY")
                gaps.append(i)
                require(tx["output"]==view.last and not tx["entries"] and not tx["uses"]
                        and not tx["additional"] and not tx["beliefs"] and tx["pending"]==view.pending
                        and tx["done"] is False,"GAP_EXECUTED")
            else:
                reply=x.one_reply((path/"response.json").read_bytes())
                require(reply["ack"]==ctx["receipt"] and tx["uses"]==uses_for(reply,rp.presented(view),view if view.seed.get("reader")=="R6" else None),"ACK")
                require(tx["output"]==get(path/"packet.json") and tx["output"]["thought"]==reply["thought"],"PACKET")
                for j,u in enumerate(tx["uses"]):
                    citations.append(dict(turn=i,position=j,**u))
                if tx.get("citation_feedback"):
                    require(tx["output"].get("unverified_uses",[])==[dict(id=u["id"],position=j)
                        for j,u in enumerate(tx["uses"]) if u["status"]=="UNVERIFIED"],"UNREPORTED_USE")
                for r in view.last["results"]:
                    step=progress[r["id"]]
                    step["returned_to_reader"]=True
                    step.setdefault("receipt_turn",i)
                    step.setdefault("receipt_type",tx["source"])
                    mentions=[v for v in tx["uses"] if v["id"]==r["id"]]
                    step.setdefault("receipts",[]).append(dict(turn=i,transport=tx["source"],uses=mentions))
                    if any(v["status"]=="CITED" for v in mentions):step["cited"]=True
                for k,value in view.last.get("products",{}).items():
                    require(k in products and stamp(value)==products[k]["digest"],"PRODUCT_RECEIPT")
                    products[k]["ack"].append(dict(turn=i,transport=tx["source"],uses=[u for u in tx["uses"] if u["id"]==k]))
                for k,value in tx["output"]["products"].items():
                    products.setdefault(k,dict(turn=i,row=value["row"],digest=stamp(value),ack=[]))
                pages=[]
                for lookup in reply.get("lookup",[]):
                    try:pages.append(s.index.lookup(tx["pending"],lookup))
                    except (KeyError,ValueError,TypeError):pass
                for t in reply.get("history",[]):
                    try:page=library.return_page(view,t)
                    except Exception:continue
                    if view.seed.get("fidelity",0)>=6 and type(t)==dict and "passage" in t:
                        verify_document_time(view,page)
                    if type(t)==dict and "versions" in t:
                        when=library.position_view(view,t["through"]) if view.seed.get("lineage",0)>=2 and "through" in t else view
                        check_draft_changes(when,t["versions"],page)
                    pages.append(page)
                require(tx["output"]["pages"]==pages,"WRONG_RULE_PAGE")
                signs={v["key"]:v for k,v,h in journal if k=="SIGN"}
                for key,proposal in tx["pending"].items():
                    if key in view.pending:
                        require(proposal==view.pending[key],"REWRITTEN_SIGN")
                    else:
                        data=reply["find"][int(key.split(".")[1])-1]
                        if view.seed.get("judgments") and "point" in data:
                            parent=rp.state(view)["products"][data["result"]]
                            origin=proposal["origin"]
                            part=parent["points"][data["point"]]
                            require(origin["result"]==data["result"] and
                                    data.get("excerpt",part["statement"])==part["statement"] and
                                    not set(data).intersection(("claim","draft","fragment","range","doc","request",
                                                                "turn","at_byte","from_doc")),"POINT_SIGN_SOURCE")
                            require(stamp(part)==stamp(origin["qualification"]) and origin["edition"]==stamp(parent)
                                    and origin["text"]==part["statement"] and origin["point"]==data["point"],"POINT_SIGN")
                        if view.seed.get("decisions") and "revisit" in data:
                            parent=proposal["revisit"]
                            prior_attempt=next(r for r in view.history[parent["turn"]-1]["attempts"] if r["id"]==data["revisit"])
                            require(prior_attempt["candidate"] not in view.pending and parent["decision"]==stamp(prior_attempt)
                                    and parent["change"]==data["change"] and parent["id"]==prior_attempt["id"],"FALSE_REVISIT")
                        if view.seed.get("provenance") and proposal["origin"].get("kind")=="instruction":
                            from .protocol_review import verify_instruction
                            verify_instruction(view,data,proposal["origin"])
                        if view.seed.get("provenance") and proposal["origin"].get("kind")=="reader":
                            t=data["turn"]
                            require(view.history[t-1]["kind"]=="TURN" and data["excerpt"] in
                                    x.one_reply((s.root/f"t{t:07d}"/"response.json").read_bytes())["thought"],"ECHO_AS_ORIGIN")
                        if view.seed.get("search",0)>=3 and "draft" in data:
                            n=data["turn"]
                            require(type(n)==int and 1<=n<i,"DRAFT_SIGN_TIME")
                            p=s.root/f"t{n:07d}"
                            a=x.one_reply((p/"response.json").read_bytes())["draft"]
                            side=data["draft"]
                            words=data["excerpt"]
                            body=a[side]
                            offset=data.get("offset",body.find(words))
                            require(side in ("reading","evaluation") and type(offset)==int and offset>=0 and
                                    ("offset" in data or body.rfind(words)==offset) and
                                    words and body.startswith(words,offset) and
                                    proposal["origin"]==dict(kind="draft",turn=n,side=side,offset=offset,text=words,
                                        edition=stamp(a),accepted=any(tag=="DRAFT" and entry["body"]==stamp(a)
                                        for tag,entry,_ in read_journal(p))),"DRAFT_SIGN")
                        if "witness" in proposal["origin"]:
                            w=proposal["origin"]["witness"]
                            ref=data["result"]
                            if ref in view.entries:
                                spans=[z for z in project(view.entries[ref])["result"]["ranges"] if z["state"]=="RETURNED"
                                       and z["id"]==data.get("range",z["id"])]
                            else:
                                doc=rp.state(view)["products"][ref]["result"]
                                spans=doc.get("hits") or [doc.get("quote")]
                            require(sum(1 for z in spans if z and z["source"]==w["source"] and z["edition"]==w["edition"]
                                  and z["begin"]<=w["begin"]<w["end"]<=z["end"]
                                  and z["text"].encode()[w["begin"]-z["begin"]:w["end"]-z["begin"]]==w["text"].encode())==1 and
                                  w["text"]==proposal["origin"]["text"],"SIGN_WITNESS")
                        require(view.signal(key,data)==proposal==signs[key]["sign"] and
                                signs[key]["index"]==stamp(s.index.row(proposal["row"])),"SIGN")
                if view.seed.get("reader")=="R6":
                    for pos,_ in enumerate(reply.get("find",[]),1):
                        label=f"c{i}.{pos}"
                        evidence=signs.get(label)
                        record=next((r for r in tx["output"]["outcomes"] if r.get("id")==label),None)
                        if evidence:
                            item=evidence["sign"]
                            if item["row"] in rp.CONTROL:
                                require(record and record["status"]=="CONTROL" and label not in tx["pending"],"CONTROL_SIGN")
                            else:require(tx["pending"].get(label)==item,"SIGN_DROPPED")
                        else:require(record and record["status"]=="HOLD" and label not in tx["pending"],"SIGN_UNACCOUNTED")
                        routes[label]=dict(turn=i,registered=bool(evidence),record=record,
                            sign=stamp(evidence["sign"]) if evidence else None,attempts=[])
                    require(set(signs)=={k for k,v in routes.items() if v["turn"]==i and v["registered"]},"EXTRA_SIGN")
                attempts=[v for k,v,_ in journal if k=="ATTEMPT"]
                require(attempts==tx["attempts"],"LOST_DECISION")
                used_signs=set()
                retained=[v for tag,v,_ in journal if tag=="RETAIN_SIGN"]
                awaiting={v["id"]:v for k,v,_ in journal if k=="AWAIT_PROCEDURE"}
                for pos,choice in enumerate(reply.get("work",[]),1):
                    key=choice.get("candidate")
                    if type(key)!=str or key not in view.pending:continue
                    origin=view.pending[key]
                    item=f"r{i}.{pos}"
                    outcome=next(o for o in tx["output"]["outcomes"] if o.get("id")==item)
                    rec=attempts.pop(0)
                    reason=outcome.get("reason")
                    extra={}
                    if view.seed.get("decisions",0)>=2:
                        extra["operation"]=choice.get("operation")
                        if outcome["status"]=="NO_START":
                            require(choice.get("sufficient") is not False or choice.get("separates") is not True,
                                    "MISSED_REQUIRED_OPERATION")
                            reason=None
                        elif choice.get("need")=="unknown" and outcome["status"]=="HOLD" and outcome.get("reason")==choice.get("why"):
                            reason=None
                    require(rec==dict(id=item,candidate=key,scope=origin["scope"],question=origin["question"],row=origin["row"],
                        sign=stamp(origin),need=choice.get("need"),why=choice.get("why"),difference=choice.get("difference"),
                        status=outcome["status"],result=stamp(outcome),error=reason,**extra),"ALTERED_DECISION")
                    if choice.get("need")!="yes":
                        require(outcome["status"] in ("NO_START","HOLD") and item not in tx["entries"]
                                and not any(tag in ("REGISTER","DECIDE") and val["id"]==item for tag,val,_ in journal),"FIRED_WITHOUT_NEED")
                    if outcome["status"]=="NO_START":
                        require(key not in used_signs and choice["need"]=="no" and choice["why"]==outcome["reason"],"FALSE_NONSTART")
                    if key in routes:routes[key]["attempts"].append(dict(turn=i,operation=item,status=rec["status"],need=rec["need"]))
                    if view.seed.get("horizon") and transport.get("kind")==LOCAL and choice.get("need")=="yes" and key not in used_signs:
                        row=origin["row"]
                        owners={view.index.index[row]["owner"]}|({"I2"} if row==45 else set())
                        available=("task."+key in opened or "activity" in opened or
                                   {"law."+k for k in owners}<=opened)
                        if not available:
                            require(awaiting.pop(item,None)==dict(id=item,key=key,rule=sorted(owners)) and
                                    outcome==dict(id=item,row=row,status="HOLD",candidate=key,reason="OPEN_PROCEDURE --show task."+key) and
                                    item not in tx["entries"] and
                                    not any(tag in ("REGISTER","DECIDE") and val["id"]==item for tag,val,_ in journal),"UNSEEN_PROCEDURE")
                            continue
                    if view.seed.get("decisions") and key not in used_signs and outcome["status"]=="HOLD":
                        if choice.get("need")=="unknown" and isinstance(choice.get("why"),str) and choice["why"].strip():
                            require(any(d.get("id")==item and d.get("scope")==origin["scope"] and
                                        d["reason"]==choice["why"] for d in tx["activity"]["limits"]),"MISSING_LIMIT")
                        else:
                            require(retained and retained.pop(0)==dict(id=item,key=key,sign=stamp(origin))
                                    and outcome.get("candidate")==key and item not in tx["entries"]
                                    and not any(tag in ("REGISTER","DECIDE") and rec["id"]==item for tag,rec,_ in journal),
                                    "LOST_RETRY")
                            continue
                    used_signs.add(key)
                require(not retained,"UNEXPLAINED_RETRY")
                require(not awaiting and not attempts and set(view.pending)-set(tx["pending"])==used_signs,"SILENT_SIGN_LOSS")
                registered={v["id"]:v for k,v,h in journal if k in ("REGISTER","DECIDE")}
                handed={v["id"]:v["receipt"] for k,v,h in journal if k=="HANDOFF"}
                require(set(handed)==set(tx["entries"]),"INCOMPLETE_HANDOFF")
                for rid,e in tx["entries"].items():
                    root=path/rid
                    require(e==get(root/"entry.json") and receipt_path(e["path"])==root,"ENTRY")
                    v=registered[rid]
                    prior=view.pending[v["key"]]
                    require(prior["row"]==v["row"] and stamp(prior)==v["sign"] and
                            get(root/"authority.json")==s.index.row(v["row"]) and
                            sha((root/"authority.json").read_bytes())==v["procedure"],"OWNER_RULE")
                    cmd=reply["work"][int(rid.split(".")[1])-1]
                    require(cmd["need"]=="yes" and cmd["candidate"]==v["key"] and cmd["operation"]==e["op"]==v["op"]
                            and e["op"] in s.index.row(v["row"])["actions"] and cmd["difference"].strip(),"AUTHORITY")
                    result=project(e)
                    if e["op"] in ("forecast","observe") and view.seed.get("reader")=="R6":
                        inspect_prediction(view,cmd,prior,e,root,result)
                    if view.seed.get("fidelity",0)>=4 and e["op"] in ("support","revise"):
                        a=cmd["args"]
                        parent_id=a["prior"] if e["op"]=="support" else a["retrieval"]
                        parent_entry=view.entries[parent_id]
                        q=read_journal(root/"owner")[0][1]
                        inspect_transition(view,prior,a,e.get("scope_change"))
                        require(q.get("scope_change")==e.get("scope_change") and
                                e["scope"]==prior["scope"] and e["question"]==prior["question"] and
                                q["scope"]==(parent_entry["scope"] if e["op"]=="support" else e["scope"])
                                and dict(id=parent_id,result=parent_entry["result_hash"]) in e["links"],"PARENT_SCOPE")
                    if e["op"]=="support" and view.seed.get("witness"):
                        a=cmd["args"]
                        q=read_journal(root/"owner")[0][1]
                        parent=project(view.entries[a["prior"]])
                        require(parent["op"]=="return" and q["ticket"]==view.entries[a["prior"]]["ticket"] and
                                len(q["interpretations"])==len(a["assessments"])>0,"SUPPORT_PARENT")
                        for item,record in zip(a["assessments"],q["interpretations"]):
                            segment=next(x for x in parent["result"]["ranges"] if x["id"]==item.get("range",item["id"])
                                         and x["state"]=="RETURNED")
                            part=item["quote"].encode()
                            buf=segment["text"].encode()
                            witness=record["quote"]
                            at=item.get("at_byte",segment["begin"]+buf.find(part))
                            require(type(at)==int and part and segment["begin"]<=at and at+len(part)<=segment["end"] and
                                    buf[at-segment["begin"]:at-segment["begin"]+len(part)]==part and
                                    ("at_byte" in item or buf.find(part)==buf.rfind(part)) and
                                    witness==dict(source=segment["source"],edition=segment["edition"],begin=at,
                                                  end=at+len(part),text=item["quote"]) and
                                    record==dict(id=item["id"],relation=item["relation"],reason=item["reason"],quote=witness,**({"range":item["range"]} if "range" in item and view.seed.get("fidelity",0)>=4 else {})),
                                    "SUPPORT_POSITION")
                    if e["op"]=="revise":
                        a=cmd["args"]
                        q=read_journal(root/"owner")[0][1]
                        last=view.entries[a["retrieval"]]
                        require(last["op"]=="return" and q["retrieval"]==last["ticket"] and (view.seed.get("fidelity",0)>=4 or q["scope"]==last["scope"]) and
                                q["axes"]==a["axes"] and len(q["interpretations"])==len(a["facts"]),"UPDATE_INPUT")
                        for raw,m in zip(a["facts"],q["interpretations"]):
                            require(all(raw[k]==m[k] for k in ("id","axis","extent","value")) and
                                    raw.get("range")==m.get("range") and m["at"]==last["turn"] and
                                    raw.get("bridge")==m.get("bridge"),"UPDATE_BRIDGE")
                    if e["op"]=="probe" and view.seed.get("causal"):
                        inspect_probe(view,cmd,prior,e,root,result)
                    if e["op"]=="obligations" and view.seed.get("lineage"):
                        inspect_obligations(view,cmd,prior,e,root)
                    if e["op"]=="binding" and view.seed.get("causal"):
                        inspect_binding(view,cmd,prior,e,root)
                    if e["op"]=="futures":
                        from .reading_ops import source
                        a=cmd["args"]
                        q=read_journal(root/"owner")[0][1]
                        require(q["actor"]==a["actor"] and q["at"]==a["at"] and q["scope"]==prior["scope"]
                                and len(q["interpretations"])==len(a["facts"]),"FUTURE_FRAME")
                        for o,raw in zip(q["interpretations"],a["facts"]):
                            keys=("option","available","effect") if "option" in raw else ("possibility",)
                            require(o==dict(id=raw["id"],quote=source(library.view(view),raw),
                                            **{k:raw[k] for k in keys}),"FUTURE_SOURCE")
                        if "prior" in a:
                            old=project(view.entries[a["prior"]])
                            z=old["result"]
                            fork=any(t["op"]=="futures" and any(link["id"]==a["prior"] for link in t["links"])
                                     for t in view.entries.values())
                            require(old["op"]=="futures" and old["scope"]==q["scope"] and z["actor"]==q["actor"]
                                    and q["branch"]==(a["branch"] if fork else None)
                                    and e["links"]==[dict(id=old["id"],result=old["receipt"])]
                                    and q["earlier"]==dict(id=old["id"],receipt=old["receipt"],at=z["at"],
                                        open=z["open"],options=z.get("options",z["open"]),uncertain=z.get("uncertain",[])),
                                    "FUTURE_PARENT")
                        else:require("earlier" not in q and not e["links"],"FALSE_HISTORY")
                    if e["op"]=="return" and "earlier" in cmd["args"]:
                        require(result["result"]["earlier_record"]==view.beliefs[cmd["args"]["earlier"]][e["scope"]],"PAST_BELIEF")
                    require(stamp(result)==handed[rid] and result in tx["output"]["results"],"WRONG_RESULT")
                    for link in e["links"]:
                        require(view.entries[link["id"]]["result_hash"]==link["result"],"LINK")
                    for ref in e["citations"]:
                        if "source" in ref:
                            doc=view.docs[ref["source"]]
                            data=doc["body"].encode()
                            require(sha(data)==ref["edition"] and (not "text" in ref or
                                   data[ref["begin"]:ref["end"]]==ref["text"].encode()),"EVIDENCE")
                    progress[rid]=dict(owners=e["owners"],op=e["op"],turn=i,row=v["row"],limit=e["limit"],
                        result=e["result_hash"],links=e["links"],returned_to_reader=False,cited=False,path=str(root))
                if view.seed.get("reader")=="R6":
                    expected=view.visible
                    moves=[v for k,v,_ in journal if k=="RESUME_DOCS"]
                    if view.seed.get("navigation") and "resume_docs" in reply:
                        try:
                            expected=library.resume_selection(view,reply,tx["progress"])
                        except (TypeError,ValueError,KeyError,AssertionError) as exc:
                            require(not moves and any(o.get("action")=="resume_docs" and o["status"]=="HOLD" and
                                o["reason"]==str(exc)[:130] for o in tx["output"]["outcomes"]),"RESUME_REJECTION")
                        else:
                            require(moves==[dict(keys=reply["resume_docs"])] and expected==reply["resume_docs"] and
                                    all(view.docs[d]["visibility"]=="current" and "permit" not in view.docs[d]
                                    for d in expected),"RESUME_EVENT")
                    else:require(not moves,"UNREQUESTED_DISPLAY")
                    require(tx["visible"]==expected,"WRONG_RESUME")
                check_activity(view,reply,tx,journal,path,registered)
                if view.seed.get("provenance"):
                    sent={d["id"] for d in tx["output"]["results"]}|set(tx["output"]["products"])
                    wanted=sent & (set(reply.get("recall",[]))|set(reply.get("retrieve",[])))
                    retained=tx["output"].get("reception",{})
                    require(set(retained)==wanted and all(retained[k]==library.reception(view,k) for k in wanted),"MISSING_QUALIFICATION")
                for e in tx["output"]["results"]:
                    if e["id"] not in tx["entries"]:
                        require(e["id"] in reply["recall"] and e==project(view.entries[e["id"]]),"UNREQUESTED_RESULT")
                rejected.extend(e for e in tx["output"]["outcomes"] if e["status"] in ("HOLD","NO_START","UNIMPLEMENTED","UNCONFIRMED"))
        view.apply(tx,journal[-1][2])
    extension={}
    if view.seed.get("reader")=="R6":
        by_start={}
        for key,p in rp.state(s)["products"].items():by_start.setdefault(p.get("start"),[]).append(key)
        for chain in routes.values():
            for item in chain["attempts"]:
                op=item["operation"]
                item["owner_receipt"]=op in progress
                item["products"]=by_start.get(op,[])
                item["citations"]=[z for z in citations if z["id"] in [op,*item["products"]]]
        if view.seed.get("decisions"):
            for key,chain in routes.items():
                if chain["registered"]:
                    sig=view.history[chain["turn"]-1]["pending"].get(key)
                    if sig and "revisit" in sig:chain["revisit"]=sig["revisit"]
        from .reading_links import dependency_graph
        # A formal dependency, a reader's explicit citation and semantic contribution
        # answer different questions. Never infer the third from the other two.
        graph=dependency_graph(s,rp.state(s),{})[0]
        extension=dict(sign_routes=routes,uses=citations,
                       dependencies={k:sorted(v) for k,v in graph.items()})
    if view.seed.get("judgments"):
        # Usage attributed by a reader remains subject to semantic review.
        extension["point_transfers"]=[dict(recipient=k,**v) for k,p in rp.state(s)["products"].items()
                                      for v in p.get("draw",[])]
    if s.seed.get("issues"):
        from .reading_links import issue_records
        records=issue_records(s)
        if records:
            extension["issues"]={k:dict(parent=v["parent"],turn=v["turn"],digest=stamp(v),
                via=v.get("via"),side=v["sides"][0],dependents=sorted(a for a,b in graph.items()
                if k in b and a!=v["parent"])) for k,v in records.items()}
    relocated={key:dict(recorded=v["path"],checked=progress[key]["path"]) for key,v in s.entries.items()
               if v["path"]!=progress[key]["path"]}
    if additions:extension["addition_checks"]=additions
    if relocated:extension["relocated"]=relocated
    if displays:extension.update(local_displays=displays,reader_identity="EXTERNAL_ATTRIBUTION_ONLY")
    return dict(**extension,verdict="GAPS_RECORDED" if gaps else "TRACE_MATCH",turns=s.turn,head=s.head,actions=progress,reader_products=products,
                gaps=gaps,local=rejected,semantic_use="NOT_CERTIFIED",finished=s.finished,protocol=dict(closures=rp.state(s)["closed"],
                open_debt=list(rp.state(s)["debt"]),active=list(rp.state(s)["active"]),products=list(rp.state(s)["products"])))
