"""R2. Operator-selected source capabilities, bounded serial pages and R19 packets."""
from pathlib import Path
from .material_contract import require
from .source_loader import sha
from .text_evidence import stamp,quote
from .reading_ops import text,source
import json

def serial(body,page_bytes=12000,origin="serial",channel="source"):
    from .reading import document
    require(type(page_bytes)==int and page_bytes>=4,"UTF8_PAGE")
    return dict(document(body,"current",origin,channel),page_bytes=page_bytes)

def resource(manifest):
    from .reading import document
    p=Path(manifest).resolve(strict=True)
    spec=json.loads(p.read_bytes())
    require(type(spec)==dict and all(type(spec.get(k))==str and spec[k].strip()
        for k in ("file","origin","medium","sha256")),"RESOURCE_OBJECT file,origin,medium,sha256")
    path=(p.parent/spec["file"]).resolve(strict=True)
    require(path.is_file() and not str(path).startswith(chr(92)*2),"LOCAL_SOURCE_ONLY")
    require(len(spec["sha256"])==64 and all(c in "0123456789abcdef" for c in spec["sha256"]),"PIN")
    return dict(document("外部資料","archive",spec["origin"],spec["medium"]),
        permit=dict(path=str(path),sha256=spec["sha256"],via=[text(v) for v in spec.get("via",[])],
        third_party=spec.get("third_party","unknown"),manifest=sha(p.read_bytes())))

def acquired(s,key):
    permit=s.docs[key]["permit"]
    path=Path(permit["path"])
    require(path.resolve(strict=True)==path and path.is_file(),"RESOURCE_CHANGED")
    require(path.stat().st_size<=64000000,"RESOURCE_FILE_LIMIT")
    raw=path.read_bytes()
    require(sha(raw)==permit["sha256"],"EXTERNAL_EDITION")
    return raw

def saved_copy(s,ident,key):
    """Reopen only a committed acquisition for this permit, never a reader path."""
    import re
    from .reading_protocol import state
    from .reading_links import usable
    require(s.seed.get("search") and type(ident)==str and re.fullmatch(r"r[1-9][0-9]*\.[1-9][0-9]*",ident),"SAVED_ID")
    st=state(s)
    usable(st,[ident])
    entry=st["products"][ident]
    result=entry["result"]
    if entry.get("mode")=="fetch":
        doc=result["quote"]["source"]
    else:
        require(entry.get("mode")=="locate" and "next_byte" in result,"SAVED_KIND")
        doc=result["coverage"][0]["source"]
    require(doc==key,"SAVED_DOCUMENT")
    turn=int(ident[1:].split(".")[0])
    folder=s.root/f"t{turn:07d}"/ident
    f=folder/"acquired.bin"
    require(f.resolve(strict=True)==f and f.is_file() and f.stat().st_size<=64000000,"SAVED_FILE")
    raw=f.read_bytes()
    permit=s.docs[key]["permit"]
    require(sha(raw)==permit["sha256"],"SAVED_EDITION")
    return raw,result,dict(id=ident,record=stamp(result),manifest=permit["manifest"],edition=permit["sha256"])


def around_lines(raw,prior,spec,*,characters=False):
    import re
    bounded=characters and type(spec)==dict and "chars" in spec
    allowed={"result","hit","chars"} if bounded else {"result","hit","before","after"}
    require(type(spec)==dict and set(spec)<=allowed,"CONTEXT_SELECTION")
    before=spec.get("before",0)
    after=spec.get("after",0)
    index=spec.get("hit",0)
    require(all(type(n)==int and n>=0 for n in [index,before,after]),"CONTEXT_RANGE")
    choices=[prior["quote"]] if "quote" in prior else prior["hits"]
    require(index<len(choices) and ("hit" in spec or len(choices)==1),"CONTEXT_HIT")
    hit=choices[index]
    # A CRLF pair is one terminator. Include all lines touched by the occurrence.
    start=hit["begin"]
    stop=hit["end"]
    require(0<=start<stop<=len(raw) and raw[start:stop]==hit["text"].encode(),"CONTEXT_ANCHOR")
    lines=re.compile(rb"\r\n?|\n")
    if bounded:
        width=spec["chars"]
        require(type(width)==int and width>=0,"CONTEXT_CHARS")
        width=min(width,24000)
        # Decode at most width codepoints on each side, respecting UTF-8 boundaries.
        left=raw[max(0,start-width*4):start].decode("utf8","ignore")
        right=raw[stop:stop+width*4].decode("utf8","ignore")
        left=left[-width:] if width else ""
        return start-len(left.encode()),stop+len(right[:width].encode()),hit
    first=1+sum(1 for m in lines.finditer(raw,0,start+1) if m.end()<=start)
    target=max(1,first-before)
    begin=0
    end=len(raw)
    for n,m in enumerate(lines.finditer(raw),1):
        if n==target-1:begin=m.end()
        if m.end()>=stop:
            if not after:
                end=m.end()
                break
            after-=1
    return begin,end,hit


def search_extent(result):
    """All positions are UTF-8 byte offsets. Count overlapping spellings."""
    if "extent" in result:return result["extent"]
    windows=result.get("windows",[])
    if windows and (len(windows)==1 or result.get("joined")):
        return dict(doc=windows[0]["doc"],edition=windows[0]["edition"],needle=result["needle"],
            begin=windows[0]["begin"],end=windows[-1]["end"],total=None,count=len(result["hits"]),complete=False)
    if len(result.get("coverage",[]))!=1 or "next_byte" in result:return None
    a=result["coverage"][0]
    return dict(doc=a["source"],edition=a["edition"],needle=result["needle"],begin=a["begin"],
                end=a["end"],total=a["total"],count=len(result["hits"]),
                complete=a["begin"]==0 and a["end"]==a["total"])


def bind_literal(s,product,spec):
    require(s.seed.get("search") and product.get("mode")=="locate","NEED_SEARCH_RECORD")
    proof=search_extent(product["result"])
    require(proof and type(spec)==dict,"LITERAL_SCOPE")
    fields=["doc","needle","count"]
    if s.seed["search"]>=2 and {"begin","end"}&spec.keys():
        # Only a contiguous returned text, not a page of possible starting positions.
        require("next_byte" not in product["result"] and proof["begin"]<proof["end"],"LITERAL_WINDOW")
        fields.extend(["begin","end"])
        if s.seed.get("fidelity"):
            a,b=spec.get("begin"),spec.get("end")
            require(type(a)==type(b)==int and proof["begin"]<=a<b<=proof["end"],"LITERAL_WINDOW")
            if (a,b)!=(proof["begin"],proof["end"]):
                doc=s.docs[proof["doc"]]
                if "permit" in doc:
                    require(product["result"].get("windows"),"LITERAL_WINDOW")
                    raw,_,record=saved_copy(s,product["result"]["windows"][0]["id"],proof["doc"])
                    require(record["edition"]==proof["edition"],"LITERAL_EDITION")
                else:
                    require(doc["edition"]==proof["edition"],"LITERAL_EDITION")
                    raw=doc["body"].encode()
                require(b<=len(raw) and all(i==len(raw) or raw[i]&192!=128 for i in (a,b)),"LITERAL_BOUNDARY")
                # Keep only complete occurrences. A cut does not turn an incomplete
                # return into a census, or prove anything about excluded material.
                hits=product["result"]["hits"]
                proof=dict(proof,begin=a,end=b,count=sum(a<=v["begin"] and v["end"]<=b for v in hits),
                           complete=False)
    else:require(proof["complete"],"LITERAL_SCOPE")
    require(stamp(spec)==stamp({k:proof[k] for k in fields}),"LITERAL_SCOPE")
    return proof


def search_page(s,spec):
    from .reading_protocol import state
    from copy import copy
    through=spec.get("through",s.turn)
    require(s.seed.get("search") and set(spec)<={"search","through","offset","count"} and
            type(through)==int and 0<=through<=s.turn,"SEARCH_TIME")
    view=copy(s)
    view.history=s.history[:through]
    view.turn=through
    if s.seed.get("lineage"):view=position_view(s,through)
    st=state(view)
    key=spec["search"]
    items=[]
    for k,p in st["products"].items():
        if p.get("mode") not in ("fetch","locate") or not (key is True or key==k):continue
        r=p["result"]
        rec=dict(id=k,mode=p["mode"],scope=p["scope"],record=stamp(r),side=p["side"],
                 stale=st.get("stale",{}).get(k),superseded=k in st.get("superseded",{}))
        if p["mode"]=="fetch":
            rec.update({f:r["quote"][f] for f in ("source","edition","begin","end")})
        else:
            rec.update(needle=r["needle"],matches=len(r["hits"]),extent=search_extent(r))
            if "next_byte" in r:rec["next_byte"]=r["next_byte"]
        if "saved" in r:rec["saved"]=r["saved"]
        if key is not True:rec["result"]=r
        items.append(rec)
    require(key is True or items,"NO_SEARCH_RECORD")
    if s.seed.get("inquiry"):items.sort(key=lambda row:result_order(row["id"]))
    return dict(through=through,index=page_of(items,spec),qualification="当時の取得と逐字照合の記録。再取得・意味判断・独立した別出典には数えない。")


def concordance(s,args):
    """One permitted edition. Coverage counts starting positions, not meaning."""
    allowed={"needle","resource","from_byte","limit"}
    if s.seed.get("search"):allowed.update(["saved","after"])
    require(s.seed.get("horizon") and set(args)<=allowed,"RESOURCE_SEARCH")
    name=text(args["resource"])
    meta=s.docs[name]
    extra={}
    if "after" in args or "saved" in args:
        require(not ("after" in args and ("saved" in args or "from_byte" in args)),"SEARCH_BRANCH")
        raw,parent,extra["saved"]=saved_copy(s,args.get("after",args.get("saved")),name)
    else:raw=acquired(s,name)
    needle=args["needle"]
    require(type(needle)==str and needle,"EMPTY_NEEDLE")
    part=needle.encode()
    offset=args.get("from_byte",0)
    if "after" in args:
        require(parent.get("next_byte") is not None and parent["needle"]==needle,"SEARCH_CONTINUATION")
        offset=parent["next_byte"]
    limit=args.get("limit",32)
    require(type(limit)==int and limit>0 and type(offset)==int and 0<=offset<=len(raw)
            and (offset==len(raw) or raw[offset]&192!=128),"SEARCH_CURSOR")
    raw.decode()
    # Preserve overlapping occurrences even across a page boundary.
    limit=min(limit,max(1,18000//(len(part)+len(name.encode())+210)))
    hits=[]
    lines=[]
    pos=raw.find(part,offset)
    before=0
    line=1
    while pos>=0 and len(hits)<limit:
        prior=raw[before:pos]
        line+=prior.count(b"\n")+prior.count(b"\r")-prior.count(b"\r\n")
        if before and raw[before-1:before+1]==b"\r\n":line-=1
        lines.append(line-int(pos>0 and raw[pos-1:pos+1]==b"\r\n"))
        before=pos
        hits.append(dict(source=name,edition=meta["permit"]["sha256"],begin=pos,end=pos+len(part),text=needle))
        pos=raw.find(part,pos+1)
    p=meta["permit"]
    area=dict(source=name,edition=p["sha256"],begin=offset,end=pos if pos>=0 else len(raw),total=len(raw),
              manifest=p["manifest"],origin=meta["origin"],medium=meta["channel"],via=p["via"],third_party=p["third_party"])
    if s.seed.get("search"):
        a=parent["extent"] if "after" in args else None
        begin=a["begin"] if a else offset
        extra["extent"]=dict(doc=name,edition=p["sha256"],needle=needle,begin=begin,end=area["end"],
            total=len(raw),count=(a["count"] if a else 0)+len(hits),complete=begin==0 and pos<0)
        if a:extra["extent"]["previous"]=args["after"]
    return dict(needle=needle,scope=[],hits=hits,lines=lines,next_byte=None if pos<0 else pos,**extra,
                coverage=[area],claim="指定版の開始位置区間に限る逐字一致。linesは出現開始行。続きはfrom_byte。出典・歴史的支持・独立性は別。"),raw

def fetch(s,args):
    key=text(args["doc"])
    descriptor=s.docs[key]
    permit=descriptor["permit"]
    allowed={"doc","line","end","excerpt","begin","stop"}
    if s.seed.get("witness"):allowed.add("at_byte")
    if s.seed.get("search"):allowed.update(["saved","around"])
    require(set(args)<=allowed,"NO_MODEL_PATH")
    extra={}
    if "around" in args:
        require(set(args)=={"doc","around"},"CONTEXT_EXCLUSIVE")
        raw,prior,extra["saved"]=saved_copy(s,args["around"]["result"],key)
        a,b,extra["anchor"]=around_lines(raw,prior,args["around"],characters=s.seed.get("fidelity",0)>=5)
        require(b-a<=24000,"RESOURCE_WINDOW_USE_SMALLER_RANGE")
        ref=quote(key,raw.decode(),a,b)
    elif "saved" in args:
        raw,prior,extra["saved"]=saved_copy(s,args["saved"],key)
    else:raw=acquired(s,key)
    body=raw.decode("utf-8")
    if "around" in args:pass
    elif s.seed.get("witness"):
        require(not ("begin" in args and ("line" in args or "end" in args)),"RESOURCE_COORDINATES")
        ref=source({key:dict(body=body,edition=permit["sha256"],visibility="current",horizon=1)},args)
    elif "begin" in args:
        a,b=args["begin"],args["stop"]
        require(type(a)==type(b)==int and 0<=a<b<=len(raw),"EXTERNAL_RANGE")
        ref=quote(key,body,a,b)
    else:ref=source({key:dict(body=body,edition=permit["sha256"],visibility="current")},args)
    require(ref["end"]-ref["begin"]<=24000,"RESOURCE_WINDOW_USE_SMALLER_RANGE")
    return dict(quote=ref,origin=descriptor["origin"],medium=descriptor["channel"],via=permit["via"],
        third_party=permit["third_party"],receipt="saved edition" if extra else "operator file",manifest=permit["manifest"],**extra,
        qualification="provenance as declared; only the accessed bytes were checked"),raw

def budgeted(docs):
    # Allocate only the current source window. No byte is dropped from the edition.
    import json
    chosen={k:d for k,d in docs.items() if d["visibility"]=="current"}
    if not chosen:return docs
    scenes=scene(chosen,chosen)
    cost=lambda v:len(json.dumps(json.dumps(v,ensure_ascii=False),ensure_ascii=False).encode())
    if sum(cost(v) for v in scenes.values())<=38000:return docs
    result=dict(docs)
    share=36000//len(chosen)
    require(share>=64,"DOCUMENT_CATALOG_LIMIT")
    for k,d in chosen.items():
        if cost(scenes[k])<=share:continue
        result[k]=dict(d,page_bytes=min(share,d.get("page_bytes",share)),scene_budget=share)
    return result


def exposed(s):
    # Bound to the exact edition and half-open byte interval that the reader received.
    return {k:[v["edition"],*v.get("window",[0,len(v["body"].encode())])]
            for k,v in view(s).items() if k in s.visible and v["visibility"]=="current"}



def deliveries(s,edition):
    """Coordinates offered in acknowledged context. A stored operation is not a receipt."""
    prior={}
    for n,t in enumerate([*s.history,None],1):
        if t is None or t["kind"]=="TURN":
            for ed,a,b in (exposed(s) if t is None else t.get("exposure",{})).values():
                if ed==edition and a<b:yield n,a,b
            for p in prior.get("products",{}).values():
                if p.get("mode")=="locate" and "next_byte" in p["result"]:
                    for q in p["result"]["hits"]:
                        if q["edition"]==edition:yield n,q["begin"],q["end"]
                if p.get("mode")=="fetch":
                    q=p["result"]["quote"]
                    if q["edition"]==edition:yield n,q["begin"],q["end"]
            for obj in prior.get("results",[]):
                if obj["op"]=="return":
                    for q in obj["result"]["ranges"]:
                        if q["state"]=="RETURNED" and q["edition"]==edition:yield n,q["begin"],q["end"]
        if t is not None:prior=t["output"]


def exposure_parts(s,ref):
    """Assign only the still uncovered part of each earlier delivery."""
    missing=[(ref["begin"],ref["end"])]
    parts=[]
    for n,a,b in deliveries(s,ref["edition"]):
        tail=[]
        for lo,hi in missing:
            if hi<=a or lo>=b:
                tail.append((lo,hi))
                continue
            if lo<a:tail.append((lo,a))
            parts.append([max(lo,a),min(hi,b),n])
            if hi>b:tail.append((b,hi))
        missing=tail
        if not missing:break
    require(not missing,"PRESENTATION_GAP")
    spans=[]
    for a,b,n in sorted(parts):
        if spans and spans[-1][2]==n:spans[-1][1]=b
        else:spans.append([a,b,n])
    return spans


def timing(s,ref):
    if not s.seed.get("continuity"):return dict(first=first_seen(s,ref))
    parts=exposure_parts(s,ref)
    return dict(first=min(v[2] for v in parts),segments=parts)

def first_seen(s,ref):
    ed=ref["edition"]
    def includes(w):
        return w[0]==ed and w[1]<ref["end"] and ref["begin"]<w[2]
    for i,tx in enumerate(s.history,1):
        if any(includes(v) for v in tx.get("exposure",{}).values()):return i
        for product in tx["output"].get("products",{}).values():
            if product.get("mode")=="fetch":
                r=product["result"]["quote"]
                if includes([r["edition"],r["begin"],r["end"]]):return i
        for result in tx["output"].get("results",[]):
            if result["op"]=="return":
                for r in result["result"]["ranges"]:
                    if r["state"]=="RETURNED" and includes([r["edition"],r["begin"],r["end"]]):return i
    require(any(includes(v) for v in exposed(s).values()),"NOT_PRESENTED")
    return s.turn+1

def extent(s,doc):
    start=0
    for tx in reversed(s.history):
        if doc in tx.get("progress",{}):
            start=tx["progress"][doc]["end"]
            break
    return start

def acknowledged(s,key,meta):
    """Contiguous exposure in accepted turns, not the next planned window."""
    stop=0
    for tx in s.history:
        if tx["kind"]!="TURN":continue
        cut=tx.get("exposure",{}).get(key)
        if not cut:continue
        edition,a,b=cut
        require(edition==meta["edition"] and type(a)==type(b)==int and
                0<=a<=stop and a<=b<=len(meta["body"].encode()),"EXPOSURE_CHAIN")
        stop=max(stop,b)
    return stop


def received_windows(s):
    """Include the scene being acknowledged, never a hidden next page."""
    visible=exposed(s)
    if s.seed.get("fidelity",0)<2:return visible
    for key,meta in view(s).items():
        if "received_end" in meta and meta["received_end"]:
            end=max(meta["received_end"],visible.get(key,[None,0,0])[2])
            visible[key]=[meta["edition"],0,end]
    return visible


def passage_page(s,selector):
    require(set(selector)<={"passage","through"},"PASSAGE_SELECTOR")
    at=position_view(s,selector.get("through",s.turn))
    spec=selector["passage"]
    require(type(spec)==dict and "doc" in spec and
            set(spec)<={"doc","line","end","begin","stop","excerpt","at_byte"},"PASSAGE_SOURCE")
    key=spec["doc"]
    meta=at.docs[key]
    require("page_bytes" in meta and meta["visibility"]=="current" and "permit" not in meta,"SERIAL_ONLY")
    end=acknowledged(at,key,meta)
    # A reconstructed position can already point at the *next* page.
    # Do not expose that page or consult it even for quote disambiguation.
    span=source({key:dict(meta,horizon=1,window=[0,end])},spec)
    page=dict(through=at.turn,passage=span,timing=timing(at,span))
    if s.seed.get("fidelity",0)>=6:
        # The same bytes may have arrived under a different registration.
        # Preserve edition-level novelty tests. Report the first accepted
        # display under this exact document ID separately.
        a,b=span["begin"],span["end"]
        pieces=[]
        for i,t in enumerate(at.history,1):
            if t["kind"]!="TURN" or key not in t["exposure"]:continue
            ed,lo,hi=t["exposure"][key]
            require(ed==span["edition"] and lo<=a,"PASSAGE_SOURCE_GAP")
            if a<hi:
                pieces.append([a,min(hi,b),i])
                a=min(hi,b)
            if a==b:break
        require(pieces and a==b,"PASSAGE_SOURCE_GAP")
        page["document_timing"]=dict(first=pieces[0][2],segments=pieces)
    return page


def view(s):
    docs={}
    for key,meta in s.docs.items():
        bounded=s.seed.get("horizon")
        if bounded:
            meta=dict(meta,horizon=1)
            if s.seed.get("fidelity",0)>=3:meta["strict_received"]=True
            if "page_bytes" not in meta and meta["visibility"]=="current" and key not in s.visible:
                expected=[meta["edition"],0,len(meta["body"].encode())]
                if not any(t["kind"]=="TURN" and t.get("exposure",{}).get(key)==expected for t in s.history):
                    meta["unseen"]=True
        if "page_bytes" not in meta:
            docs[key]=meta
            continue
        data=meta["body"].encode()
        a=extent(s,key)
        b=min(len(data),a+meta["page_bytes"])
        while b<len(data) and data[b]&192==128:b-=1
        if s.seed.get("navigation") and key not in s.visible:b=a
        if "scene_budget" in meta:
            if key not in s.visible:b=a
            while b>a:
                chunk=data[a:b].splitlines()
                envelope=len(json.dumps(json.dumps([u.decode() for u in chunk],ensure_ascii=False),ensure_ascii=False).encode())+16*len(chunk)
                if envelope<=meta["scene_budget"]:break
                b=a+(b-a)//2
                while b>a and data[b]&192==128:b-=1
            require(b>a or key not in s.visible or a==len(data),"PAGE_BUDGET")
        if bounded and a<b<len(data) and data[b-1:b+1]==b"\r\n":
            b-=1
        if b<len(data):
            cut=data.rfind(b"\n",a,b)
            if cut>=a and data[a:cut+1].strip():b=cut+1
        if s.seed.get("fidelity",0)>=2:
            stop=acknowledged(s,key,meta)
            require(a<=stop,"UNACKNOWLEDGED_PROGRESS")
            meta=dict(meta,received_end=stop)
        docs[key]=dict(meta,window=[a,b])
    return docs

def catalog(docs):
    result={}
    for k,v in docs.items():
        raw=v["body"].encode()
        if "permit" in v:
            result[k]=dict(visibility="resource",edition=v["permit"]["sha256"],origin=v["origin"],channel=v["channel"],via=v["permit"]["via"])
        else:
            result[k]=dict(edition=v["edition"],lines=len(raw.splitlines()),visibility=v["visibility"],origin=v["origin"],channel=v["channel"])
            if "acquired_from" in v:result[k].update(acquired_from=v["acquired_from"],original=v["original"])
            if "window" in v:
                a,b=v["window"]
                result[k].update(begin=a,end=b,total=len(raw),page_sha=sha(raw[a:b]),done=a==len(raw))
    return result

def scene(docs,visible):
    current={}
    for key,meta in docs.items():
        if key not in visible or meta["visibility"]!="current":continue
        data=meta["body"].encode()
        a,b=meta.get("window",[0,len(data)])
        num=len(data[:a].splitlines())+int(not a or data[a-1] in (13,10))
        current[key]=[[num+i,l.decode()] for i,l in enumerate(data[a:b].splitlines())]
    return current

def layout(docs,visible):
    # Parallel to current. Preserve CR, LF, CRLF and the absence of a line
    # ending without showing the following character or doubling the payload.
    form={}
    for k in visible:
        meta=docs[k]
        if meta["visibility"]!="current":continue
        raw=meta["body"].encode()
        a,b=meta.get("window",[0,len(raw)])
        sample=raw[a:b]
        markers="".join("B" if p.endswith(b"\r\n") else "R" if p.endswith(b"\r") else
                        "N" if p.endswith(b"\n") else "-" for p in sample.splitlines(True))
        form[k]=dict(begin=a,end=b,sha256=sha(sample),endings=markers,
                     continued=bool(a and raw[a-1] not in (10,13)))
    return dict(sources=form,help="current各行の末尾。NはLF、RはCR、BはCRLF、-は表示内に改行なし。continuedは冒頭が前窓の行の続き。改行・空白もdoc,begin,stopでUTF8半開区間を引用可。行内の反復はexcerptに原版at_byteを併記。")

def progress(s,answer,issues,log):
    out={}
    for item in answer.get("advance",[]):
        try:
            key=item["doc"]
            meta=view(s)[key]
            a,b=meta["window"]
            require(a<b and key in s.visible and key not in out and item["through"]==b,"SKIP_OR_REWIND")
            require(not any(k.get("status") in ("HOLD","UNCONFIRMED") and k.get("doc")==key for k in issues),"RESOLVE_LOCAL_PAGE")
            out[key]=dict(begin=a,end=b,edition=meta["edition"],sha256=sha(meta["body"].encode()[a:b]),
                delta=text(item["delta"]),pending=item.get("pending",[]),turn=s.turn+1)
            log.append("PASSAGE",dict(doc=key,**out[key]))
        except Exception as e:issues.append(dict(status="HOLD",reason=str(e)[:130]))
    return out

def resume_selection(s,answer,progress):
    # Selection changes the NEXT display only, without advancing a cursor.
    from copy import copy
    if "resume_docs" not in answer:return s.visible
    keys=answer["resume_docs"]
    require(isinstance(keys,list) and keys and all(isinstance(k,str) for k in keys)
            and len(set(keys))==len(keys),"RESUME_KEYS")
    require(all(k in s.docs and s.docs[k]["visibility"]=="current" and
                "permit" not in s.docs[k] for k in keys),"RESUME_CURRENT_ONLY")
    probe=copy(s)
    probe.visible=keys
    probe.history=s.history+[dict(kind="PREVIEW",progress=progress)]
    packet=scene(view(probe),keys)
    cost=sum(len(json.dumps(json.dumps(v,ensure_ascii=False),ensure_ascii=False).encode()) for v in packet.values())
    require(cost<=38000,"RESUME_SEPARATELY")
    return keys


def summary(s):
    seen={}
    for tx in s.history:
        for k,v in tx.get("progress",{}).items():seen[k]=v
    return seen

# 0-10 / R17. The actual state does not shrink. The projection is an index,
# never a replacement proof or an E4 operation. Only local snapshot data enter it.
LEDGERS={"open_questions":"questions","effects":"relations","limits":"limits",
         "contrasts":"comparisons","stale":"stale","replaced":"superseded","payload":"payload"}

def cards(items,offset=0,count=None):
    keys=sorted(items) if isinstance(items,dict) else list(range(len(items)))
    rows=[]
    for key in keys[offset:None if count is None else offset+count]:
        data=items[key]
        hint=next((data[k] for k in ("question","relation","claim","reason","result","owner","scope")
                   if isinstance(data,dict) and isinstance(data.get(k),str)),None)
        rows.append(dict(key=key,pin=stamp(data),hint=hint[:60] if hint else None))
    return rows

def indexed(s,packet):
    a=packet["activity"]
    packed={}
    for name in LEDGERS:
        body=a[name]
        if not body or len(json.dumps(body,ensure_ascii=False).encode())<1400:continue
        size=len(body)
        start=max(0,size-12)
        page=dict(ledger=name,asof=s.turn,digest=stamp(body),count=size,offset=start,
                  examples=cards(body,start))
        if len(json.dumps(page,ensure_ascii=False))>=len(json.dumps(body,ensure_ascii=False)):continue
        a[name]=None
        packed[name]=page
    if packed:
        a["index_only"]=packed
        a["index_help"]=("索引化した記録は未消去。hintは冒頭だけ。history:[{ledger,asof,digest,offset:一覧開始位置}]で別の12件、"
            "{ledger,asof,digest,key,pin}で指定時点の状態。大きな項はchar:0から続き。履歴は旧判断、原典はROW20。"
            "評価への引渡しは現在のI1のみ。解釈の結果はretrieve、Unit結果はrecall。")
    return packet

def ledger_page(s,spec):
    from .reading_protocol import state
    t=spec["asof"]
    require(type(t)==int and 1<=t<=s.turn,"LEDGER_TIME")
    active=state(s)
    name=spec["ledger"]
    field=LEDGERS[name]
    then=next(x["activity"] for x in reversed(s.history[:t]) if "activity" in x)
    items=open_set(then) if field=="questions" else then[field]
    digest=stamp(items)
    require(spec["digest"]==digest,"LEDGER_EDITION")
    base=dict(ledger=name,asof=t,digest=digest,current_snapshot=(t==s.turn),count=len(items),
              status="reader history only")
    if "key" not in spec:
        i=spec["offset"]
        require(type(i)==int and 0<=i<len(items),"LEDGER_OFFSET")
        return dict(base,offset=i,examples=cards(items,i,12))
    key=spec["key"]
    require((isinstance(items,list) and type(key)==int and 0<=key<len(items)) or
            (isinstance(items,dict) and type(key)==str and key in items),"LEDGER_KEY")
    record=items[key]
    require(spec["pin"]==stamp(record),"LEDGER_PIN")
    # Trace a change without making a historical payload usable for a new evaluation.
    base.update(key=key,pin=spec["pin"],unchanged=(digest==stamp(open_set(active) if field=="questions" else active.get(field))))
    body=json.dumps(record,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    if len(body)<=4000 and "char" not in spec:return dict(base,record=record)
    start=spec.get("char",0)
    require(type(start)==int and 0<=start<len(body),"LEDGER_CHAR")
    end=min(len(body),start+4000)
    return dict(base,char=start,fragment=body[start:end],total=len(body),next=end if end<len(body) else None)

def lineage(s,k):
    from .reading_protocol import state
    st=state(s)
    require(k in st["products"],"REVISION_ROOT")
    trail=[]
    while True:
        p=st["products"][k]
        record=dict(id=k,receipt=stamp(p),status=p["status"],owner=p["owner"],
                    earlier=p["result"] if type(p["result"])==str else None,
                    changes=[v for v in st.get("rechecks",[]) if v["id"]==k])
        trail.append(record)
        if k in st.get("stale",{}):
            record["pending"]=st["stale"][k]
            break
        last=st.get("superseded",{}).get(k)
        if not last:break
        record["replaced"]=last
        if "wording" not in last:break
        k=last["evidence"]
        require(k not in {v["id"] for v in trail},"REVISION_CYCLE")
    return dict(lineage=trail,qualification="読解の変更履歴。原典の代用や新たな確定ではない。")

def open_set(st):
    # Recognition and question history remain available, including the
    # moments before closure. A change of relevance is not evidence of truth.
    result=dict(st["questions"])
    for e in st.get("question_events",[]):
        if e["open"]:result[e["id"]]=st["questions"][e["id"]]
        else:result.pop(e["id"],None)
    return result

def question_history(s,key):
    from .reading_protocol import state
    st=state(s)
    q=st["questions"][key]
    sequence=[]
    for e in st.get("question_events",[]):
        if e["id"]!=key:continue
        move=dict(e)
        if "result" in move:
            p=st["products"][move["result"]]
            if p["row"]==37:
                move.update(finding=p["result"],refs=p["basis"],status=p["status"],stop=p["interpretation"]["stop"])
            else:move.update(why=p["interpretation"]["disposition"],delta=p["interpretation"]["delta"],refs=p["basis"])
        sequence.append(move)
    connected=[k for k,v in st["questions"].items() if v.get("prior")==key or key in v.get("history",[])]
    touched=[k for k,v in st["products"].items() if key in v.get("effects",{}).get("from_questions",{})]
    if s.seed.get("inquiry"):touched.sort(key=result_order)
    return dict(question=key,original=q,changes=sequence,open=key in open_set(st),successors=connected,
                results=touched,recheck=[k for k in touched if k in st.get("stale",{}) or k in st.get("superseded",{})],
                role="reader question history only")

def draft_record(s,n,*,occurrence=True):
    from .full_audit import read_journal
    from .nl_exchange import one_reply
    require(type(n)==int and 1<=n<=s.turn and s.history[n-1]["kind"]=="TURN","DRAFT_TIME")
    folder=s.root/f"t{n:07d}"
    order=read_journal(folder)
    raw=(folder/"response.json").read_bytes()
    require(sha(raw)==s.history[n-1]["files"]["response.json"] and order[-1][1]==s.history[n-1],"DRAFT_PIN")
    proposal=one_reply(raw)["draft"]
    require(any(k=="DRAFT" and v["body"]==stamp(proposal) for k,v,_ in order),"NO_ACCEPTED_DRAFT")
    published=[]
    for i,t in enumerate(s.history[n-1:],n):
        if t["kind"]!="TURN":continue
        if occurrence and i>n:
            journal=read_journal(s.root/f"t{i:07d}")
            require(journal[-1][1]==t,"DRAFT_INTERVENING")
            if any(k=="DRAFT" for k,_,_ in journal):break
        if t["done"]:
            if t["output"]["published"]==proposal:published.append(i)
            if occurrence:break
    return dict(turn=n,draft=proposal,digest=stamp(proposal),published_at=published,role="reader version")

def reception(s,ident):
    # Follow a product across audit-unit boundaries, keeping actual later
    # qualifications alongside the original without recasting them as facts.
    from .reading_protocol import state
    from .full_audit import read_journal
    st=state(s)
    require(ident in st["products"] or ident in s.entries,"NO_PRIOR_RESULT")
    reviews=[]
    drafts=[]
    closures=[]
    previous={}
    for n,t in enumerate(s.history,1):
        if t["kind"]!="TURN":continue
        a=t["activity"]
        if ident in previous.get("debt",{}) and ident not in a["debt"]:
            journal=read_journal(s.root/f"t{n:07d}")
            require(journal[-1][1]==t,"REVIEW_PIN")
            notes=[v["reader"] for k,v,_ in journal if k=="REVIEWED" and v["id"]==ident]
            require(len(notes)==1,"REVIEW_LOST")
            reviews.append(dict(turn=n,assessment=notes[0]))
        if s.seed.get("continuity"):
            if ident in (t["output"].get("published") or a["draft"]).get("grounds",[]):
                notes=read_journal(s.root/f"t{n:07d}")
                require(notes[-1][1]==t,"DRAFT_OCCASION")
                drafts.extend(dict(turn=n,digest=v["body"]) for k,v,_ in notes if k=="DRAFT")
        elif ident in a["draft"].get("grounds",[]) and a["draft"]!=previous.get("draft"):
            drafts.append(dict(turn=n,digest=stamp(a["draft"])))
        if t["done"] and ident in t["output"]["published"].get("grounds",[]):
            closures.append(dict(turn=n,digest=stamp(t["output"]["published"])))
        previous=a
    return dict(id=ident,reviews=reviews,drafts=drafts,outputs=closures,
                pending=ident in st["debt"],stale=ident in st.get("stale",{}),
                superseded=st.get("superseded",{}).get(ident),
                status="judgments by reader, not new source evidence")


def draft_changes(s,turns):
    """Two reader-selected versions. Preserve the differing interval, no interpretation."""
    require(type(turns)==list and len(turns)==2 and all(type(n)==int for n in turns)
            and 0<turns[0]<turns[1]<=s.turn,"DRAFT_ORDER")
    versions=[draft_record(s,n) for n in turns]
    a,b=[v["draft"] for v in versions]
    changes={}
    for side in ("reading","evaluation"):
        if side not in a and side not in b:continue
        x,y=a.get(side,""),b.get(side,"")
        left=0
        while left<min(len(x),len(y)) and x[left]==y[left]:left+=1
        tail=0
        while tail<min(len(x),len(y))-left and x[-1-tail]==y[-1-tail]:tail+=1
        def interval(value):
            right=len(value)-tail
            return dict(begin=len(value[:left].encode()),end=len(value[:right].encode()),
                        text=value[left:right],edition=sha(value.encode()))
        changes[side]=dict(before=interval(x) if side in a else None,
                           after=interval(y) if side in b else None)
    sources=[]
    for v in versions:
        n=v["turn"]
        tx=s.history[n-1]
        sources.append(dict(turn=n,digest=v["digest"],grounds=v["draft"].get("grounds",[]),
                            transport=tx["source"],record=tx["files"]["response.json"],
                            statement=tx["output"]["thought"],published_at=v["published_at"]))
    return dict(versions=sources,intervals=changes,role="草稿間の表記差を含む区間。変更理由・原文との適合・結果の寄与は別に判断。")


def choices(s):
    """Yield attempts with the sign as it stood before the reply, never a later draft."""
    for n,tx in enumerate(s.history,1):
        for attempt in tx.get("attempts",[]):
            k=attempt["candidate"]
            require(n>1 and k in s.history[n-2]["pending"],"DECISION_PREMISE")
            sign=s.history[n-2]["pending"][k]
            require(stamp(sign)==attempt["sign"],"DECISION_SIGN")
            yield n,attempt,sign

def prior_choice(s,ident):
    found=next((item for item in choices(s) if item[1]["id"]==ident),None)
    require(found is not None,"NO_PAST_DECISION")
    return found

def page_of(records,spec):
    offset=spec.get("offset",0)
    count=spec.get("count",12)
    require(type(offset)==type(count)==int and offset>=0 and count>0,"PAGE_RANGE")
    total=len(records)
    return dict(total=total,offset=offset,items=records[offset:offset+count],
                next=offset+count if offset+count<total else None)

def choice_list(s,spec):
    require(set(spec)<={"decisions","scope","row","candidate","offset","count"}
            and spec["decisions"] is True,"DECISION_SELECTOR")
    cards=[dict(turn=n,id=a["id"],candidate=a["candidate"],scope=a["scope"],question=a["question"],
                status=a["status"],row=a["row"],need=a["need"],parent=sig.get("revisit",{}).get("id"))
           for n,a,sig in choices(s) if all(a[k]==spec[k] for k in ("scope","row","candidate") if k in spec)]
    return dict(decisions=page_of(cards,spec))

def choice_page(s,ident):
    from .reading_protocol import state
    n,a,sig=prior_choice(s,ident)
    tx=s.history[n-1]
    st=state(s)
    k=a["candidate"]
    occurrence=int(k[1:].split(".")[0])
    issue=next(v for v in tx["output"]["outcomes"] if v.get("id")==ident)
    require(stamp(issue)==a["result"],"DECISION_OUTCOME")
    # Include subsequent reader products only through their actual start ID.
    ids=([ident] if ident in s.entries else [])+[p for p,v in st["products"].items() if v.get("start")==ident]
    items=[dict(id=p,receipt=reception(s,p),
                cited=[dict(turn=t,record=r) for t,h in enumerate(s.history,1)
                       for r in h.get("uses",[]) if r["id"]==p]) for p in dict.fromkeys(ids)]
    children={}
    for turn,h in enumerate(s.history[n:],n+1):
        for key,proposal in h["pending"].items():
            if proposal.get("revisit",{}).get("id")==ident and key not in children:
                children[key]=dict(turn=turn,change=proposal["revisit"]["change"],pending=key in s.pending)
    for t,r,_ in choices(s):
        if r["candidate"] in children:children[r["candidate"]].setdefault("attempts",[]).append(r["id"])
    extra={}
    if s.seed.get("decisions",0)>=2:
        from .full_audit import read_journal
        journal=read_journal(s.root/f"t{n:07d}")
        require(journal[-1][1]==tx,"CHOICE_PIN")
        extra["events"]=[dict(event=tag,turn=n,record=v) for tag,v,_ in journal
            if tag in ("RETAIN_SIGN","AWAIT_PROCEDURE","DECIDE","REGISTER","DISPATCH","LOCAL_FAILURE","HANDOFF")
            and v.get("id")==ident]
        extra["limits"]=[d for d in tx["activity"]["limits"] if d.get("id")==ident]
    return dict(**extra,decision=a,turn=n,observed_at=occurrence,sign=sig,unit=tx["activity"]["unit"]-int(tx["done"]),
                outcome=issue,retained_then=k in tx["pending"],pending_now=k in s.pending,
                same_candidate=[r["id"] for _,r,_ in choices(s) if r["candidate"]==k and r!=a],
                results=items,active=ident in st["active"],revisited=children,
                qualification="当時の徴候・要否と実行記録。後の受領・引用・再検討は別。現在も妥当かは原典と照合する。")

def impact_page(s,spec):
    """One as-of view. No future label, no automatic reopening or judgment."""
    from copy import copy
    from . import reading_links as links
    from .reading_protocol import state
    legacy=not s.seed.get("relations")
    require((not legacy or (s.finished and s.seed.get("decisions"))) and
            set(spec)<={"impact","through","offset","count"},"IMPACT_SELECTOR")
    through=spec.get("through",s.turn)
    require(type(through)==int and 0<=through<=s.turn,"IMPACT_TIME")
    view=copy(s)
    view.history=s.history[:through]
    view.turn=through
    if s.seed.get("lineage"):view=position_view(s,through)
    view.entries={k:e for tx in view.history for k,e in tx["entries"].items()}
    st=state(view)
    archived=list(links.claims(view))
    claims={k:c for k,c in archived if not legacy or not k.startswith("answer/")}
    graph=links.dependency_graph(view,st,{})[0]
    def status(k):
        if legacy:return dict(stale_since=st.get("stale",{}).get(k),replacement=st.get("superseded",{}).get(k))
        return dict(open=st.get("open_changes",{}).get(k,[]),replacement=st.get("superseded",{}).get(k))
    report=dict(through=through,qualification="当時の記録・明示した依存・再照合の経過。記録上の未変更は正しさや現在の採用を意味しない。")
    if legacy:
        report["retrospective"]="旧票の記録を現在の表示器で参照。当時の提示や判断に算入しない。旧票で未分離の関係は再構成しない。"
    key=spec["impact"]
    if key is True:
        ids=list(dict.fromkeys([*st.get("open_changes",{}),*claims,*graph]))
        def created(k):
            if k in claims:return claims[k]["turn"]
            if s.seed.get("relations",0)>=3:
                if k in view.entries:return view.entries[k]["turn"]
                return int(k[1:].split(".")[0])
        return dict(report,index=page_of([dict(id=k,turn=created(k),**status(k)) for k in ids],spec))
    require(type(key)==str and key in graph,"UNKNOWN_IMPACT")
    events=[]
    if legacy:
        require(sum(1 for ident,_ in archived if ident==key)<=1,"AMBIGUOUS_LEGACY_KEY")
    for number,ch in enumerate(st["relations"],1):
        impact=ch["impact"]
        ident=number if legacy else ch["id"]
        if key in impact["paths"]:
            events.append(dict(turn=ch["turn"],change=ident,reason=ch["reason"],relation=ch["relation"],
                               roots=None if legacy else links.affected_roots(ch,key),path=impact["paths"][key],refs=impact["refs"]))
        elif key in impact.get("possible",{}):
            events.append(dict(turn=ch["turn"],possible=ident,cited=impact["possible"][key]))
        elif key in impact.get("occasion",{}):
            events.append(dict(turn=ch["turn"],occasion=ident,path=impact["occasion"][key]))
    events.extend(dict(turn=r["turn"],recheck=r) for r in st.get("rechecks",[]) if r["id"]==key)
    events.sort(key=lambda a:a["turn"])
    if s.seed.get("relations",0)>=4:
        for dest,claim in claims.items():
            for change in claim["record"].get("previous",[]) if "scope" in claim else ():
                if key==change["id"]:
                    events.append(dict(turn=claim["turn"],successor=dest,link=change))
                elif key==dest:events.append(dict(turn=claim["turn"],predecessor=change["id"],link=change))
        events.sort(key=lambda a:a["turn"])
    if key in claims:record=claims[key]
    elif key in view.entries:
        from .reading_ops import project
        record=dict(turn=view.entries[key]["turn"],unit_result=project(view.entries[key]))
    else:record=st["products"][key]
    return dict(report,id=key,record=record,receipt=stamp(record),status=status(key),
                grounds={k:status(k) for k in sorted(graph[key])},
                dependents=sorted(k for k,parents in graph.items() if key in parents),
                events=page_of(events,spec))


def belief_page(s,spec):
    from .reading_protocol import state
    require(set(spec)<={"belief","key","through","offset","count"},"BELIEF_SELECTOR")
    scope=text(spec["belief"])
    through=spec.get("through",s.turn)
    require(type(through)==int and 0<=through<=s.turn,"BELIEF_TIME")
    st=state(s)
    series=[]
    for n,t in enumerate(s.history[:through],1):
        for axis,record in t["beliefs"].get(scope,{}).get("beliefs",{}).items():
            if "key" in spec and axis!=spec["key"]:continue
            links={k:dict(stale=k in st.get("stale",{}),replacement=st.get("superseded",{}).get(k),
                          pending_review=k in st["debt"]) for k in record.get("grounds",[])}
            extra={}
            if s.seed.get("relations"):
                from .reading_links import belief_id
                key=belief_id(s,n,scope,axis)
                extra.update(id=key,current_changes=st.get("open_changes",{}).get(key,[]),
                             current_replacement=st.get("superseded",{}).get(key))
            series.append(dict(turn=n,key=axis,record=record,current_ground_status=links,**extra))
    return dict(scope=scope,through=through,belief=page_of(series,spec),
                qualification="その時点までに記録した認識。根拠の現在の状態は別欄。空白から不変・撤回を推定しない。")

def point_page(s,n):
    """Recover the named assertion, not the whole answer as its authority."""
    from .reading_protocol import state
    st=state(s)
    from .reading_links import point_id
    records=st["products"]
    key=n["points"]
    def status(k):
        return dict(stale=st.get("stale",{}).get(k),superseded=st.get("superseded",{}).get(k))
    if key is True:
        require(set(n)<={"points","offset","count"},"POINT_QUERY")
        pos=n.get("offset",0)
        count=n.get("count",12)
        require(type(pos)==type(count)==int and pos>=0 and count>0,"POINT_RANGE")
        rows=[dict(id=k,name=name,claim=point_id(k,name),owner=p["owner"],side=p["side"],scope=p["scope"],**status(point_id(k,name)))
              for k,p in records.items() for name in p.get("points",{})]
        rows.sort(key=lambda row:(tuple(map(int,row["id"][1:].split("."))),row["name"]))
        return dict(points=rows[pos:pos+count],total=len(rows),offset=pos,
                    next=pos+count if pos+count<len(rows) else None)
    require(type(key)==str and set(n)=={"points","name"},"POINT_QUERY")
    name=text(n["name"])
    parent=records[key]
    mark=parent["points"][name]
    ids=parent["interpretation"]["points"][name]["basis"]
    basis=[parent["basis"][i] for i in ids]
    require(mark["basis"]==[stamp(v) for v in basis],"POINT_DRIFT")
    after=[]
    ident=point_id(key,name)
    for k,p in records.items():
        for v in p.get("basis",[]):
            if v.get("kind")=="claim" and v["result"]==ident:
                after.append(dict(result=k,excerpt=v["text"],**status(k)))
        for link in p.get("draw",[]):
            if link["parent"]==key and link["name"]==name:
                require(stamp(link["qualification"])==stamp(mark) and link["digest"]==stamp(parent),"POINT_DRIFT")
                after.append(dict(result=k,use=link["use"],**status(k)))
    if s.seed.get("inquiry"):after.sort(key=lambda row:result_order(row["result"]))
    return dict(points=key,name=name,record=mark,basis=basis,digest=stamp(parent),scope=parent["scope"],
                side=parent["side"],uses=after,claim=ident,whole=status(key),**status(ident),authority="読者判断の履歴。再取得・再確認・意味保証は別。")


def revisit(s,spec):
    # A scene citation names one exposure, so a later repetition cannot
    # make it ambiguous. A product can itself span several scene cuts.
    if s.seed.get("fidelity",0)>=2 and "turn" in spec and "page_bytes" in s.docs[spec["doc"]]:
        key=spec["doc"]
        ed,a,b=s.history[spec["turn"]-1]["exposure"][key]
        meta=view(s)[key]
        require(ed==meta["edition"] and 0<=a<b<=meta["received_end"],"PAST_VISIBILITY")
        if meta.get("strict_received"):
            # An exposure fixes both ends. A cumulative selector cannot widen it.
            spec=spec.copy()
            require(spec.pop("received",True) is True,"RECEIVED_SELECTOR")
        return source({key:dict(meta,window=[a,b])},spec)
    return source(view(s),for_reread(s,spec))


def for_reread(s,spec):
    if s.seed.get("fidelity",0)>=2 and "page_bytes" in s.docs[spec["doc"]]:
        return dict(spec,received=True)
    return spec


def past_text(s,st,requests):
    """R18: present selected passages anew, using their original coordinates.
    Archived/withdrawn ranges still need the registered return operation.
    """
    require(type(requests)==list and requests,"REREAD_LIST")
    docs=view(s)
    out=[]
    for item in requests:
        if "result" in item:
            k=text(item["result"])
            p=st["products"][k]
            require(p["side"]=="reading" and k.startswith("p"),"PAST_READING")
            turn=int(k[1:].split(".")[0])
            use="segment" if "segment" in item else "basis"
            require(set(item)=={"result",use} and type(item[use])==int and item[use]>=0,"PAST_INDEX")
            i=item[use]
            if use=="segment":
                old=p["sequence"][i]["span"]
                then=p["sequence"][i]["delta"]
            else:
                old=p["basis"][i]
                then=p["result"]
            require("source" in old,"PAST_NOT_SOURCE")
            meta=dict(doc=old["source"],begin=old["begin"],stop=old["end"])
            span=source(docs,for_reread(s,meta))
            require(span==old and 1<=turn<=s.turn,"PAST_WITNESS")
            moment=dict(reading=then,qualification=p["status"],record=stamp(p))
        else:
            turn=item["turn"]
            require(type(turn)==int and 1<=turn<=s.turn,"PAST_TURN")
            require(s.history[turn-1]["kind"]=="TURN" and "doc" in item,"PAST_SCENE")
            span=revisit(s,item)
            require(span["source"] in s.history[turn-1]["exposure"],"PAST_VISIBILITY")
            version,left,right=s.history[turn-1]["exposure"][span["source"]]
            require(span["edition"]==version and left<=span["begin"]<span["end"]<=right,"PAST_VISIBILITY")
            moment=dict(reading=s.history[turn-1]["output"]["thought"],qualification="reader report at exposure",
                        record=stamp(s.history[turn-1]["output"]))
        out.append(dict(origin=item,turn=turn,then=moment,passage=span))
    return out


def result_order(k):
    return tuple(map(int,k[1:].split(".")))


def inquiry_page(s,spec):
    """Project only the selected prefix. Questions and evidence have different identities."""
    from copy import copy
    from .reading_protocol import state
    from . import reading_links
    through=spec.get("through",s.turn)
    require(type(through)==int and 0<=through<=s.turn,"INQUIRY_TIME")
    view=copy(s)
    view.history=s.history[:through]
    view.turn=through
    if s.seed.get("lineage"):view=position_view(s,through)
    view.entries={k:v for tx in view.history for k,v in tx["entries"].items()}
    st=state(view)
    visible=open_set(st)
    products=st["products"]
    by_result={}
    for name,entry in st["questions"].items():
        if "product" in entry:by_result.setdefault(entry["product"],[]).append(name)
    cards=[]
    query=spec.get("question")
    if query is not None:require(query in st["questions"],"INQUIRY_QUESTION")
    for k,p in products.items():
        if p["row"]!=37 or "interpretation" not in p:continue
        report=p["interpretation"]
        marks=p.get("effects",{})
        inputs=list(dict.fromkeys(report.get("history",[]))) if "from_questions" in marks else []
        generated=by_result.get(k,[])
        if query is not None and query not in inputs+generated:continue
        cards.append(dict(result=k,phase=p["phase"],stop=report["stop"],status=p["status"],
            finding=p["result"],extent=report["extent"],questions=inputs,formed=generated,
            review_of=marks.get("review_of",{}).get("result"),candidate="proposal" in marks,
            recheck=k in st.get("stale",{}),superseded=k in st.get("superseded",{})))
    cards.sort(key=lambda row:result_order(row["result"]))
    summary=dict(through=through,role="読者がその時点までに記録した判断。問いや候補の成立は事実の証明を兼ねない。")
    key=spec["inquiry"]
    if key is True:
        require(set(spec)<={"inquiry","through","question","offset","count"},"INQUIRY_SELECTOR")
        return dict(summary,inquiry=page_of(cards,spec))
    require(set(spec)<={"inquiry","through"} and any(card["result"]==key for card in cards),"INQUIRY_ID")
    card=next(a for a in cards if a["result"]==key)
    graph=reading_links.dependency_graph(view,st,{})[0]
    return dict(summary,card=card,original=products[key],digest=stamp(products[key]),
                questions={q:dict(record=st["questions"][q],open=q in visible)
                           for q in card["questions"]+card["formed"]},
                changes=[evt for evt in st.get("question_events",[]) if evt["id"] in card["questions"]+card["formed"]],
                dependencies=sorted(graph[key]),dependents=sorted(k for k,v in graph.items() if key in v),
                reconsidered=[k for k in st.get("rechecks",[]) if k["id"]==key])


def position_view(s,through):
    """Reader time is a prefix of committed transactions, including material received."""
    from copy import copy
    require(type(through)==int and 0<=through<=s.turn,"POSITION_TIME")
    v=copy(s)
    v.turn=through
    v.history=s.history[:through]
    v.entries={k:e for t in v.history for k,e in t["entries"].items()}
    v.docs=dict(s.seed["documents"])
    for t in v.history:v.docs.update(t["additional"])
    v.visible=v.history[-1]["visible"] if v.history else list(s.seed.get("document_order",v.docs))
    v.pending=v.history[-1]["pending"] if v.history else {}
    v.last=v.history[-1]["output"] if v.history else {}
    v.finished=bool(v.history and v.history[-1]["done"])
    v.beliefs={i:t["beliefs"] for i,t in enumerate(v.history,1)}
    return v


def lineage_page(s,spec):
    from .reading_protocol import state
    from .reading_links import dependency_graph
    v=position_view(s,spec.get("through",s.turn))
    st=state(v)
    items={k:p for k,p in st["products"].items() if p.get("row") in (21,22,23,25,30,32)
           and "interpretation" in p}
    def card(k):
        p=items[k]
        return dict(id=k,row=p["row"],scope=p["scope"],finding=p["result"],status=p["status"],
                    stop=p["interpretation"]["stop"],extent=p["interpretation"]["extent"],
                    recheck=k in st.get("stale",{}),replaced=k in st.get("superseded",{}))
    common=dict(through=v.turn,limit="明示された依存と読者の判断。利用先の一致は同じ意味や判断の確定を保証しない。")
    key=spec["lineage"]
    if key is True:
        require(set(spec)<={"lineage","through","offset","count"},"LINEAGE_SELECTOR")
        return dict(common,lineage=page_of([card(k) for k in sorted(items,key=result_order)],spec))
    require(set(spec)<={"lineage","through"} and key in items,"LINEAGE_ID")
    g=dependency_graph(v,st,{})[0]
    initial=items[key]
    return dict(common,card=card(key),original=initial,digest=stamp(initial),
                dependencies=sorted(g[key]),dependents=sorted(k for k,origins in g.items() if key in origins),
                paths=[return_page(v,dict(path=key,index=i))
                       for i in range(len(initial.get("effects",{}).get("paths",[])))],
                reconsidered=[r for r in st.get("rechecks",[]) if r["id"]==key])


def issue_page(s,spec):
    """Return one claim, its own evidence and the later uses visible at that time."""
    from .reading_protocol import state
    from .reading_links import issue_records,dependency_graph
    view=position_view(s,spec.get("through",s.turn))
    st=state(view)
    records=issue_records(view)
    ident=spec["issue"]
    def card(k,v):
        return dict(id=k,parent=v["parent"],name=v["name"],side=v["sides"][0],turn=v["turn"],
                    via=v.get("via"),stale=k in st.get("stale",{}),superseded=k in st.get("superseded",{}))
    if ident is True:
        require(set(spec)<={"issue","through","offset","count"},"ISSUE_SELECTOR")
        rows=sorted((card(k,v) for k,v in records.items()),key=lambda x:(result_order(x["parent"]),x["name"]))
        return dict(through=view.turn,issues=page_of(rows,spec))
    require(set(spec)<={"issue","through"} and ident in records,"ISSUE_ID")
    v=records[ident]
    graph=dependency_graph(view,st,{})[0]
    trace=[]
    from .full_audit import read_journal
    for i,entry in enumerate(view.history,1):
        if entry["kind"]!="TURN" or ident not in entry["activity"].get("payload",{}):continue
        events=read_journal(view.root/f"t{i:07d}")
        require(events[-1][1]==entry,"ISSUE_EVENT")
        for kind,record,_ in events:
            if kind=="I1" and ident in record["items"]:
                item=dict(turn=i,side="evaluation")
                if "return_check" in record:item["reused"]=record["return_check"]
                trace.append(item)
    return dict(through=view.turn,card=card(ident,v),record=v["record"],digest=stamp(v),
                inputs=sorted(graph[ident]),dependents=sorted(k for k,ps in graph.items()
                if ident in ps and k!=v["parent"]),transfers=trace,
                rechecks=[r for r in st.get("rechecks",[]) if r["id"]==ident],
                scope="当時の読者判断。配送、根拠への採用と内容の正しさを区別する。")


def return_page(s,n):
    if s.seed.get("fidelity",0)>=5 and type(n)==dict and {"concordance","encounters"}&n.keys():
        from .reading_evidence import concordance,encounters
        view=position_view(s,n.get("through",s.turn))
        if "encounters" in n:
            require(set(n)<={"encounters","through","hit"},"ENCOUNTER_SELECTOR")
            return encounters(view,text(n["encounters"]),n.get("hit"))
        require(set(n)<={"concordance","through","receipts"} and type(n.get("receipts",[]))==list,"CONTEXT_SELECTOR")
        return dict(concordance(view,text(n["concordance"]),n.get("receipts",[])),through=view.turn)
    if s.seed.get("fidelity",0)>=2 and type(n)==dict and "passage" in n:
        return passage_page(s,n)
    if s.seed.get("fidelity") and type(n)==dict and {"support","compare"}&n.keys():
        from .reading_evidence import page_for
        keys=set(n)-{"through"}
        require(keys in ({"support"},{"compare"}),"COMPARISON_SELECTOR")
        view=position_view(s,n.get("through",s.turn))
        if "support" in keys:
            page=page_for(view,"support."+text(n["support"]))
        else:
            require(n["compare"] is True,"COMPARISON_SELECTOR")
            page=page_for(view,"compare")
        return dict(page,through=view.turn)
    if s.seed.get("issues") and type(n)==dict and "issue" in n:return issue_page(s,n)
    if type(n)==dict and s.seed.get("lineage"):
        if s.seed["lineage"]>=2 and "through" in n and not set(n).intersection(
                ("lineage","path","belief","search","inquiry","impact")):
            # Only offer selectors whose sources are reconstructed from this prefix.
            require(len(set(n)&{"draft","versions","judgment","decision","decisions","question",
                                 "points","revision","ledger"})==1,"HISTORY_SELECTOR")
            short=position_view(s,n["through"])
            return dict(return_page(short,{k:v for k,v in n.items() if k!="through"}),through=short.turn)
        if "lineage" in n:return lineage_page(s,n)
        if "path" in n:
            require(set(n)<={"path","index","through"},"ONE_PATH_REQUEST")
            if "through" in n:
                view=position_view(s,n["through"])
                return dict(return_page(view,dict(path=n["path"],index=n["index"])),through=view.turn)
    if type(n)==dict and "inquiry" in n and s.seed.get("inquiry"):return inquiry_page(s,n)
    if type(n)==dict and "points" in n and s.seed.get("judgments",0)>=2:return point_page(s,n)
    if s.seed.get("decisions") and type(n)==dict:
        if "search" in n and s.seed.get("search"):return search_page(s,n)
        if "impact" in n and s.seed.get("relations"):return impact_page(s,n)
        if "decision" in n:
            require(set(n)=={"decision"},"ONE_HISTORY_REQUEST")
            return choice_page(s,n["decision"])
        if "decisions" in n:return choice_list(s,n)
        if "belief" in n:return belief_page(s,n)
    if type(n)==dict and "versions" in n:
        require(set(n)=={"versions"},"ONE_HISTORY_REQUEST")
        return draft_changes(s,n["versions"])
    if type(n)==dict and "judgment" in n:return reception(s,n["judgment"])
    if type(n)==dict and "draft" in n:return draft_record(s,n["draft"],occurrence=bool(s.seed.get("continuity")))
    if type(n)==dict and "question" in n:return question_history(s,n["question"])
    if type(n)==dict and "revision" in n:return lineage(s,n["revision"])
    if type(n)==dict and "ledger" in n:return ledger_page(s,n)
    if type(n)==dict:
        from .reading_protocol import state
        st=state(s)
        k=n["path"]
        i=n["index"]
        require(type(i)==int and i>=0,"PATH_NUMBER")
        p=st["products"][k]
        initial=p["effects"]["paths"][i]
        changes=[]
        latest={}
        for t,tx in enumerate(s.history,1):
            if tx["kind"]!="TURN":continue
            for v,r in tx["output"]["products"].items():
                if v not in tx["activity"]["products"] or any(
                        v in old.get("activity",{}).get("products",{}) for old in s.history[:t-1]):continue
                for h in r.get("effects",{}).get("evolution",[]):
                    if (h["previous"],h["index"])!=(k,i):continue
                    record=dict(turn=t,id=v,scope=r["scope"],effect=h["effect"],reason=h["reason"])
                    if "applies" in h:
                        record.update(relation=h["relation"],applies=h["applies"],source=h["evidence"])
                        latest.setdefault(r["scope"],{})[h["relation"]]=v
                    changes.append(record)
        pending=[x for x in [k]+[c["id"] for c in changes] if x in st.get("stale",{}) or x in st.get("superseded",{})]
        return dict(path=k,index=i,original=initial,scope=p["scope"],history=changes,recheck=pending,
                    latest_by_relation=latest,qualification="時点別の読解記録。要再検討分を確定根拠にしない")
    require(type(n)==int and 1<=n<=s.turn,"HISTORY")
    tx=s.history[n-1]
    if s.seed.get("provenance") and tx["kind"]!="TURN":
        return dict(turn=n,event=tx["kind"],instruction=tx.get("instruction"),thought=None,
                    documents=list(tx.get("registration",tx["additional"])),error=tx.get("error"),
                    **({"registration":tx["registration"],"selection":tx["visible"]}
                       if "registration" in tx else {}))
    return dict(turn=n,attempts=tx.get("attempts",[]),progress=tx.get("progress",{}),thought=tx["output"].get("thought"),beliefs=tx.get("beliefs",{}),
                question_ids=list(tx.get("activity",{}).get("questions",{})))

def peer_packet(s,cmd,sign,item):
    args=cmd["args"]
    require(args.get("blind_spot") and args.get("different_position"),"R19_DIFFERENCE")
    refs=[]
    for r in args["refs"]:
        if "request" not in r and "draft" not in r:
            refs.append(source(view(s),r))
            continue
        t=r.get("turn",0)
        require(type(t)==int and 0<=t<=s.turn and "doc" not in r,"PEER_TIME")
        if "request" in r:
            require("draft" not in r,"PEER_KIND")
            value=s.seed["request"] if not t else s.history[t-1].get("instruction")
            fragment=text(r["request"])
            kind="instruction"
        else:
            side=r["draft"]
            require(t and side in ("reading","evaluation") and s.history[t-1]["kind"]=="TURN","PEER_DRAFT")
            from .reading import x
            value=x.one_reply((s.root/f"t{t:07d}"/"response.json").read_bytes()).get("draft",{}).get(side)
            fragment=text(r["excerpt"])
            kind="draft/"+side
        require(type(value)==str and fragment in value,"MISSING_PEER_TEXT")
        position=r.get("offset",value.index(fragment))
        require(type(position)==int and position>=0 and value.startswith(fragment,position)
                and ("offset" in r or value.find(fragment,position+1)<0),"AMBIGUOUS_PEER_TEXT")
        at=len(value[:position].encode())
        refs.append(dict(kind=kind,turn=t,text=fragment,begin=at,end=at+len(fragment.encode()),
                         edition=sha(value.encode()),evidence=False))
    require(refs,"R19_EMPTY")
    packet=dict(task=sign["question"],proposition=text(args["proposition"]),material=refs,
                test=text(args["different_position"]),id=item,origin=s.head)
    return dict(packet=packet,challenge=stamp(packet),status="AWAITING_SEPARATE_SEAT",weight=0)

def peer_input(s,raw):
    from .reading_protocol import state
    item=raw["id"]
    opening=state(s)["products"][item]
    require(opening.get("mode")=="externalize" and raw["challenge"]==opening["result"]["challenge"],"SEAT_ORIGIN")
    require(item not in state(s).get("resolved_seats",{}) and not any(tx.get("peer",{}).get("id")==item for tx in s.history),"STALE_SEAT")
    require(raw["seat"]!="self" and raw["position"]!=raw["seat"] and type(raw["observations"])==list,"POSITION")
    text(raw["seat"]);text(raw["position"])
    for note in raw["observations"]:
        text(note["candidate"]);text(note["difference"])
        require(any(text(note["excerpt"]) in r["text"] for r in opening["result"]["packet"]["material"]),"UNSEEN_BY_SEAT")
    return dict(id=item,challenge=raw["challenge"],seat=raw["seat"],position=raw["position"],
                observations=raw["observations"],weight=0,provenance="operator supplied; identity not certified")

def outstanding(s,st):
    return {tx["peer"]["id"]:tx["peer"] for tx in s.history if tx.get("peer") and
            tx["peer"]["id"] not in st.get("resolved_seats",{})}

def check_peer(s,st,item):
    k=item["id"]
    from .reading_links import usable
    p=outstanding(s,st)[k]
    require(len(item["responses"])==len(p["observations"]),"R19_OMITTED")
    accepted=[]
    for i,(obs,res) in enumerate(zip(p["observations"],item["responses"])):
        require(i==res["index"] and res["status"] in ("supported","rejected","unresolved","irrelevant"),"SEAT_DISPOSITION")
        text(res["why"])
        sources=[]
        for ref in res.get("refs",[]):
            if "statement" in ref:
                n=ref["statement"]
                material=st["products"][k]["result"]["packet"]["material"]
                require(type(n)==int and 0<=n<len(material) and material[n].get("evidence") is False
                        and text(ref["excerpt"]) in material[n]["text"] and res.get("scope")=="wording",
                        "STATEMENT_SCOPE")
                sources.append(dict(statement=n,receipt=stamp(material[n]),excerpt=ref["excerpt"],kind=material[n]["kind"]))
            elif "result" in ref:
                key=ref["result"]
                require(st["products"].get(key,{}).get("mode")!="externalize","R19_SELF_SUPPORT")
                usable(st,[key])
                if key in s.entries:
                    from .reading_ops import project
                    ex=project(s.entries[key])
                    require(ex["op"]=="return" and any(x["state"]=="RETURNED" for x in ex["result"]["ranges"]),"NO_RETURN")
                    sources.append(dict(result=key,receipt=ex["receipt"]))
                else:
                    ex=st["products"][key]
                    require(ex.get("mode") in ("fetch","locate") and (ex.get("mode")=="fetch" or ex["result"]["hits"]),"R19_SELF_SUPPORT")
                    sources.append(dict(result=key,receipt=stamp(ex)))
            else:sources.append(source(view(s),ref))
        if "repair" in res:
            j=res["repair"]
            require(res.get("scope")=="wording" and res["status"]=="supported" and type(j)==int and
                    any(a["statement"]==j and a["kind"].startswith("draft/") for a in sources),"REPAIR_TARGET")
        if res.get("scope")=="wording":
            require(all("statement" in a for a in sources) and
                    any(a["kind"]=="instruction" for a in sources) and
                    any(a["kind"].startswith("draft/") for a in sources),"MISSING_COMPARAND")
        if res["status"] in ("supported","rejected"):require(sources,"R19_SELF_SUPPORT")
        accepted.append(dict(candidate=obs["candidate"],response=res,sources=sources))
    return dict(id=k,peer=stamp(p),observations=accepted,weight=0)
