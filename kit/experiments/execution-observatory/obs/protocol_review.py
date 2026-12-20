"""Independent journal and transport tests. A valid receipt does not certify meaning."""
from .reading_protocol import state
from .effect_review import transition,check_steps,audit_layers
from . import reading_sources as library, reading_links as links
from .text_evidence import stamp,bind
from .material_contract import require,parse
from .source_loader import sha

def verify_reading_sources(s,draft,closure=None):
    from .reading_ops import source
    specs=draft.get("reading_refs",[])
    require(isinstance(specs,list) and ("reading_refs" not in draft or "reading" in draft),"READING_REFS")
    actual=[]
    for item in specs:
        require(isinstance(item,dict) and "doc" in item and
                not any(k in item for k in ("claim","request","turn","result")),"READING_SOURCE")
        span=source(library.view(s),item)
        if s.seed.get("fidelity",0)>=2 and "received" in item:
            # Check the actual coverage as well as resolving the requested quote.
            require("page_bytes" in s.docs[span["source"]] and item["received"] is True,"SERIAL_ONLY")
            library.exposure_parts(s,span)
        actual.append(span)
    if closure is not None:
        require(("reading_refs" in draft)==("reading_sources" in closure) and
                stamp(actual)==stamp(closure.get("reading_sources",[])),"READING_SOURCE")


def verify_instruction(s,item,anchor):
    words=item.get("words") if "request" not in item else item["request"]
    choices=[(0,s.seed["request"])]+[(t,x["instruction"]) for t,x in enumerate(s.history,1) if x.get("instruction")]
    hits=[(n,v) for n,v in choices if words in v and ("request_turn" not in item or item["request_turn"]==n)]
    require(len(hits)==1 and type(item.get("request_turn",0))==int,"REQUEST_TIME_MISMATCH")
    n,body=hits[0]
    b=body.encode()
    matches=[i for i in range(len(body)) if body.startswith(words,i) and ("offset" not in item or item["offset"]==i)]
    require(len(matches)==1 and type(item.get("offset",0))==int,"REQUEST_OCCURRENCE")
    pos=len(body[:matches[0]].encode())
    end=pos+len(words.encode())
    require(b[pos:end]==words.encode() and anchor==dict(kind="instruction",turn=n,text=words,
            begin=pos,end=end,edition=sha(b)),"REQUEST_ANCHOR")

def audit_copy(s,key,ident,raw):
    # Replay in event order. No access to a mutable external file.
    import re
    prior=state(s)
    require(s.seed.get("search") and type(ident)==str and re.fullmatch(r"r[1-9][0-9]*\.[1-9][0-9]*",ident)
            and ident not in prior.get("stale",{}) and ident not in prior.get("superseded",{}),"REPLAY_ID")
    n=int(ident[1:].split(".")[0])
    p=prior["products"][ident]
    r=p["result"]
    require((p.get("mode")=="fetch" and r["quote"]["source"]==key) or
            (p.get("mode")=="locate" and "next_byte" in r and r["coverage"][0]["source"]==key),"REPLAY_PARENT")
    f=s.root/f"t{n:07d}"/ident/"acquired.bin"
    permit=s.docs[key]["permit"]
    require(f.resolve(strict=True)==f and f.read_bytes()==raw and sha(raw)==permit["sha256"],"REPLAY_EDITION")
    return r,dict(id=ident,record=stamp(r),manifest=permit["manifest"],edition=sha(raw))


def audit_window(s,args,result,full,ref,raw):
    params=dict(args)
    if "around" in args:
        spec=args["around"]
        allowed={"result","before","after","hit"}
        if s.seed.get("fidelity",0)>=5 and "chars" in spec:allowed={"result","hit","chars"}
        require(set(args)=={"doc","around"} and set(spec)<=allowed,"REPLAY_WINDOW")
        ident=spec["result"]
    else:ident=params.pop("saved")
    previous,route=audit_copy(s,args["doc"],ident,full)
    require(route==result["saved"] and result["receipt"]=="saved edition","REPLAY_ROUTE")
    if "around" not in args:
        require("anchor" not in result,"UNASKED_HIT")
        return audit_fetch(params,full,ref,raw)
    choices=[previous["quote"]] if "quote" in previous else previous["hits"]
    h,l,r=spec.get("hit",0),spec.get("before",0),spec.get("after",0)
    require(all(type(x)==int and x>=0 for x in (h,l,r)) and h<len(choices)
            and (len(choices)==1 or "hit" in spec),"REPLAY_SELECTION")
    anchor=choices[h]
    require(anchor==result["anchor"] and 0<len(raw)<=24000,"REPLAY_HIT")
    if "chars" in spec:
        width=spec["chars"]
        require(type(width)==int and width>=0,"REPLAY_CHARS")
        a,b=anchor["begin"],anchor["end"]
        require(0<=a<b<=len(full) and full[a:b]==anchor["text"].encode(),"REPLAY_ANCHOR")
        for _ in range(width):
            if a==0 and b==len(full):break
            if a:
                a-=1
                while a and full[a]&192==128:a-=1
            if b<len(full):
                b+=1
                while b<len(full) and full[b]&192==128:b+=1
            require(b-a<=24000,"REPLAY_CHARS")
        require((ref["begin"],ref["end"])==(a,b) and raw==full[a:b],"REPLAY_CONTEXT")
        return
    # Walk complete byte lines independently of the runtime's regex.
    import bisect
    from array import array
    ends=array("I",[0])
    i=0
    while i<len(full):
        if full[i] in (10,13):
            i+=2 if full[i:i+2]==b"\r\n" else 1
            ends.append(i)
            if i>=anchor["end"] and len(ends)-1-bisect.bisect_left(ends,anchor["end"])>=r:break
        else:i+=1
    if ends[-1]<i:ends.append(i)
    a=ends[max(0,bisect.bisect_right(ends,anchor["begin"])-1-l)]
    b=ends[min(len(ends)-1,bisect.bisect_left(ends,anchor["end"])+r)]
    require((ref["begin"],ref["end"])==(a,b) and raw==full[a:b],"REPLAY_CONTEXT")


def audit_search(s,args,p,raw):
    key=args["resource"]
    doc=s.docs[key]
    permit=doc["permit"]
    digest=sha(raw)
    require(digest==permit["sha256"] and len(raw)<=64000000,"SOURCE_EDITION")
    extra={}
    parent=None
    if "after" in args or "saved" in args:
        require(not ("after" in args and ("from_byte" in args or "saved" in args)),"BAD_RESUME")
        saved,extra["saved"]=audit_copy(s,key,args.get("after",args.get("saved")),raw)
        if "after" in args:
            require(saved.get("next_byte") is not None and saved["needle"]==args["needle"],"BAD_PRIOR_SEARCH")
            parent=saved
    require(set(args)<={"needle","resource","from_byte","limit","after","saved"} and
            type(args["needle"]) is str and args["needle"],"SOURCE_SEARCH")
    start=parent["next_byte"] if parent else args.get("from_byte",0)
    size=args.get("limit",32)
    require(type(start) is int and 0<=start<=len(raw) and type(size) is int and size>0,"SEARCH_WINDOW")
    raw[:start].decode()
    raw[start:].decode()
    part=args["needle"].encode()
    limit=min(size,max(1,18000//(len(part)+len(key.encode())+210)))
    offsets=[]
    cursor=start
    while True:
        i=raw.find(part,cursor)
        if i<0 or len(offsets)==limit:break
        offsets.append(i)
        cursor=i+1
    stop=len(raw) if i<0 else i
    expected=[dict(source=key,edition=digest,begin=a,end=a+len(part),text=args["needle"]) for a in offsets]
    # Count completed line terminators in a single pass. CRLF has a single end.
    import re
    boundaries=re.compile(rb"\r\n?|\n").finditer(raw,0,stop)
    boundary=next(boundaries,None) if offsets else None
    n=1
    lines=[]
    for pos in offsets:
        while boundary and boundary.end()<=pos:
            n+=1
            boundary=next(boundaries,None)
        lines.append(n)
    scope=dict(source=key,edition=digest,begin=start,end=stop,total=len(raw),manifest=permit["manifest"],
               origin=doc["origin"],medium=doc["channel"],via=permit["via"],third_party=permit["third_party"])
    if s.seed.get("search"):
        begin=parent["extent"]["begin"] if parent else start
        count=len(expected)+(parent["extent"]["count"] if parent else 0)
        extra["extent"]=dict(doc=key,edition=digest,needle=args["needle"],begin=begin,end=stop,
                             total=len(raw),count=count,complete=begin==0 and stop==len(raw))
        if parent:
            require(parent["extent"]["end"]==start and parent["extent"]["edition"]==digest,"RESUME_GAP")
            extra["extent"]["previous"]=args["after"]
    require(stamp(p)==stamp(dict(needle=args["needle"],scope=[],hits=expected,lines=lines,next_byte=i if i>=0 else None,**extra,
            coverage=[scope],claim="指定版の開始位置区間に限る逐字一致。linesは出現開始行。続きはfrom_byte。出典・歴史的支持・独立性は別。")),"SEARCH_RECORD")


def audit_fetch(args,full,ref,raw):
    require(set(args)<={"doc","line","end","begin","stop","excerpt","at_byte"} and raw and len(raw)<=24000,
            "FETCH_INPUT")
    full.decode()
    require("at_byte" not in args or ("excerpt" in args and type(args["at_byte"]) is int and
            args["at_byte"]==ref["begin"]),"FETCH_OCCURRENCE")
    if "excerpt" in args:require(raw==args["excerpt"].encode(),"FETCH_WORDS")
    if "begin" in args:
        require(not {"line","end"}&args.keys() and type(args["begin"])==type(args["stop"])==int and
                0<=args["begin"]<args["stop"]<=len(full),"FETCH_INTERVAL")
        return
    lines=full.splitlines(True)
    a,b=args["line"],args.get("end",args["line"])
    require(type(a)==type(b)==int and 1<=a<=b<=len(lines) and "stop" not in args,"FETCH_LINES")
    start=sum(map(len,lines[:a-1]))
    block=b"".join(lines[a-1:b])
    if "excerpt" in args:
        require(start<=ref["begin"] and ref["end"]<=start+len(block) and
                ("at_byte" in args or block.find(raw)==block.rfind(raw)==ref["begin"]-start),"FETCH_SELECTION")
    else:require(block.rstrip(b"\r\n")==raw and ref["begin"]==start,"FETCH_SLICE")

def verify_beliefs(s,reply,tx):
    # At the time of recording, prior results and products that have just
    # been performed are available. The following work batch is not.
    expected={}
    rejects=[i for i in tx["output"]["outcomes"] if i.get("field")=="beliefs"]
    st=tx["activity"]
    prior=state(s)
    results=set(s.entries)|set(prior["products"])|{key for key in st["products"] if key.startswith("p")}
    unavailable=set(st.get("superseded",{}))|set(st.get("stale",{}))
    if not s.seed.get("relations"):unavailable.update(prior.get("superseded",{}))
    unavailable.update(k for k,r in st["products"].items() if r.get("mode")=="externalize")
    for i,item in enumerate(reply.get("beliefs",[])):
        if rejects and rejects[0]["position"]==i:
            require(rejects.pop(0)["status"]=="HOLD","UNMARKED_BELIEF")
            continue
        require(all(type(item[f])==str and item[f].strip() for f in ("scope","key","value","extent")),"BELIEF_CONTENT")
        axes=expected.setdefault(item["scope"],dict(at=s.turn+1,beliefs={}))["beliefs"]
        require(item["key"] not in axes,"BELIEF_DUPLICATE")
        if "grounds" in item:
            refs=item["grounds"]
            require(type(refs)==list and set(refs)<=results-unavailable,"BELIEF_EVIDENCE")
            side="evaluation" if tx["done"] and "evaluation" in tx["output"]["published"] else st["layer"]
            audit_layers(s,st,refs,side,(prior if tx["done"] else st)["payload"])
        saved={k:item[k] for k in ("value","extent","grounds") if k in item}
        if s.seed.get("relations",0)>=4 and "previous" in item:
            previous=item["previous"]
            claims=dict(links.claims(s))
            require(type(previous)==list and previous,"MOVEMENT")
            saved["previous"]=[]
            for link in previous:
                k=link["id"]
                earlier=claims[k]
                require("scope" in earlier and 1<=earlier["turn"]<=s.turn and
                        link["why"].strip() and link["change"].strip(),"MOVEMENT_ORIGIN")
                row=dict(id=k,prior=stamp(earlier),turn=earlier["turn"],depends=link.get("depends",False),
                         why=link["why"],change=link["change"])
                require(type(row["depends"])==bool,"MOVEMENT_ROLE")
                if row["depends"]:
                    require(k not in unavailable,"MOVEMENT_SCOPE")
                    if st["layer"]=="reading" and not (tx["done"] and "evaluation" in tx["output"]["published"]):require(earlier["sides"]==["reading"],"HISTORY_LAYER")
                    elif earlier["sides"]==["reading"]:require(k in (prior if tx["done"] else st)["payload"],"HANDOFF_REQUIRED")
                saved["previous"].append(row)
        axes[item["key"]]=saved
    require(not rejects and expected==tx["beliefs"]==tx["output"]["claims"],"BELIEF_HISTORY")

def check_activity(s,reply,tx,journal,folder,starts):
    if s.seed.get("decisions"):verify_beliefs(s,reply,tx)
    prior=state(s)
    post=tx["activity"]
    output=tx["output"]
    if s.seed.get("fidelity"):
        from .reading_evidence import feedback
        expected=None
        if "draft" in reply and any(k=="DRAFT" for k,_,_ in journal):
            expected=feedback(s,post,reply["draft"])
        require(("comparison" in output)==(expected is not None)
                and stamp(output.get("comparison"))==stamp(expected),"DRAFT_DELIVERY")
    if s.seed.get("search",0)>=2:
        hints=links.scope_signs(reply["draft"],s.seed.get("fidelity")) if "draft" in reply and any(t=="DRAFT" for t,_,_ in journal) else []
        require(bool(hints)==("scope_signs" in output),"SIGN_DELIVERY")
        if hints:
            rec=output["scope_signs"]
            require(rec["kind"]=="surface only" and rec["row"]==14 and rec["candidates"]==hints,"SIGN_ROLE")
            for v in hints:
                body=reply["draft"][v["side"]]
                require(all(type(v[k])==int and v[k]>=0 for k in ("offset","start","end")) and
                        body[v["offset"]:v["end"]]==v["surface"] and
                        body.startswith(v["excerpt"],v["start"]),"SIGN_POSITION")
        for key,p in post["products"].items():
            if key in prior["products"] or p.get("mode") not in ("locate","fetch"):continue
            origins=[w["id"] for w in p["result"].get("windows",[])]
            if "saved" in p["result"]:origins.append(p["result"]["saved"]["id"])
            links.usable(post,origins)
    pending=dict(prior["debt"])
    running=set(prior["active"])
    missing=dict(prior["missing"])
    subjects=dict(prior.get("subjects",{}))
    finished=False
    delivered=set()
    fixed={}
    acquired=set()
    issued=reply.get("target",[])
    if isinstance(issued,dict):issued=[issued]
    def verify_answer(draft,closing=None):
        scene=s
        if closing is not None or "draft" not in reply:
            from .reading_evidence import draft_scene
            scene=draft_scene(s,draft)
        if s.seed.get("issues",0)>=2:verify_reading_sources(scene,draft,closing)
        check=dict(post,unit=prior["unit"])
        if tx["done"] and s.seed.get("search",0)>=2:check["payload"]=prior["payload"]
        if s.seed.get("fidelity"):
            from .reading_evidence import bind
            bind(scene,check,draft)
        require(not links.compare(s,check,draft),"UNRESOLVED_CONTRAST")
        links.usable(post,draft.get("grounds",[]))
        payload=(prior if tx["done"] else post)["payload"]
        if s.seed.get("issues") and "by_side" in draft:
            parts=draft["by_side"]
            require(parts["evaluation"] and set(parts["evaluation"]+parts["reading"])==links.dependencies(draft),"PART_BASIS")
            for side in ("reading","evaluation"):
                audit_layers(s,post,[k for k in parts[side] if k in draft.get("grounds",[])],side,payload)
        else:audit_layers(s,post,draft.get("grounds",[]),"evaluation" if "evaluation" in draft else "reading",payload)
        if s.seed.get("relations"):links.check_reliance(s,dict(post,payload=prior["payload"] if tx["done"] else post["payload"]),draft)
        for code,change in post.get("amendments",{}).items():
            if change["unit"]!=prior["unit"]:continue
            output_text=draft[change["side"]]
            replacement=draft["amend"][code]
            require(sha(output_text.encode())!=change["edition"] and replacement["answer"].strip() and
                    replacement["answer"] in output_text and replacement["why"].strip() and
                    replacement["answer"]!=replacement["why"],"UNREPAIRED_OUTPUT")
        known={a["target"] for close in prior["closed"] for a in close["draft"].get("answers",[])}
        for ans in draft.get("answers",[]):
            ident=ans["target"]
            p=post["targets"][ident]
            for field in ("words","kind","scope","certainty"):require(ans[field]==p[field],"QUESTION_DRIFT")
            if "terms" in ans:require(ans["terms"]==p.get("terms",[]),"WORD_DRIFT")
            if "frame" in ans:require(ans["frame"]==p.get("frame",{}),"FRAME_DRIFT")
            require(ans["judgment"].strip() and any(ans["judgment"] in draft.get(side,"") for side in ["evaluation","reading"]),"NO_ANSWER")
            known.add(ident)
        require(not any(k not in known and not p.get("local") for k,p in post["targets"].items()),"NO_ANSWER")
        for ref in draft.get("grounds",[]):require(ref in s.entries or ref in post["products"],"DRAFT_ORIGIN")
    if post["draft"]:verify_answer(post["draft"])
    repairs=prior.get("amendments",{}).copy()
    expected_repairs={}
    resolved=prior.get("resolved_seats",{}).copy()
    if s.seed.get("inquiry"):
        for key,task in prior["active"].items():
            current=post["active"].get(key,post["past"].get(key))
            require(current and all(current.get(name)==task.get(name)
                    for name in ("sign","args","reread","scope","started","owner","row","law")),"CHANGED_TASK")
    for field in ("products","targets","questions","past"):
        require(all(post[field].get(k)==v for k,v in prior[field].items()),"OVERWRITE")
    for k,v,_ in journal:
        if k=="FIX":
            p=v["target"]
            order=len(fixed)
            target=issued[order]
            require(v["id"]==("P"+str(s.turn+1)+("."+str(order+1) if order else "")) and p==dict(target,anchors=p["anchors"]),"FIX_CHANGED")
            if not p.get("local") and (s.seed.get("provenance") or "request_turn" in p or "offset" in p):
                require(len(p["anchors"])==1,"P_ANCHORS")
                verify_instruction(s,dict(request=p["words"],**{k:p[k] for k in ("request_turn","offset") if k in p}),p["anchors"][0])
            elif not p.get("local"):
                choices=[s.seed["request"]]+[h["instruction"] for h in s.history if h.get("instruction")]
                origin=next(txt for txt in reversed(choices) if p["words"] in txt)
                require(origin.count(p["words"])==1 and p["anchors"]==[dict(kind="instruction",text=p["words"],edition=sha(origin.encode()))],"P_ORIGIN")
            else:
                require(any(p["words"] in ref.get("text","") for ref in p["anchors"]),"LOCAL_ORIGIN")
                for ref in p["anchors"]:
                    if "source" in ref:bind({ref["source"]:s.docs[ref["source"]]["body"]},ref)
            require(all(token in p["words"] for token in p.get("terms",[])),"WORD_ORIGIN")
            fixed[v["id"]]=p
        if k=="DRAFT":
            bound=output["published"] if tx["done"] else post["draft"]
            require(v["body"]==stamp(reply["draft"]) and bound==reply["draft"] and
                    v["unit"]==prior["unit"],"DRAFT_BINDING")
        if k in ("REGISTER","DECIDE"):
            key=v["id"]
            cmd=reply["work"][int(key.split(".")[1])-1]
            sign=s.pending[v["key"]]
            links.guard(cmd)
            r=sign["row"]
            ref=s.index.row(r)
            data=(folder/key/"authority.json").read_bytes()
            require(stamp(sign)==v["sign"] and v["row"]==r and sha(data)==v["procedure"] and
                    parse(data)==ref and cmd["operation"]==v["op"] and cmd["candidate"]==v["key"] and
                    cmd["need"]=="yes" and v["op"] in ref["actions"],"WRONG_AUTHORITY")
            require((k=="DECIDE")==bool(v["op"]=="probe" and cmd["args"].get("literal")),"NO_START_REGISTERED")
            if v["op"]=="read":running.add(key)
            if s.seed.get("fidelity",0)>=4 and v["op"]=="read":
                task=post["active"][key]
                prior_key=cmd["args"].get("resume")
                require(task["sign"]==sign and task["scope"]==sign["scope"] and task["args"]==cmd["args"]
                        and task["after"]==prior_key,"READ_SUBJECT")
                if prior_key:
                    require(prior["past"][prior_key]["row"]==r and cmd["args"]["new_sign"].strip(),"RESTART_SCOPE")
            if s.seed.get("inquiry") and r==39 and v["op"]=="read":
                task=post["active"][key]
                require(task["args"]==cmd["args"] and ("reread" in task)==("reread" in cmd["args"]),"UPDATE_INPUT")
                if "reread" in task:
                    from .effect_review import audit_reread
                    audit_reread(s,prior,task)
            require(r!=53 or v["phase"]=="full","E9_DIRECT")
        if k=="PERFORM":
            key=v["id"]
            p=post["products"][key]
            require(v["start"] in prior["active"] and stamp(p)==v["result"] and
                    p["interpretation"]==reply["perform"][int(key.split(".")[1])-1] and
                    p["interpretation"]["id"]==v["start"],"FABRICATED_WORK")
            task=prior["active"][v["start"]]
            require(p["row"]==task["row"] and p["phase"]==task["phase"],"PROMOTION")
            for q in p["basis"]:
                if "source" in q:bind({q["source"]:s.docs[q["source"]]["body"]},q)
            if task["row"]==9 and p["interpretation"]["stop"]=="resolved":
                require("sequence" in p and p["phase"]=="full","MISSING_FULL_SEQUENCE")
            if "sequence" in p:
                doc=task["sign"]["origin"].get("source") or task["args"].get("doc") or p["interpretation"]["sequence"][0]["doc"]
                meta=s.docs[doc]
                body=meta["body"]
                raw=body.encode()
                end=0
                previous=[]
                for number,earlier in enumerate(s.history,1):
                    page=earlier.get("progress",{}).get(doc)
                    if not page:continue
                    edge=page["end"]
                    require(page["begin"]==end<edge<=len(raw) and page["turn"]==number and page["delta"].strip() and
                            page["edition"]==sha(raw) and page["sha256"]==sha(raw[end:edge]),"PASSAGE_BYTES")
                    previous.append({k:page[k] for k in ("begin","end","turn","delta","sha256","edition")})
                    previous[-1]["source"]=doc
                    end=edge
                require(previous==p.get("passages",[]),"PASSAGE_HISTORY")
                if "page_bytes" in meta:
                    require(doc in s.visible and library.view(s)[doc]["window"]==[end,len(raw)],"PASSAGE_TIME")
                rest=raw[end:].decode()
                require(len(p["sequence"])==len(p["interpretation"]["sequence"]),"MISSING_STEP")
                for step,claim in zip(p["sequence"],p["interpretation"]["sequence"]):
                    require(step["delta"]==claim["delta"] and step["delta"].strip(),"FALSE_DELTA")
                for step in p["sequence"]:
                    span=step["span"]
                    require(span["source"]==doc and end<=span["begin"] and not body.encode()[end:span["begin"]].strip(),"SKIP")
                    bind({doc:body},span)
                    end=span["end"]
                require(p["through"]==end and not raw[end:].strip(),"TRUNCATED")
                require("".join("".join(z["span"]["text"].split()) for z in p["sequence"])=="".join(rest.split()),"OMISSION")
        if k in ("FETCHED","EXTERNALIZED"):
            key=v["id"]
            item=post["products"][key]
            result=item["result"]
            require(stamp(result)==v["result"],"WRONG_ACQUISITION")
            cmd=reply["work"][int(key.split(".")[1])-1]
            if k=="FETCHED":
                ref=result["quote"]
                doc=s.docs[cmd["args"]["doc"]]
                permit=doc["permit"]
                require(ref["source"]==cmd["args"]["doc"] and ref["edition"]==permit["sha256"]
                        and result["via"]==permit["via"] and result["origin"]==doc["origin"]
                        and result["medium"]==doc["channel"] and result["manifest"]==permit["manifest"],"CHAIN")
                alias="@"+key
                acquired.add(alias)
                added=tx["additional"][alias]
                require(alias==result["archive"] and alias not in s.docs and added["acquired_from"]==key and
                        added["visibility"]=="archive" and added["body"]==ref["text"] and
                        added["edition"]==sha(ref["text"].encode()) and added["original"]=={k:v for k,v in ref.items()if k!="text"}
                        and added["origin"]==result["origin"] and added["channel"]==result["medium"],"FALSE_DEPOSIT")
                raw=(folder/key/"excerpt.bin").read_bytes()
                require(raw==ref["text"].encode() and len(raw)==ref["end"]-ref["begin"],"EXTERNAL_BYTES")
                if "begin" in cmd["args"]:require((ref["begin"],ref["end"])==(cmd["args"]["begin"],cmd["args"]["stop"]),"RANGE")
                # Check the deposited copy in isolation. A subsequent edition cannot rewrite this event.
                full=(folder/key/"acquired.bin").read_bytes()
                require(sha(full)==ref["edition"] and full[ref["begin"]:ref["end"]]==raw,"REACQUIRE")
                if s.seed.get("witness"):
                    require(result["third_party"]==permit["third_party"] and result["qualification"]==
                            "provenance as declared; only the accessed bytes were checked","FETCH_ROUTE")
                    if "around" in cmd["args"] or "saved" in cmd["args"]:
                        audit_window(s,cmd["args"],result,full,ref,raw)
                    else:
                        audit_fetch(cmd["args"],full,ref,raw)
                        require(result["receipt"]=="operator file" and not {"saved","anchor"}&result.keys(),"FETCH_KIND")
                elif "line" in cmd["args"]:
                    lines=full.splitlines(True)
                    lo,hi=cmd["args"]["line"],cmd["args"].get("end",cmd["args"]["line"])
                    selection=b"".join(lines[lo-1:hi]).rstrip(b"\r\n")
                    if "excerpt" in cmd["args"]:
                        require(selection.count(raw)==1 and raw==cmd["args"]["excerpt"].encode(),"EXCERPT")
                    else:require(selection==raw,"DIFFERENT_SLICE")
            else:
                require(parse((folder/key/"sealed.json").read_bytes())==result and result["weight"]==0 and
                        result["challenge"]==stamp(result["packet"]) and result["packet"]["origin"]==s.head,"SEAT_PIN")
                from .reading_ops import source
                from .reading import x
                packet=result["packet"]
                args=cmd["args"]
                require(packet["id"]==key and packet["task"]==s.pending[cmd["candidate"]]["question"] and
                        packet["proposition"]==args["proposition"] and packet["test"]==args["different_position"]
                        and len(packet["material"])==len(args["refs"])>0,"ALTERED_POSITION")
                for spec,material in zip(args["refs"],packet["material"]):
                    if "doc" in spec:
                        require(source(library.view(s),spec)==material,"PEER_MATERIAL")
                        continue
                    t=spec.get("turn",0)
                    require(type(t)==int and 0<=t<=s.turn,"WRONG_DRAFT_TIME")
                    if "request" in spec:
                        val=s.history[t-1]["instruction"] if t else s.seed["request"]
                        kind="instruction";snippet=spec["request"]
                    else:
                        require(t>0 and spec["draft"] in ("reading","evaluation"),"INVALID_SIDE")
                        raw=(s.root/f"t{t:07d}"/"response.json").read_bytes()
                        require(sha(raw)==s.history[t-1]["files"]["response.json"],"DRAFT_VERSION")
                        val=x.one_reply(raw)["draft"][spec["draft"]]
                        kind="draft/"+spec["draft"];snippet=spec["excerpt"]
                    x0=material["begin"];x1=material["end"]
                    require(type(x0)==type(x1)==int and 0<=x0<x1<=len(val.encode()) and
                            val.encode()[x0:x1]==snippet.encode() and
                            len(val.encode()[:x0].decode())==spec.get("offset",val.find(snippet)) and
                            material==dict(kind=kind,turn=t,edition=sha(val.encode()),text=snippet,begin=x0,end=x1,evidence=False),
                            "SUBSTITUTED_PEER_TEXT")
        if k=="PEER_CHECK":
            require(v["id"] not in resolved and v==post["resolved_seats"][v["id"]] and v["weight"]==0,"REVIEW_ORIGIN")
            resolved[v["id"]]=v
            if "unavailable" in v:
                require(v["id"] not in library.outstanding(s,prior) and not v["observations"] and
                        prior["products"][v["id"]]["mode"]=="externalize" and
                        dict(id=v["id"],unavailable=v["unavailable"]) in reply["peer_check"] and
                        any(z.get("id")==v["id"] and z["reason"]==v["unavailable"] for z in post["limits"]),"FALSE_UNAVAILABLE")
            else:
                peer=library.outstanding(s,prior)[v["id"]]
                require(v["peer"]==stamp(peer) and len(v["observations"])==len(peer["observations"]),"REVIEW_ORIGIN")
                raw=next(o for o in reply["peer_check"] if o["id"]==v["id"])
                for pos,note in enumerate(v["observations"]):
                    require(note["candidate"]==peer["observations"][pos]["candidate"] and note["response"]==raw["responses"][pos],"UNREVIEWED_PEER")
            from .reading_ops import source,project
            for number,row in enumerate(v["observations"]):
                res=row["response"]
                require(res["index"]==number and res["why"].strip() and res["status"] in
                        ("supported","rejected","unresolved","irrelevant"),"PEER_DECISION")
                if res["status"] in ("supported","rejected"):require(row["sources"],"NO_SOURCE_REVIEW")
                refs=res.get("refs",[])
                require(len(refs)==len(row["sources"]),"PEER_SOURCE_COUNT")
                if "repair" in res:
                    j=res["repair"]
                    require(type(j)==int and res["scope"]=="wording" and res["status"]=="supported" and
                            any(q.get("statement")==j for q in refs),"REPAIR_UNBOUND")
                    m=prior["products"][v["id"]]["result"]["packet"]["material"][j]
                    require(m["kind"].startswith("draft/"),"REPAIR_INSTRUCTION")
                    expected_repairs[v["id"]+"/"+str(number)]=dict(unit=prior["unit"],side=m["kind"][6:],
                        edition=m["edition"],original=m["text"],reason=res["why"])
                if res.get("scope")=="wording":
                    kinds={q["kind"].split("/")[0] for q in row["sources"]}
                    require(kinds=={"instruction","draft"},"NO_COMPARISON")
                for spec,ref in zip(refs,row["sources"]):
                    if "statement" in spec:
                        n=spec["statement"]
                        require(type(n)==int and n>=0 and res.get("scope")=="wording","STATEMENT_ONLY")
                        m=prior["products"][v["id"]]["result"]["packet"]["material"][n]
                        require(m.get("evidence") is False and spec["excerpt"].strip() and spec["excerpt"] in m["text"]
                                and ref==dict(statement=n,receipt=stamp(m),kind=m["kind"],excerpt=spec["excerpt"]),"PEER_STATEMENT_PIN")
                        continue
                    key=spec.get("result")
                    if post["layer"]=="evaluation":
                        require(key in post["payload"],"PEER_BYPASS_I1")
                    if key is None:
                        require(source(library.view(s),spec)==ref,"PEER_ORIGINAL")
                    elif key in s.entries:
                        act=project(s.entries[key])
                        require(act["op"]=="return" and any(t["state"]=="RETURNED" for t in act["result"]["ranges"])
                                and ref==dict(result=key,receipt=act["receipt"]),"PEER_RETURN")
                    else:
                        obs=prior["products"][key]
                        require((obs.get("mode")=="fetch" or (obs.get("mode")=="locate" and obs["result"]["hits"]))
                                and ref==dict(result=key,receipt=stamp(obs)),"PEER_RECHECK_PIN")
        if k=="PASSAGE":
            key=v["doc"]
            cur=library.view(s)[key]
            a,b=cur["window"]
            require(v["begin"]==a and v["end"]==b and b>a and v["edition"]==cur["edition"] and
                    sha(cur["body"].encode()[a:b])==v["sha256"] and v==dict(tx["progress"][key],doc=key)
                    and any(z["doc"]==key and z["through"]==b and z["delta"]==v["delta"] and z.get("pending",[])==v["pending"]
                            and v["turn"]==s.turn+1 for z in reply["advance"]),"SERIAL_TIME")
        if k=="IMPACT":
            require(v["change"] in reply["changes"] and links.impact(s,prior,v["change"])==v["impact"],"IMPACT")
            require(all(z in post.get("stale",{}) or z in {o["id"]for o in reply.get("reconsider",[])} for z in v["impact"]["paths"]),"LOST_DEPENDENT")
        if k=="LOCATED":
            key=v["id"]
            p=post["products"][key]["result"]
            require(stamp(p)==v["result"],"WRONG_MATCHES")
            args=reply["work"][int(key.split(".")[1])-1]["args"]
            require(type(p["needle"]) is str and p["needle"],"EMPTY_SEARCH")
            require(p["needle"]==args["needle"] and p["scope"]==args.get("docs",[]),"SEARCH_TARGET")
            if "resource" in args and s.seed.get("witness"):
                require(post["products"][key]["row"] in (21,23,24) and post["products"][key]["mode"]=="locate","SOURCE_ROW")
                audit_search(s,args,p,(folder/key/"acquired.bin").read_bytes())
                continue
            if s.seed.get("search"):require(not {"extent","saved","anchor","next_byte"}&p.keys(),"FALSE_COVERAGE")
            if s.seed.get("search",0)>=2:require(not {"saved","around","after","from_byte","limit"}&args.keys(),"RESOURCE_ONLY")
            received=s.seed.get("fidelity",0)>=2 and "received" in args
            if received:
                require(args["received"] is True and "within" not in args,"RECEIVED_SELECTOR")
            if "within" in args:
                from .reading_ops import project
                require(len(p["windows"])==len(args["within"])>0 and not p["scope"],"SEARCH_RANGE_COUNT")
                expected=[]
                parts=[]
                for m,w in zip(args["within"],p["windows"]):
                    ident=m["result"]
                    if ident in s.entries:
                        previous=project(s.entries[ident])
                        if s.seed.get("fidelity",0)>=5 and {"observation","citation"} & m.keys():
                            from .effect_review import audit_receipt
                            records=audit_receipt(s,previous,m,w)
                        else:
                            require(previous["op"]=="return","NON_TEXT_RETURN")
                            records=[i for i in previous["result"]["ranges"] if i["state"]=="RETURNED" and
                                     m.get("range",i["id"])==i["id"]]
                    else:
                        parent=prior["products"][ident]
                        require(parent.get("mode") in ("locate","fetch"),"NO_RETURN")
                        records=[parent["result"]["quote"]] if parent["mode"]=="fetch" else parent["result"]["hits"]
                    buffers=[]
                    for source in records:
                        if "from_doc" in m and source["source"]!=m["from_doc"]:continue
                        frag=m.get("fragment",source["text"])
                        pos=source["text"].find(frag)
                        while pos>=0 and frag:
                            start=source["begin"]+len(source["text"][:pos].encode())
                            if start==m.get("at_byte",start):
                                cut=dict(source=source["source"],edition=source["edition"],text=frag,
                                         begin=start,end=start+len(frag.encode()))
                                buffers.append(cut if {"fragment","range","at_byte"}&m.keys() else source)
                            pos=source["text"].find(frag,pos+1)
                    require(len(buffers)==1,"RECEIPT_AMBIGUOUS")
                    doc=buffers[0]
                    parts.append(doc)
                    expected_window=dict(id=ident,sha=stamp(doc),begin=doc["begin"],end=doc["end"],
                                         edition=doc["edition"],doc=doc["source"])
                    if s.seed.get("fidelity",0)>=5 and {"observation","citation"} & m.keys():
                        require(ident in s.entries,"OWNER_RECORD")
                        expected_window["selection"]=w["selection"]  # independently checked by audit_receipt
                    require(stamp(w)==stamp(expected_window),"SEARCH_SUBSTITUTION")
                    pos=doc["text"].find(p["needle"])
                    while pos>=0:
                        begin=doc["begin"]+len(doc["text"][:pos].encode())
                        expected.append(dict(source=doc["source"],edition=doc["edition"],begin=begin,
                                             end=begin+len(p["needle"].encode()),text=p["needle"]))
                        pos=doc["text"].find(p["needle"],pos+1)
                if args.get("join") is True:
                    require(len(parts)>1 and "docs" not in args,"AUDIT_JOIN_COUNT")
                    origin=parts[0]
                    a=origin["begin"]
                    limit=a
                    for rec in parts:
                        require(rec["source"]==origin["source"] and rec["edition"]==origin["edition"]
                                and rec["begin"]==limit and rec["end"]-limit==len(rec["text"].encode()),"AUDIT_JOIN_SOURCE")
                        limit=rec["end"]
                    value="".join(rec["text"] for rec in parts)
                    require(p.get("joined")==dict(begin=a,end=limit,sha256=sha(value.encode()))
                            and p["claim"]=="指定した返却済み連続区間の完全一致。未取得部分、出典同定や歴史的支持は含まない。","AUDIT_JOIN_RANGE")
                    expected=[]
                    pos=value.find(p["needle"])
                    while pos>=0:
                        expected.append(dict(source=origin["source"],edition=origin["edition"],
                            begin=a+len(value[:pos].encode()),end=a+len(value[:pos+len(p["needle"])].encode()),text=p["needle"]))
                        pos=value.find(p["needle"],pos+1)
                else:require("joined" not in p and args.get("join",False) is False,"AUDIT_JOIN_UNREQUESTED")
                require(p["hits"]==expected,"SEARCH_RETURN")
                continue
            require("windows" not in p and "joined" not in p and args.get("join",False) is False,"UNASKED_SOURCE")
            check=[]
            areas=[]
            for doc in p["scope"]:
                meta=s.docs[doc]
                require(meta["visibility"]=="current","ARCHIVE_LEAK")
                lo,hi=library.view(s)[doc].get("window",[0,len(meta["body"].encode())])
                if received:
                    require("page_bytes" in meta,"SERIAL_ONLY")
                    # Rebuild the interval from the original accepted exposures.
                    stop=0
                    for previous_turn in s.history:
                        if previous_turn["kind"]=="TURN" and doc in previous_turn["exposure"]:
                            version,left,right=previous_turn["exposure"][doc]
                            require(version==meta["edition"] and 0<=left<=stop and
                                    left<=right<=len(meta["body"].encode()),"SEARCH_EXPOSURE")
                            stop=max(stop,right)
                    require(lo<=stop,"SEARCH_GAP")
                    lo,hi=0,max(hi if doc in s.visible else 0,stop)
                b=meta["body"].encode()[lo:hi].decode()
                if s.seed.get("navigation"):
                    seen=any(t.get("exposure",{}).get(doc)==[meta["edition"],lo,hi] and
                             (not s.seed.get("horizon") or t["kind"]=="TURN") for t in s.history)
                    require((doc in s.visible or seen or received) and len(b.encode())>0,"HIDDEN_SEARCH")
                    areas.append(dict(source=doc,edition=sha(meta["body"].encode()),begin=lo,end=lo+len(b.encode()),
                        total=len(meta["body"].encode()),sha256=sha(b.encode())))
                at=b.find(p["needle"])
                while at>=0:
                    check.append((doc,lo+len(b[:at].encode())))
                    at=b.find(p["needle"],at+1)
            if s.seed.get("navigation"):
                require(p.get("coverage")==areas and areas and p["claim"]==("指定した逐次資料の既受領部分と現在の表示を連結した範囲での逐字一致。語の切れ目・意味・未読部は含めない。" if received else "各表示区間内の完全一致のみ。未読部分、窓をまたぐ一致、先行例の有無は別。"),"SEARCH_COVERAGE")
            require(check==[(x["source"],x["begin"]) for x in p["hits"]],"HIT_LOSS")
            for q in p["hits"]:
                require(q["text"]==p["needle"],"HIT_CHANGED")
                bind({q["source"]:s.docs[q["source"]]["body"]},q)
        if k=="STOP":running.remove(v["id"])
        if k=="DISPATCH":
            key=v["id"]
            require(key not in delivered and key not in pending,"DUPLICATE_DELIVERY")
            rec=dict(v)
            del rec["id"]
            r=rec["row"]
            law=s.index.row(r)["rule"]
            require(law["section"]==rec["owner"] and law["sha256"]==rec["law"] and
                    ("\n固有監査\n" in law["text"])==(rec["destination"]=="固有監査"),"MISROUTED")
            if r>=46:require(rec["via"]=="E16-B","EVAL_ROUTE")
            if 17<=r<=39:require(rec["via"]=="R20-B","READ_ROUTE")
            if r==40:
                require(rec["via"]==starts[key]["route"]["via"] and rec["owner"]=="R19" and
                        rec["destination"]=="固有監査","PEER_ROUTE")
            if key in post["products"]:match=post["products"][key]["result"]
            elif key in tx["entries"]:match=next(vv for vv in output["results"] if vv["id"]==key)
            else:match=next(vv for vv in output["outcomes"] if vv.get("id")==key and vv["status"]=="UNCONFIRMED")
            require(rec["result"]==stamp(match),"DEBT_BINDING")
            pending[key]=rec
            delivered.add(key)
        if k=="REVIEWED":
            key=v["id"]
            require(v["route"]==prior["debt"][key]==pending.pop(key) and v["reader"] in reply["review"],"AUDIT_ACK")
        if k=="QUESTION_ONCE":
            side=v["side"]
            require(side in prior["draft"] and side not in missing and v["candidates"]==reply["missing"][side],"REPEATED")
            if s.seed.get("decisions"):
                available=dict(tx["pending"])
                if s.seed.get("decisions",0)>=2:
                    for choice in reply.get("work",[]):
                        key=choice.get("candidate")
                        if type(key)==str and key in s.pending:available[key]=s.pending[key]
                previous={}
                if s.seed.get("decisions",0)>=3 and v["candidates"]:
                    for turn,past in enumerate(s.history,1):
                        if past["kind"]!="TURN" or past["done"] or past["activity"]["unit"]!=prior["unit"]:continue
                        for a in past["attempts"]:
                            old_key=a["candidate"]
                            if old_key not in v["candidates"]:continue
                            original=s.history[turn-2]["pending"][old_key]
                            require(a["sign"]==stamp(original),"AUDIT_PRIOR_SIGN")
                            available[old_key]=original
                            previous.setdefault(old_key,[]).append(dict(id=a["id"],turn=turn,status=a["status"],receipt=stamp(a)))
                subjects[side]=dict(turn=s.turn+1,draft=stamp(prior["draft"]),side=stamp(prior["draft"][side]),
                                    signs={key:stamp(available[key]) for key in v["candidates"]})
                if previous:subjects[side]["prior_attempts"]=previous
                require(subjects[side]==v["subject"] and v["unit"]==prior["unit"],"QUESTION_SUBJECT")
            missing[side]=v["candidates"]
        if k=="CLOSURE":
            require(not pending and not finished and output["published"]==v["draft"]==prior["draft"]
                    and v==post["closed"][-1] and missing==v["missing"] and v["cross"]==reply["cross"],"CLOSURE")
            for side in set(v["draft"])&{"reading","evaluation"}:
                require(side in missing and v["cross"][side].strip(),"INCOMPLETE_AUDIT")
            if s.seed.get("decisions"):
                require(not tx["pending"] and v["subjects"]==subjects and reply.get("finish")
                        and not links.outstanding(post,v["draft"]),"INCOMPLETE_DECISION")
            verify_answer(v["draft"],v)
            finished=True
    require({v["doc"]for k,v,_ in journal if k=="PASSAGE"}==set(tx.get("progress",{})),"PROGRESS")
    if s.seed.get("decisions"):
        require(post.get("subjects",{})==({} if finished else subjects) and
                post["missing"]==({} if finished else missing),"SUBJECT_HISTORY")
    require(acquired==set(tx["additional"]),"UNAUTHORIZED_SOURCE")
    expected={k:v for k,v in post["products"].items() if k not in prior["products"] or k in reply.get("retrieve",[])}
    require(output["products"]==expected,"MISSING_DELIVERY")
    transition(s,prior,post,reply,journal,output["outcomes"])
    actual_repairs=[v for k,v,_ in journal if k=="REPAIR_REQUIRED"]
    require(len(expected_repairs)==len(actual_repairs) and {z["key"]:z["change"] for z in actual_repairs}==expected_repairs
            and post.get("amendments",{})=={**repairs,**expected_repairs},"REPAIR_LOG")
    require(resolved==post.get("resolved_seats",{}),"PEER_HISTORY")
    check_steps(s,prior,post,reply,journal,output["results"])
    for key,when in prior.get("stale",{}).items():
        if key not in post.get("stale",{}):
            rec=next(v for k,v,h in journal if k=="RECONSIDER" and v["id"]==key)
            require(rec in reply.get("reconsider",[]) and rec["decision"] in ("suspend","revise","retain"),"FALSE_RELEASE")
            if not s.seed.get("relations") and rec["decision"]!="suspend":links.bridge(s,prior,key,rec)
    if s.seed.get("relations"):
        published=[v for k,v,_ in journal if k=="CLOSURE"]
        require(post["closed"]==prior["closed"]+published,"CLOSURE_HISTORY")
        accepted=[reply["draft"] for k,v,_ in journal if k=="DRAFT"]
        if post["draft"]:
            require(accepted==[post["draft"]] or (not accepted and "draft" not in reply and
                    post["draft"]==prior["draft"]),"MISSING_DRAFT_EVENT")
    require(post["targets"]=={**prior["targets"],**fixed},"TARGET_HISTORY")
    require(post["unit"]==prior["unit"]+int(finished) and tx["done"]==finished and
            pending==post["debt"] and running==set(post["active"]),"DEBT_OR_ACTIVITY")
    for key,v in starts.items():
        require(v["phase"]=="necessity" or v["op"]=="read" or key in delivered,"NO_DESTINATION")
    for key in post["products"].keys()-prior["products"].keys():
        require(key in delivered and output["products"][key]==post["products"][key],"UNDELIVERED")
