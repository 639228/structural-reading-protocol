"""Verify original evidence and reconstruction, independent of the effect producer."""
from .material_contract import require
from .text_evidence import stamp,bind
from .reading_ops import project,source
from . import reading_sources as lib

def verify_alignment(p):
    a=p["original"]["text"];b=p["current"]["text"]
    i=j=0
    for part in p["alignment"]:
        u,v=part["left"];x,y=part["right"]
        left=a[u:v];right=b[x:y]
        expected="insert" if not left else "delete" if not right else "equal" if left==right else "replace"
        require((u,x)==(i,j) and 0<=u<=v<=len(a) and 0<=x<=y<=len(b) and (left or right) and
                (part["before"],part["after"],part["op"])==(left,right,expected),"ALIGNMENT")
        i,j=v,y
    require(i==len(a) and j==len(b) and p["verbatim"]==(a==b),"PAIR_INCOMPLETE")


def audit_weighing(s,prior,p):
    o=p["interpretation"]; refs=p["basis"]
    rec=p["effects"]["weighing"]
    sign=prior["active"][p["start"]]["sign"]
    expected=dict(at=s.turn+1,claim=o.get("hypothesis",sign["question"]),strength=o["status"],
        support=list(map(stamp,refs)),expectations={k:o[k] for k in ("prediction","falsifier") if k in o})
    require(expected["claim"].strip() and all(v.strip() for v in expected["expectations"].values()),"EMPTY_HYPOTHESIS")
    step=o.get("revisit")
    if step:
        key=step["parent"]
        old=prior["products"][key]
        require(key in [z.get("result") for z in refs] and old["row"] in {35,36,37} and
                old["scope"]==p["scope"] and old["interpretation"]["stop"]=="resolved" and
                step["delta"].strip() and step["retained"].strip() and step["grounds"],"MISSING_HISTORY")
        facts=[]
        for spec in step["grounds"]:
            i=spec["basis"]
            require(type(i)==int and 0<=i<len(refs) and spec["relation"].strip(),"UPDATE_SOURCE")
            z=refs[i]; k=z.get("result")
            item=dict(basis=i,pin=stamp(z),relation=spec["relation"])
            if k is None:
                require("source" in z,"NEED_SOURCE")
                from .reading_review import verify_timing
                item.update(verify_timing(s,z))
            elif k in s.entries:
                entry=s.entries[k]
                require(entry["scope"]==p["scope"],"FUTURE_SUBJECT")
                if entry["op"]=="return":
                    item.update(receipt=entry["turn"],lookup=z["witness"])
                else:
                    result=project(entry)["result"];path=spec["path"]
                    require(entry["op"]=="observe" and result["model"]=="paths" and
                        result["basis"]==dict(id=key,reading=old["result"],digest=stamp(old)) and
                        path in result["changed"],"FUTURE_BASIS")
                    v=result["paths"][path]
                    item.update(path=path,expected=v["opened"]["expected"],encounter=v["changes"][-1])
            else:
                require(prior["products"][k]["mode"]=="fetch","NOT_A_RECEIPT")
                item["lookup"]=z["witness"]
            facts.append(item)
        expected.update(parent=key,earlier=stamp(old),delta=step["delta"],retained=step["retained"],evidence=facts)
    require(expected==rec,"REWRITTEN_WEIGHT")

def audit_layers(s,st,keys,side,payload):
    if s.seed.get("relations",0)<5:return
    for key in keys:
        if key in st["products"]:
            origin=st["products"][key]["side"]
        else:
            tx=s.history[s.entries[key]["turn"]-1]
            require(key in tx["entries"],"LOST_ORIGIN")
            origin=tx["activity"]["layer"]
        require(side==origin or (side=="evaluation" and origin=="reading" and key in payload),"LAYER_BYPASS")


def audit_word(material,spec):
    j=spec["basis"]
    require(type(j)==int and 0<=j<len(material),"WORD_BASIS")
    src=material[j]
    token=spec["words"]
    require(type(token)==str and token.strip(),"WORD_TEXT")
    body=src["text"]
    at=spec.get("offset",body.index(token))
    require(type(at)==int and at>=0 and body[at:at+len(token)]==token and
            ("offset" in spec or body.find(token)==body.rfind(token)),"WORD_OFFSET")
    left=src["begin"]+len(body[:at].encode())
    return dict(text=token,begin=left,end=left+len(token.encode()),edition=src["edition"],source=src["source"])


def audit_receipt(s,item,spec,ref):
    require(set(spec)<=set(("result","observation","citation","fragment","at_byte","from_doc")) and
            ("observation" in spec)!=("citation" in spec),"OWNER_SELECTION")
    receipt=ref["selection"]
    if "citation" in spec:
        pos=spec["citation"]
        require(type(pos)==int and pos in range(len(item["sources"])),"OWNER_POSITION")
        q=item["sources"][pos]
        expected=dict(citation=pos,digest=stamp(q))
    else:
        require(item["op"]=="obligations","OWNER_RECORD")
        rows=item["result"]["product"]["record"]
        selected=[r for r in rows if r["id"]==spec["observation"]]
        require(len(selected)==1,"OWNER_OBSERVATION")
        row=selected[0]
        q=row["quote"]
        expected=dict(observation=row["id"],role=row["role"],digest=stamp(row))
    require(stamp(expected)==stamp(receipt) and q in item["sources"] and
            set(q)==set(("text","source","begin","end","edition")),"OWNER_EVIDENCE")
    bind({q["source"]:s.docs[q["source"]]["body"]},q)
    return [q]


def audit_positions(prior,refs,material,o,z):
    def stated(x):return isinstance(x,str) and x.strip()
    raw=o["qualifications"]
    require(isinstance(raw,list) and raw and "ownership" not in o and "ownership" not in z,"POSITION_SHAPE")
    expected=[]
    for a in raw:
        data=a["aspects"]
        require(stated(a["subject"]) and stated(a["grounds"]) and isinstance(data,dict) and
                any(k in data for k in ("own","understanding","transformation","use")) and
                all(stated(k) and (v is None or isinstance(v,bool) or stated(v)) for k,v in data.items()),"POSITION_FIELDS")
        ids=a["basis"]
        require(type(ids)==list and ids and all(type(j) is int and 0<=j<len(refs) for j in ids),"POSITION_INPUT")
        x=dict(subject=a["subject"],grounds=a["grounds"],aspects=data,evidence=list(map(lambda n:stamp(refs[n]),ids)),routes=[])
        if "utterance" in a:x["anchor"]=audit_word(material,a["utterance"])
        if data.get("own") is True:require(stated(a.get("connection")) and a.get("experience"),"POSITION_EXPERIENCE")
        if "connection" in a:
            require(stated(a["connection"]),"POSITION_LINK")
            x["connection"]=a["connection"]
        if {"experience","connection"} & a.keys():
            ids=a.get("experience",[])
            require(type(ids)==list and all(type(n)==int and 0<=n<len(material) and material[n] for n in ids),"POSITION_SPAN")
            x["experience"]=[material[n] for n in ids]
        require(type(a.get("routes",[]))==list,"POSITION_ROUTES")
        for r in a.get("routes",[]):
            i=r["basis"]
            require(type(i)==int and 0<=i<len(refs) and "kind" not in refs[i] and stated(r["relation"]),"POSITION_REFERENCE")
            key=refs[i]["result"]
            old=prior["products"][key]
            field={22:"voice",30:"path"}[old["row"]]
            require(set(r).intersection(("voice","path"))=={field} and type(r[field])==int and r[field]>=0,"POSITION_SOURCE")
            x["routes"].append(dict(parent=key,kind=field,index=r[field],digest=stamp(old),
                    record=old["effects"][field+"s"][r[field]],relation=r["relation"]))
        expected.append(x)
    require(stamp(expected)==stamp(z["qualifications"]),"POSITION_TRACE")


def audit_via(prior,material,refs,path,m,enabled=False):
    require(("via" in path)==("via" in m),"PATH_LINK_COUNT")
    if "via" not in m:return set()
    require(type(m["via"])==list and len(m["via"])==len(path["via"])>0,"PATH_LINK_COUNT")
    marks=set()
    for raw,v in zip(m["via"],path["via"]):
        i=raw["basis"]
        require(type(i)==int and 0<=i<len(refs) and type(raw["relation"])==str and raw["relation"].strip(),"LINK_INPUT")
        if enabled and "qualification" in raw:
            j=raw["qualification"]
            k=refs[i]["result"]
            prev=prior["products"][k]
            require(type(j)==int and j>=0 and prev["row"]==32 and "kind" not in refs[i]
                    and not set(raw).intersection(("voice","words","offset")),"POSITION_INDEX")
            rec=prev["effects"]["qualifications"][j]
            expected=dict(parent=k,digest=stamp(prev),position=rec,qualification=j,anchor=rec["anchor"],
                          status=prev["status"],stop=prev["interpretation"]["stop"])
        elif "voice" in raw:
            k=refs[i]["result"]
            j=raw["voice"]
            prev=prior["products"][k]
            require(type(j)==int and j>=0 and prev["row"]==22 and "kind" not in refs[i]
                    and "offset" not in raw and "words" not in raw,"VOICE_INDEX")
            rec=prev["effects"]["voices"][j]
            expected=dict(parent=k,digest=stamp(prev),position=rec,voice=j,anchor=rec["anchor"])
        else:expected=dict(anchor=audit_word(material,raw))
        require(stamp(v)==stamp(dict(expected,relation=raw["relation"])),"PATH_POSITION_LINK")
        q=expected["anchor"]
        marks.add((q["edition"],q["begin"],q["end"]))
    return marks


def verify_distinctions(prior,p,managed=False,scoped=False):
    data=p["interpretation"]
    refs=p["basis"]
    r=p["row"]
    def stated(v):return type(v)==str and bool(v.strip())
    virtual=r in (34,50) or "change" in data
    if virtual:
        require(p["world"]=="conditional" and p["fact"] is False and p["status"]!="fact","VIRTUAL_FACT")
    if data["stop"] in ("unknown","inaccessible"):
        require(p["status"] not in ("fact","verified"),"UNRESOLVED_WHOLE")
    else:require(refs,"MISSING_INSPECTION")
    require(("points" in data)==("points" in p) and ("draw" in data)==("draw" in p),"POINT_FIELDS")
    affected=set()
    if scoped:
        for i,ref in enumerate(refs):
            prev=prior["products"].get(ref.get("result"),{})
            names=[v["name"] for v in data.get("draw",[]) if v["basis"]==i]
            inherited=(any(prev["points"][n]["conditional"] for n in names) if names else
                       bool(prev.get("conditional_basis")))
            if inherited or prev.get("fact") is False or ref.get("qualification",{}).get("conditional"):
                affected.add(i)
        require(("conditional_basis" in p)==bool(affected) and
                stamp(p.get("conditional_basis",[]))==stamp(sorted(affected)),"CONDITIONAL_LINEAGE")
        if affected and p["status"]=="fact":require(any("source" in q for q in refs),"CONDITIONAL_TRANSFER")
    if "points" in data:
        expected={}
        for name,part in data["points"].items():
            require(stated(name) and all(stated(part[k]) for k in ("strength","extent","statement")) and
                    ("limit" not in part or stated(part["limit"])),"POINT_WORDS")
            take=part["basis"]
            require(type(take)==list and take and all(type(j)==int and j in range(len(refs)) for j in take)
                    and len(set(take))==len(take),"POINT_INDEX")
            qualified=virtual or bool(affected.intersection(take))
            for j in take:
                key=refs[j].get("result")
                if key in prior["products"] and prior["products"][key].get("fact") is False:qualified=True
                if refs[j].get("qualification",{}).get("conditional"):qualified=True
            for link in ([] if scoped else data.get("draw",[])):
                pos=link["basis"]
                if type(pos)==int and 0<=pos<len(refs) and any(refs[i].get("result")==refs[pos].get("result") for i in take):
                    if prior["products"][refs[pos]["result"]]["points"][link["name"]]["conditional"]:qualified=True
            expected[name]={"basis":[stamp(refs[i]) for i in take],"extent":part["extent"],
                "statement":part["statement"],"strength":part["strength"],"limit":part.get("limit"),
                "stop":data["stop"],"phase":p["phase"],"conditional":qualified,"authority":"reader"}
        require(stamp(expected)==stamp(p["points"]),"POINT_BINDING")
    if "draw" in data:
        require(type(data["draw"])==list and len(p["draw"])==len(data["draw"]),"POINT_COUNT")
        for item,received in zip(data["draw"],p["draw"]):
            j=item["basis"]
            require(type(j)==int and 0<=j<len(refs) and set(refs[j])=={"result","hash","status"}
                    and stated(item["use"]),"POINT_SELECTION")
            k=refs[j]["result"]
            old=prior["products"][k]
            if old["points"][item["name"]]["conditional"] and p["status"]=="fact":
                require(any("source" in q for q in refs),"CONDITIONAL_TRANSFER")
            require(k not in prior.get("stale",{}) and k not in prior.get("superseded",{}) and
                    stamp(received)==stamp(dict(parent=k,digest=stamp(old),name=item["name"],
                        qualification=old["points"][item["name"]],use=item["use"])),"POINT_TRANSFER")
    if data["stop"]!="resolved" or p["phase"]!="full":
        require(("effects" in p)==managed,"UNFINISHED_EFFECTS")
        return
    z=p.get("effects",{})
    if r==3:
        fields={"observed","inferred"} & data.keys()
        require(fields and all(stated(data[k]) for k in fields|{"proposition","strength"}),"OBSERVATION_OR_INFERENCE")
    if r==31:
        value=z["contrast"]
        require(value["adopted"] is data["adopt"] and
            ((type(data["adopt"])==bool and "pending" not in value) or
             (data["adopt"] is None and stated(data["pending"]) and value["pending"]==data["pending"])),"THEORY_SCOPE")
    if r==36:
        keys={"residual","residual_review"} & data.keys()
        require(len(keys)==1 and stated(data["preserved"]) and all(stated(data[k]) for k in keys) and
                z["overall"]=={k:data[k] for k in keys},"OVERALL_RESIDUAL")
    if r in (47,48,54):
        axes={47:{"surface","derived","interaction"},48:{"preserved","lost","function"},54:{"marker","gap","function"}}[r]
        if "assessment" in data:
            require(stated(data["assessment"]) and (r==48 or ("surface" if r==47 else "marker") in data)
                    and z["assessment"]==dict(statement=data["assessment"],basis=list(map(stamp,refs))),"ASSESSMENT_BINDING")
            axes.intersection_update(data)
        else:require("assessment" not in z,"EXTRA_ASSESSMENT")
        require(all(stated(data[k]) for k in axes),"MISSING_AXIS")
    if r==55:
        cases=data.get("counterexamples",[])
        require(stated(data["search"]) and stated(data["strength"]),"CHALLENGE_SCOPE")
        if not cases:require(not data.get("refuted") and not {"strongest","priority_review"}&data.keys(),"EMPTY_CHALLENGE")
        else:
            require(all(type(v["basis"])==int and 0<=v["basis"]<len(refs) and
                        stated(v["challenge"]) and stated(v["consequence"]) for v in cases),"CHALLENGE_ORIGIN")
            if "priority_review" in data:
                require(stated(data["priority_review"]) and "strongest" not in data,"CHALLENGE_PRIORITY")
            else:
                require(type(data["strongest"])==int and 0<=data["strongest"]<len(cases)
                        and stated(data["why"]),"CHALLENGE_PRIORITY")


def audit_reread(s,prior,task):
    """Check the historical reading, the occurrence and accessibility on the new turn."""
    args=task["args"]
    require("retrieval" not in args and args["reread"] and len(args["reread"])==len(task["reread"]),"REREAD_BINDING")
    for spec,pair in zip(args["reread"],task["reread"]):
        t=pair["turn"]
        span=pair["passage"]
        require(type(t)==int and 1<=t<=s.turn and pair["origin"]==spec,"REREAD_TIME")
        if "result" in spec:
            require(set(spec) in ({"result","basis"},{"result","segment"}),"REREAD_SELECTOR")
            k=spec["result"];p=prior["products"][k]
            require(p["side"]=="reading" and k.startswith(f"p{t}.") and
                    s.history[t-1]["output"]["products"][k]==p,"REREAD_READING")
            if "basis" in spec:
                i=spec["basis"];old=p["basis"][i];then=p["result"]
            else:
                i=spec["segment"];segment=p["sequence"][i];old=segment["span"];then=segment["delta"]
            require(type(i)==int and i>=0 and old==span and
                    pair["then"]==dict(reading=then,qualification=p["status"],record=stamp(p)),"REREAD_SOURCE")
        else:
            tx=s.history[t-1]
            require(type(spec["turn"])==int and tx["kind"]=="TURN" and "doc" in spec,"REREAD_SELECTOR")
            edition,a,b=tx["exposure"][span["source"]]
            require(t==spec["turn"] and edition==span["edition"] and a<=span["begin"]<span["end"]<=b and
                    lib.revisit(s,spec)==span and pair["then"]==dict(reading=tx["output"]["thought"],
                    qualification="reader report at exposure",record=stamp(tx["output"])),"REREAD_EXPOSURE")
        require(source(lib.view(s),lib.for_reread(s,dict(doc=span["source"],begin=span["begin"],stop=span["end"])))==span,
                "REREAD_COORDINATES")


def check_product(s,prior,product,payload):
    o=product["interpretation"]
    row=product["row"]
    refs=product["basis"]
    require(product["result"]==o["finding"] and product["status"]==o["status"],"REWRITTEN_OBSERVATION")
    require(len(refs)==len(o.get("refs",[])),"BASIS_COUNT")
    audit_layers(s,prior,[q["result"] for q in refs if "result" in q and q.get("kind")!="claim"],product["side"],payload)
    material=[]
    for spec,ref in zip(o.get("refs",[]),refs):
        src=None
        by_entry=s.seed.get("lineage",0)>=2 and bool(set(spec)&{"observation","citation"})
        if by_entry:require(spec.get("result") in s.entries and "claim" not in spec,"RECEIPT_ONLY")
        if "claim" in spec and s.seed.get("relations",0)>=2:
            from .reading_links import claims
            k=spec["claim"]
            origin=dict(claims(s))[k]
            if s.seed.get("judgments",0)>=2:
                require(("qualification" in ref)==("parent" in origin) and
                        stamp(ref.get("qualification"))==stamp(origin["record"].get("qualification") if "parent" in origin else None),
                        "POINT_CLAIM")
            b=origin["record"][ref["field"]].encode()
            require(ref["kind"]=="claim" and ref["turn"]==origin["turn"] and ref["hash"]==stamp(origin) and
                    ref["result"]==k and spec["excerpt"]==ref["text"] and
                    0<=ref["begin"]<ref["end"]<=len(b) and
                    b[ref["begin"]:ref["end"]]==ref["text"].encode(),"CLAIM_TEXT")
            if "offset" in spec:
                require(len(b[:ref["begin"]].decode())==spec["offset"],"CLAIM_OFFSET")
            if product["side"]=="reading":require(origin["sides"]==["reading"],"I3")
            else:require(k in payload or origin["sides"]==["evaluation"],"CLAIM_GATE")
        elif "result" in spec:
            k=spec["result"]
            witness=ref.get("witness")
            ref={name:v for name,v in ref.items() if name!="witness"}
            if k in s.entries:
                item=project(s.entries[k])
                if by_entry:
                    selected=audit_receipt(s,item,spec,ref)
                    ref={name:value for name,value in ref.items() if name!="selection"}
                require(ref==dict(result=k,hash=stamp(item),scope=s.entries[k]["scope"]),"OWNER_BASIS")
            else:
                earlier=prior["products"][k]
                require(ref==dict(result=k,hash=stamp(earlier),status=earlier["status"]) and
                        earlier.get("mode")!="externalize","READER_BASIS")
                if earlier.get("mode")=="fetch":src=earlier["result"]["quote"]
                if earlier.get("mode")=="locate" and len(earlier["result"]["hits"])==1:src=earlier["result"]["hits"][0]
            if by_entry or {"range","fragment","at_byte","from_doc"} & spec.keys():
                if "from_doc" in spec:require(spec.get("fragment") and spec["from_doc"].strip(),"WITNESS_DOC")
                if "at_byte" in spec:require(type(spec["at_byte"])==int and spec.get("fragment"),"WITNESS_OFFSET")
                if by_entry:choices=selected
                elif k in s.entries:
                    choices=[x for x in item["result"]["ranges"] if x["state"]=="RETURNED" and
                             x["id"]==spec.get("range",x["id"])]
                else:
                    choices=([earlier["result"]["quote"]] if earlier.get("mode")=="fetch" else earlier["result"]["hits"])
                hits=[]
                for c in choices:
                    if "from_doc" in spec and c["source"]!=spec["from_doc"]:continue
                    frag=spec.get("fragment",c["text"]).encode()
                    buf=c["text"].encode()
                    place=buf.find(frag)
                    while place>=0 and frag:
                        if spec.get("at_byte",c["begin"]+place)==c["begin"]+place:
                            hits.append((c["edition"],c["source"],c["begin"]+place,frag))
                        place=buf.find(frag,place+1)
                require(witness and hits==[(witness["edition"],witness["source"],witness["begin"],witness["text"].encode())] and
                        witness["end"]==witness["begin"]+len(hits[0][-1]),"WITNESS_OUTSIDE_RECEIPT")
                src=witness
            else:require(witness is None,"EXTRA_WITNESS")
        elif "doc" in spec:
            src=source(lib.view(s),spec)
            require(src==ref,"ALTERED_BASIS")
        elif "request" in spec:
            originals=[s.seed["request"]]+[z["instruction"] for z in s.history if z.get("instruction")]
            require(ref["text"]==spec["request"] and any(v.count(ref["text"])==1 for v in originals),"MISSING_REQUEST")
        elif "turn" in spec:
            require(ref["turn"]==spec["turn"] and 0<ref["turn"]<=s.turn and ref["text"]==spec["excerpt"] and
                    ref["text"] in s.history[ref["turn"]-1]["output"]["thought"],"FALSE_MEMORY")
        else:raise ValueError("NO_REF")
        material.append(src)
    if any(ref.get("kind")=="claim" for ref in refs):
        require(o["status"]!="fact" or any("source" in r or
                ("result" in r and r.get("kind")!="claim") for r in refs),"NO_FACT_TRANSFER")
    if 46<=row<=57:
        require(product["side"]=="evaluation" and payload and all(q.get("result") in payload or q.get("kind")=="claim" or
            prior["products"].get(q.get("result"),{}).get("side")=="evaluation" for q in refs),"EVALUATION_BASIS")
    if s.seed.get("fidelity",0)>=4 and row==39:
        task=prior["active"][product["start"]]
        if "retrieval" in task["args"]:
            from .reading_review import inspect_transition
            inspect_transition(s,task["sign"],task["args"],product.get("scope_change"))
        else:require("scope_change" not in product,"UNBOUND_SCOPE")
    if s.seed.get("search"):
        counted=(row==14 and o["stop"]=="resolved" and product["phase"]=="full" and
                 prior["active"][product["start"]]["args"].get("literal") is True)
        require(("counted" in product)==counted,"COUNT_AUTHORITY")
        if counted:
            ids=[q["result"] for q in refs if prior["products"].get(q.get("result"),{}).get("mode")=="locate"]
            k=o.get("search",ids[0] if len(ids)==1 else None)
            require(k in ids and o["criterion"].strip() and o["population"].strip() and "change" not in o,"COUNT_SCOPE")
            proof=lib.bind_literal(s,prior["products"][k],o["literal"])
            require(stamp(product["counted"])==stamp(dict(search=k,extent=proof,kind="exact spelling only")),"COUNT_BINDING")
    managed=(row==37 and s.seed.get("inquiry") and bool(
             {"agenda","reframe","proposal","review_of","positions","findings"} & o.keys()))
    if s.seed.get("issues"):
        if row==37 and "retention" in o:managed=True
        if row==51 and {"performance","demonstration","demonstrated"} & o.keys():managed=True
        if row==53 and {"previous","grounds_by_issue","families","inherit_issue"} & o.keys():managed=True
    partial=bool(s.seed.get("lineage") and row==32 and "qualifications" in o)
    current=s.seed.get("fidelity",0)>=4
    if current and row==23 and product["phase"]=="full" and o["stop"] in ("unknown","inaccessible"):
        managed=bool({"via_fetch","chain","stations","steps","source_note","medium","external_check","direct_receipt"} & set(o))
    if current:
        expect=row==23 and (managed or (o["stop"]=="resolved" and product["phase"]=="full"))
        require(("transmission" in product)==expect,"ROUTE_STATE")
    if s.seed.get("judgments"):verify_distinctions(prior,product,managed or partial,s.seed.get("issues",0)>=2)
    if partial:require(set(product.get("effects",{}))=={"qualifications"},"POSITION_ONLY")
    if managed:require(product["phase"]=="full" and o["stop"] in ("resolved","unknown","inaccessible"),"INQUIRY_PHASE")
    if s.seed.get("lineage") and row in (22,32):
        marks=product.get("effects",{})
        require(("qualifications" in marks)==(row==32 and "qualifications" in o),"POSITION_LOST")
        if "qualifications" in marks:
            require(product["phase"]=="full" and o["stop"] in ("resolved","unknown","inaccessible"),"POSITION_PHASE")
            audit_positions(prior,refs,material,o,marks)
        elif product["phase"]=="full" and o["stop"]=="resolved":
            require(("ownership" in marks)==("ownership" in o) and (row==22 or "ownership" in o),"OWNERSHIP_LOST")
            if "ownership" in o:
                a=o["ownership"]
                require(isinstance(o["speaker"],str) and o["speaker"].strip() and
                        any(k in a for k in ("use","understanding","transformation","own")) and
                        ("own" not in a or type(a["own"])==bool or a["own"]=="unknown") and
                        stamp(marks["ownership"])==stamp(dict(speaker=o["speaker"],aspects=a,
                        origin=o.get("originator"),inferred=True)),"VOICE")
                if a.get("own") is True:
                    j=a["basis"]
                    require(type(j)==int and 0<=j<len(material) and material[j] and a["connection"].strip(),"EXPERIENTIAL_EVIDENCE")
    if not managed and (o["stop"]!="resolved" or product["phase"]!="full"):return
    z=product.get("effects",{})
    if row==39 and s.seed.get("inquiry"):
        task=prior["active"][product["start"]]
        require(("revision" in product)==("reread" in task["args"]),"REREAD_REQUIRED")
        if "revision" in product:
            require(all(pair["passage"] in refs for pair in task["reread"]) and
                    o["occasion"].strip() and o["relation"].strip() and
                    product["revision"]==dict(earlier=task["reread"],after=product["result"],
                    strength=o["status"],occasion=o["occasion"],relation=o["relation"]),"REVISION_BINDING")
        elif task["args"].get("important",True):
            k=task["args"]["retrieval"]
            require(s.entries[k]["op"]=="return" and (s.seed.get("fidelity",0)>=4 or s.entries[k]["scope"]==product["scope"])
                    and any(v.get("result")==k for v in refs) and any(r["state"]=="RETURNED"
                        for r in project(s.entries[k])["result"]["ranges"]),"RETURN_BINDING")
    if "change" in o or row in (34,50):
        require(product["world"]=="conditional" and product["fact"] is False and o["status"]!="fact","VIRTUAL_FACT")
    if "edit" in o:
        v=z["variant"]; a=o["edit"]; b=material[a["basis"]]
        i=v["offset"]; left=a["before"]; right=a["after"]
        if s.seed.get("witness"):
            require(type(i)==int and 0<=i<=len(b["text"]) and b["text"].startswith(left,i) and
                    ("offset" in a or b["text"].find(left)==b["text"].rfind(left)),"EDIT_OCCURRENCE")
        require(v["source"]==b and v["fact"] is False and left!=right and i==a.get("offset",b["text"].find(left)) and
                v["revised"][i:i+len(right)]==right and v["revised"][:i]+left+v["revised"][i+len(right):]==b["text"] and
                stamp(b["text"])==v["restored"],"UNRESTORABLE")
    if row==48 and "sensitivity" in o:
        trials=z["sensitivity"]
        require(trials and o["status"]!="fact" and len(trials)==len(o["sensitivity"]),"COMPRESSION_LOSS")
        for rec,x in zip(trials,o["sensitivity"]):
            require(all(type(x[a])==int and x[a]>=0 for a in ("variant","path","index")),"COMPRESSION_INDEX")
            name=refs[x["path"]]["result"]
            key=refs[x["variant"]]["result"]
            product0=payload[key]
            require(product0["row"]==34 and product0["fact"] is False and payload[name]["row"]==30,"FALSE_TRIAL")
            original=payload[name]["effects"]["paths"][x["index"]]
            alt=product0["effects"]["variant"]
            src=alt["source"]
            cmd=product0["interpretation"]["edit"]
            l=alt["offset"]
            cut=src["begin"]+len(src["text"][:l].encode())
            end=cut+len(cmd["before"].encode())
            direct=(src["edition"],src["source"])==(original["edition"],original["source"]) and (
                original["begin"]<=cut<=original["end"] if cut==end else
                max(original["begin"],cut)<min(original["end"],end))
            if not direct:
                b=x["bridge"]
                require(b["reason"].strip() and b["original"].strip() and b["route"].strip() and
                        b["original"] in src["text"] and b["route"] in original["witness"],"FALSE_BRIDGE")
            require(rec==dict(variant=key,path=name,index=x["index"],source=stamp(src),original=stamp(original),
                        altered=[cut,end],revised=stamp(alt["revised"]),direct=direct,
                        link=x["link"],impact=x["impact"],bridge=x.get("bridge"),world="conditional"),"COMPRESSION_ROUTE")
    elif "sensitivity" in z:raise ValueError("UNREQUESTED_TRIAL")
    if row==23 and current:
        declared={}
        for ref in refs:
            k=ref.get("result")
            prev=prior["products"].get(k,{})
            if prev.get("mode")=="fetch":
                m=prev["result"]
                declared[k]=dict(route=[m["origin"]]+m["via"],medium=m["medium"],
                                 third_party=m["third_party"],manifest=m["manifest"])
        axes={k:o[k] for k in ("direct_receipt","external_check","source_note") if k in o}
        require((refs or o["stop"]!="resolved") and all(type(o[k])==str and o[k].strip() for k in set(o)&
                {"medium","recipient","direct_receipt","external_check","source_note"}),"ROUTE_AXES")
        info=dict(registered=declared,assessed=axes,stop=o["stop"])
        if "via_fetch" in o:
            v=declared[o["via_fetch"]]
            require("stations" not in o and o.get("medium",v["medium"])==v["medium"],"FETCH_MEDIUM")
            o=dict(o,chain=o.get("chain",v["route"]+[o["recipient"]]),medium=v["medium"])
        require("steps" not in o or "stations" in o,"STEPS_WITHOUT_ROUTE")
        if "chain" in o:
            require(type(o["chain"])==list and o.get("recipient",o["chain"][-1])==o["chain"][-1],"RELAY_END")
            info.update(chain=o["chain"],medium=o["medium"])
            o=dict(o,recipient=o["chain"][-1],direct_receipt=o.get("direct_receipt"),
                   external_check=o.get("external_check"),steps=o.get("steps",[]))
        else:
            require("stations" not in o and "relay" not in z and (axes or "medium" in o),"NO_SOURCE_RELATION")
            if "medium" in o:info["medium"]=o["medium"]
            for rec in declared.values():
                require(o.get("medium",rec["medium"])==rec["medium"] and
                    (len(rec["route"])==1 or o.get("direct_receipt")!="yes") and
                    (rec["third_party"]=="verified" or o.get("external_check")!="verified"),"RELAY_LIMITS")
        require(product["transmission"]==info,"ROUTE_SOURCE")
    if row==23 and (not current or "chain" in o):
        nodes=o["chain"]
        require(len(nodes)>=2 and all(isinstance(k,str) and k.strip() for k in nodes),"MISSING_RELAY")
        if "stations" not in o:
            require("relay" not in z,"EXTRA_RELAY")
            for ref in refs:
                prev=prior["products"].get(ref.get("result"),{})
                if prev.get("mode")=="fetch":
                    data=prev["result"]
                    require(nodes==[data["origin"],*data["via"],o["recipient"]] and o["medium"]==data["medium"]
                        and (not data["via"] or o["direct_receipt"]!="yes")
                        and (data["third_party"]=="verified" or o["external_check"]!="verified"),"RELAY_ATTRIBUTION")
        else:
            record=z["relay"]
            require(len(nodes)==len(o["stations"])==len(record["stations"]) and nodes[-1]==o["recipient"]
                and not o.get("author_from_difference") and (len(nodes)==2 or o["direct_receipt"]!="yes"),"RELAY_DRIFT")
            places=[]
            seen=set()
            for i,raw in enumerate(o["stations"]):
                expected=dict(node=nodes[i])
                if "basis" in raw:
                    j=raw["basis"]
                    require(type(j)==int and 0<=j<len(material) and material[j],"RELAY_REFERENCE")
                    seen.add(j)
                    places.append(i)
                    expected.update(basis=j,span=material[j])
                    parent=prior["products"].get(refs[j].get("result"),{})
                    if parent.get("mode")=="fetch":
                        data=parent["result"]
                        if current:require(raw.get("medium",data["medium"])==data["medium"],"RELAY_MEDIUM")
                        route=[data["origin"]]+data["via"]
                        require(nodes[:i+1][-len(route):]==route and
                            (data["third_party"]=="verified" or o["external_check"]!="verified"),"RELAY_SOURCE")
                        expected.update(medium=data["medium"],declared=route,manifest=data["manifest"],third_party=data["third_party"])
                    else:expected["medium"]=raw.get("medium",o["medium"])
                else:
                    require(set(raw)=={"missing"} and raw["missing"].strip(),"RELAY_MISSING")
                    expected["missing"]=raw["missing"]
                require(record["stations"][i]==expected,"RELAY_SITE")
            single=current and (o["stop"]!="resolved" or "steps" not in product["interpretation"])
            require(type(o["steps"])==list and len(places)-1==len(record["intervals"])==len(o["steps"])
                    and (len(places)>1 or single) and all(i in seen or
                prior["products"].get(q.get("result"),{}).get("mode")!="fetch" for i,q in enumerate(refs)),"RELAY_COUNT")
            for step,(i,j) in enumerate(zip(places,places[1:])):
                d=record["intervals"][step]
                require((d["left"],d["right"])==(i,j) and d["unknown_between"]==list(range(i+1,j)),"RELAY_GAP")
                p=d["pair"]
                require(p["original"]==material[o["stations"][i]["basis"]] and p["current"]==material[o["stations"][j]["basis"]]
                    and p["relation"]==o["steps"][step],"RELAY_WITNESS")
                l,r=p["original"],p["current"]
                shared=l["edition"]==r["edition"] and min(l["end"],r["end"])>max(l["begin"],r["begin"])
                require(("shared_content" in p)==shared and (not shared or
                    (l["source"]!=r["source"] and p["shared_content"]=="同じ内容指紋・重なる位置。伝達上の別の位置であり独立した文言証拠ではない")),"RELAY_DOUBLE_COUNT")
                verify_alignment(p)
    if row in (21,22,25):
        local=o.get("pairs",[])
        all_pairs=z.get("pairs",[])
        prior_pairs=[]
        if row==25:
            for ref in refs:
                parent=prior["products"].get(ref.get("result"),{})
                if parent.get("row") in (21,22):prior_pairs.extend(parent.get("effects",{}).get("pairs",[]))
            require(len(all_pairs)==len(o["differences"])>=2,"CROSS_COUNT")
            for i,p in enumerate(all_pairs):
                a=p["current"]
                for other in all_pairs[:i]:
                    b=other["current"]
                    require(a["edition"]!=b["edition"] or max(a["begin"],b["begin"])>=min(a["end"],b["end"]),"DUPLICATE_SERIES")
            q=z["series"]
            options={"common_change","no_common_change"}
            if s.seed.get("judgments"):options.add("direction_review")
            require(options & o.keys()=={q["decision"]} and
                    q["reason"]==o[q["decision"]] and type(q["reason"])==str and q["reason"].strip(),"DIRECTION_BINDING")
            require(q["local"]==[dict(pair=stamp(p),difference=o["differences"][i]) for i,p in enumerate(all_pairs)]
                    and all(isinstance(a,str) and a.strip() for a in o["differences"]),"LOCAL_DIFFERENCE")
            require(q["counterexample"]==o.get("counterexample") and
                    ("counterexample" not in o or type(o["counterexample"])==str and o["counterexample"].strip()),"COUNTERCASE")
            witnesses=[]
            for case in o.get("reverse_cases",[]):
                i=case["pair"]
                require(type(i)==int and 0<=i<len(all_pairs) and all(type(case[k])==str and case[k].strip()
                        for k in ("conditions","effect")),"COUNTERCASE_ORIGIN")
                witnesses.append(dict(pair=stamp(all_pairs[i]),conditions=case["conditions"],effect=case["effect"]))
            require(witnesses==q["reverse"],"COUNTERCASE_BINDING")
        require(len(all_pairs)==len(local)+len(prior_pairs) and all_pairs[len(local):]==prior_pairs,"LOST_PAIR")
        for p,q in zip(all_pairs,local):
            require(p["original"]==material[q["original"]] and p["current"]==material[q["current"]] and
                    p["relation"]==q["relation"],"PAIR_ANCHOR")
            verify_alignment(p)
    if row==22 and s.seed.get("judgments"):
        if "voices" in o:
            require(type(o["voices"])==list and o["voices"] and
                    all(type(v[k])==str and v[k].strip() for v in o["voices"] for k in ("role","judgment"))
                    and stamp(z["voices"])==stamp([dict(anchor=audit_word(material,v),role=v["role"],
                        judgment=v["judgment"]) for v in o["voices"]]),"VOICE_ANCHOR")
        else:require("voices" not in z and o["originator"].strip() and o["speaker"].strip(),"VOICE_PAIR")
    if row==30 and "paths" in o:
        require(len(z["paths"])==len(o["paths"]) and (z["paths"] or z["evolution"]),"PATHS")
        audit_path_rows(s,prior,refs,material,z["paths"],o["paths"])
        require(len(z["evolution"])==len(o.get("evolution",[])),"LOST_CHANGE")
        revisions=set()
        for v,m in zip(z["evolution"],o.get("evolution",[])):
            require(type(m["prior"])==type(m["index"])==int and 0<=m["prior"]<len(refs) and m["index"]>=0,"EVOLUTION_INDEX")
            if "applies" in m:
                b=m["basis"]
                marker=(v["previous"],v["index"],m["relation"])
                require(marker not in revisions and m["relation"].strip() and v["relation"]==m["relation"]
                        and type(b)==int and 0<=b<len(material) and material[b] and v["evidence"]==material[b]
                        and (type(m["applies"])==bool or m["applies"] is None)
                        and v["applies"] is m["applies"],"PATH_REVISION")
                revisions.add(marker)
            else:require(z["paths"] and "applies" not in v,"UNWITNESSED_ERASURE")
            old=refs[m["prior"]]["result"]
            base=prior["products"][old]
            prev=base.get("interpretation",{})
            if s.seed.get("fidelity",0)>=3 and prev.get("stop")=="continue":
                j=m["index"]
                require(base["row"]==30 and type(prev.get("paths"))==list and j<len(prev["paths"]),"PRIOR_PATH")
                chosen=prev["paths"][j]
                route=v["provisional"]["route"]
                require(v["provisional"]==dict(route=route,record=stamp(base),extent=prev["extent"],
                        status=base["status"],stop="continue"),"PATH_QUALIFICATION")
                # The parent receipt was checked when issued. Rebuild only the selected
                # source from that receipt, independently of the reader's resolver.
                basis=base["basis"]
                pos=chosen["evidence"]
                require(type(pos)==int and 0<=pos<len(basis),"PATH_INDEX")
                ref=basis[pos]
                evidence=[None]*len(basis)
                if "witness" in ref:
                    evidence[pos]=ref["witness"]
                elif "source" in ref:
                    evidence[pos]=ref
                elif "result" in ref:
                    product_at_issue=prior["products"].get(ref["result"],{})
                    if product_at_issue.get("mode")=="fetch":
                        evidence[pos]=product_at_issue["result"]["quote"]
                    elif product_at_issue.get("mode")=="locate":
                        hits=product_at_issue["result"]["hits"]
                        if len(hits)==1:evidence[pos]=hits[0]
                require(evidence[pos] is not None,"PATH_WITNESS")
                audit_path_rows(s,prior,basis,evidence,[route],[chosen])
            else:
                require("provisional" not in v,"UNEXPECTED_PROVISIONAL")
                route=base["effects"]["paths"][m["index"]]
            require(v["previous"]==old and v["index"]==m["index"] and v["reason"]==m["reason"] and
                    v["effect"]==m["effect"] and v["digest"]==stamp(route),"PATH_ERASURE")
    if row==31:
        value=z["contrast"]
        require(value["before"]==o["without"] and value["after"]==o["with_theory"] and
                value["adopted"]==o["adopt"] and value["basis"]==[stamp(v) for v in refs] and
                not (o["adopt"] and (o.get("changed_question") or o["without"]==o["with_theory"])),"THEORY")
        if "source_quote" in o:
            q=o["source_quote"];require(z["source"]==material[q["basis"]] and q["words"] in z["source"]["text"],"SOURCE_QUOTE")
    if row in (22,32) and "ownership" in o:
        require(z["ownership"]["aspects"]==o["ownership"] and z["ownership"]["origin"]==o.get("originator") and
                z["ownership"]["speaker"]==o["speaker"],"VOICE")
    if row==27:
        for k in ("gesture","voice"):
            if k in o:
                q=o[k];require(z["acts"][k]["span"]==material[q["basis"]] and q["action"] in material[q["basis"]]["text"] and
                               z["acts"][k]["role"]==q["role"],"ACT")
    if row==26 or (row==18 and "access" in o):
        spots=[material[v["basis"]] for v in o["access"] if v.get("excess")]
        require(z["excess"]["spans"]==spots,"INFORMATION_LOSS")
        outside=any(a["edition"]!=b["edition"] or a["end"]<=b["begin"] or b["end"]<=a["begin"] for a in spots for b in spots)
        if s.seed.get("judgments"):
            require(all(type(v["basis"])==int and 0<=v["basis"]<len(material) and material[v["basis"]]
                        and v["observer"].strip() and v["available"].strip() for v in o["access"])
                    and not o.get("omniscient_from_position"),"INFORMATION_POSITION")
            v=z["excess"]
            require(v["separate_occurrences"] is outside and v["revisit"]==o.get("reassessment")
                    and v.get("dependence")==o.get("dependence") and
                    ("dependence" not in o or type(o["dependence"])==str and o["dependence"].strip())
                    and (not outside or v.get("dependence") or v["revisit"].strip()),"EXCESS")
        else:require(z["excess"]["separate_occurrences"]==outside and (not outside or z["excess"]["revisit"]==o["reassessment"]),"EXCESS")
    if row==19 and "opposition" in o:
        a=o["opposition"];diff={k for k,v in a["conditions"].items() if len(set(v))>1}
        if current:
            require(a["conditions"] and all(type(v)==list and len(v)==2 and all(isinstance(w,str) and w.strip() for w in v)
                    for v in a["conditions"].values()) and a["positive"]!=a["negative"] and
                    all(type(a[k])==str and a[k].strip() for k in ("positive","negative","negation"))
                    and all(type(a[k])==int and 0<=a[k]<len(material) for k in ("left","right")),"POLARITY")
            options=[]
            for side in ("left","right"):
                opposite="right" if side=="left" else "left"
                if (a.get("positive_side",side)==side and a["positive"] in material[a[side]]["text"]
                    and a["negative"] in material[a[opposite]]["text"]):options.append(side)
            require(options and z["opposition"]["positive_sides"]==options and
                    z["opposition"]["negation"]==a["negation"],"POLARITY_BINDING")
        require(set(z["opposition"]["different"])==diff and z["opposition"]["same_on_given_axes"]==(not diff) and
                not (diff and a.get("contradiction")),"CONDITIONS")
    if row==4 or row==3 and "rivals" in o:
        expected={}
        for a in o["rivals"]:
            if a["viable"]:expected.setdefault(a["scope"],{})[a["claim"]]=[stamp(refs[i]) for i in a["explains"]]
        require(z["viable"]==expected and (not o.get("withhold") or max(map(len,expected.values()),default=0)>1),"FALSE_RIVAL")
    if row==56 and o.get("transfer"):
        require(len(o["axes"])>1 and o["bridge"].strip() and o["independent"] and
                all(type(i)==int and 0<=i<len(refs) for i in o["independent"]) and
                [stamp(refs[i]) for i in o["independent"]]==z["axis_basis"],"AXIS_EVIDENCE")
    if row==36:
        require(len(o["local_routes"])==len(z["local"])>=2,"RESIDUAL_COUNT")
        seen=[]
        for j,(r,v) in enumerate(zip(o["local_routes"],z["local"])):
            spec=dict(basis=j,explained=r,residual=o["residual"]) if type(r)==str else r
            i=spec["basis"]
            require(type(i)==int and 0<=i<len(material),"LOCAL_REFERENCE")
            q=material[i]
            fields={"residual","residual_review"} if s.seed.get("judgments") else {"residual"}
            chosen=fields & spec.keys()
            require(len(chosen)==1 and fields & v.keys()==chosen and
                    all(type(spec[k])==str and spec[k].strip() and v[k]==spec[k] for k in chosen|{"explained"}),"LOST_LOCAL")
            if q:
                origin={k:q[k] for k in ("edition","begin","end")}
                for a in seen:
                    if a.get("edition")==q["edition"]:require(q["end"]<=a["begin"] or a["end"]<=q["begin"],"REPEATED_REGION")
            else:
                origin=dict(result=refs[i]["result"],distinction=spec["distinction"])
                require(not any(a.get("result")==origin["result"] for a in seen),"REPEATED_RESULT")
            require(v["origin"]==origin,"WRONG_REGION")
            seen.append(origin)
        require(("comparisons" in o)==("comparisons" in z) and
                len(o.get("comparisons",[]))==len(z.get("comparisons",[])),"COMPARISON_COUNT")
        for spec,got in zip(o.get("comparisons",[]),z.get("comparisons",[])):
            take=spec["routes"]
            require(type(take)==list and len(take)>=2 and len(set(take))==len(take) and
                    all(type(i)==int and 0<=i<len(seen) for i in take),"COMPARISON_ROUTES")
            require(all(type(spec[k])==str and spec[k].strip() for k in ("hypothesis","assessment")) and
                    ("prediction" not in spec or type(spec["prediction"])==str and spec["prediction"].strip()) and
                    got==dict(origins=[stamp(z["local"][i]) for i in take],hypothesis=spec["hypothesis"],
                              assessment=spec["assessment"],prediction=spec.get("prediction")),"COMPARISON_BINDING")
        if o.get("identity"):
            h=o["identity"]
            require(h["alternative"]!=h["shared"] and h.get("prediction")!=h["contrast"],"NO_IDENTITY_CONTRAST")
    if row==37:
        require(("positions" in o)==("positions" in z),"ISSUE_PRESENCE")
        if "positions" in o:
            require(o["positions"] and set(o["positions"])==set(z["positions"]),"ISSUE_COUNT")
            for name,value in o["positions"].items():
                pins=[]
                for i in value["basis"]:
                    require(type(i)==int and 0<=i<len(refs),"ISSUE_SOURCE")
                    proof=dict(index=i,receipt=stamp(refs[i]))
                    p=prior["products"].get(refs[i].get("result"),{})
                    if p.get("mode")=="locate":
                        r=p["result"]
                        scope=r.get("coverage") or r.get("windows")
                        require(scope,"INCOMPLETE_SEARCH")
                        proof["literal"]=dict(areas=scope,matches=len(r["hits"]),needle=r["needle"],qualification=r["claim"])
                        if "extent" in r:proof["literal"]["cumulative"]=r["extent"]
                    pins.append(proof)
                require(pins and value["claim"].strip() and value["limit"].strip() and z["positions"][name]==dict(
                    statement=value["claim"],scope=value["limit"],pins=pins,kind="reader interpretation"),"ISSUE_PIN")
    if row==53:
        if s.seed.get("issues"):
            require(o.get("families") and all(n.strip() and v.strip() for n,v in o["families"].items())
                    and o.get("grounds_by_issue",{}).keys()<=o["families"].keys(),"ISSUE_MAP")
        previous=o.get("previous")
        was={}
        if previous:
            prev=prior["products"][previous]
            require(prev["row"]==53 and prev["scope"]==product["scope"] and
                    any(q.get("result")==previous for q in refs),"ORIGINAL_ISSUES")
            was=prev["effects"]["families"]
        require(z["revisited"]==list(o["families"]) and set(z["carried"])==set(was)-set(o["families"])
                and set(z["families"])==set(was)|set(o["families"]),"ISSUE_SCOPE")
        for k in z["carried"]:require(z["families"][k]==was[k],"UNRELATED_UPDATE")
        for k,claim in o["families"].items():
            ids=o.get("grounds_by_issue",{}).get(k,[] if previous else range(len(refs)))
            if s.seed.get("issues"):
                require(ids and all(type(i)==int and 0<=i<len(refs) for i in ids),"ISSUE_BOUNDS")
            check=dict(claim=claim,basis=[stamp(refs[i]) for i in ids])
            if k in o.get("inherit_issue",{}):
                spec=o["inherit_issue"][k]
                pos=spec["basis"]
                origin=refs[pos]["result"]
                require(type(pos)==int and pos in ids and origin in payload and spec["bearing"].strip(),"ISSUE_HANDOFF")
                if s.seed.get("issues") and refs[pos].get("kind")=="claim":
                    from .reading_links import issue_id
                    name=spec["issue"]
                    key=payload[origin]["claim"]["parent"]
                    a=prior["products"][key]
                    original=a["effects"]["positions"][name]
                    require(a["row"]==37 and origin==issue_id(key,name) and
                            refs[pos]["text"]==original["statement"],"ISSUE_ORIGIN")
                    check["source"]=dict(product=key,issue=name,claim=origin,bearing=spec["bearing"],reading=original)
                else:
                    a=prior["products"][origin]
                    require(a["row"]==37,"ISSUE_HANDOFF")
                    check["source"]=dict(product=origin,issue=spec["issue"],bearing=spec["bearing"],reading=a["effects"]["positions"][spec["issue"]])
            require(ids and all(refs[i].get("result")!=previous for i in ids) and
                    z["families"][k]==check,"ISSUE_PROOF")
        require(o.get("inherit_issue",{}).keys()<=o["families"].keys(),"ISSUE_REPLACED")
    if row==55 and "counterexamples" in o:
        tests=[dict(id=refs[c["basis"]]["result"],claim=c["challenge"],bearing=c["consequence"]) for c in o["counterexamples"]]
        require((tests or not o.get("refuted")) and z["challenge"]==dict(scope=o["search"],against=o["conclusion"],
            observed=tests,strongest=o.get("strongest") if tests else None,strength=o["strength"],
            **({"priority_review":o["priority_review"]} if s.seed.get("judgments") and "priority_review" in o else {})),"FALSE_COUNTEREXAMPLE")
    if row==8:
        turn=o["then"]["turn"]
        require(type(turn)==int and 0<turn<=s.turn,"READER_TIME")
        packet=s.history[turn-1]["output"]
        require(o["then"]["excerpt"].strip() and o["then"]["excerpt"] in packet["thought"]
                and z["then"]==dict(turn=turn,receipt=stamp(packet)),"TIME_RECEIPT")
    if row==13:
        from .source_loader import sha
        raw=s.index.law(o["rule"])
        require(o["passage"].strip() and o["passage"] in raw and
                z["rule"]==s.index.rules[o["rule"]]["sha256"]==sha(raw.encode()),"RULE_RECEIPT")
    if row==3 and o.get("blocked_by_unseen"):
        require(any(v["affects"] is True and v["issue"].strip() for v in o["unseen"]),"FALSE_DEFERRAL")
    if row==6:
        require(o["states"] and all(type(t["basis"])==int and 0<=t["basis"]<len(refs)
                and t["claim"].strip() and t["kind"].strip() for t in o["states"]),"STATE_SOURCE")
    if row==17:
        require(o["noticed"].strip() and any(o["noticed"] in (v or b).get("text","") for v,b in zip(material,refs)),"FALSE_DISCOVERY")
    if row==21:require(o.get("absence")!="universal","GLOBAL_ABSENCE")
    if row==35:
        require(o["with_hypothesis"].strip() and (o.get("without")!=o["with_hypothesis"] or
                o.get("undistinguished") is True),"UNTESTED_DIFFERENCE")
        if "without" not in o:require(o["hypothesis"].strip(),"HYPOTHESIS")
        if s.seed.get("reader")=="R6":audit_weighing(s,prior,product)
    if row==49:
        require([t["effect"] for t in o["consequences"]]==z["consequences"] and
                len(set(z["consequences"]))==len(z["consequences"]) and o["premise"] not in z["consequences"] and
                all(t["link"].strip() and t["effect"].strip() for t in o["consequences"]),"FALSE_DENSITY")
    if row in (47,49,52,54,57) and "routes" in o:
        records=z["routes"]
        require(len(records)==len(o["routes"])>0,"ROUTE_COUNT")
        for route,rec in zip(o["routes"],records):
            chain=rec["steps"]
            require(len(chain)==1+len(route["edges"]) and chain[0]["id"]==refs[route["basis"]]["result"],"ROUTE_ROOT")
            for n,mark in enumerate(chain):
                key=mark["id"]
                require(key not in prior.get("stale",{}) and key not in prior.get("superseded",{}),"ROUTE_AUTHORITY")
                if s.seed.get("issues",0)>=2 and key.startswith(("output/","wording/")):
                    from .reading_links import claims
                    original=dict(claims(s)).get(key)
                    require(original is not None,"ROUTE_AUTHORITY")
                    p=original["record"]
                    require(original["sides"]==["reading"] and isinstance(payload.get(key),dict)
                            and payload[key].get("receipt")==stamp(original)
                            and p.get("basis_state")=="direct" and p["basis"],"ROUTE_AUTHORITY")
                    meta=dict(id=key,receipt=stamp(original),side="reading",unit=original["unit"],statement=p["reading"])
                elif s.seed.get("issues") and key.startswith(("point/","issue/")):
                    from .reading_links import claims
                    original=dict(claims(s)).get(key)
                    require(original is not None,"ROUTE_AUTHORITY")
                    p=original["record"]
                    side=prior["products"][original["parent"]]["side"]
                    require(side=="evaluation" or (isinstance(payload.get(key),dict) and
                            payload[key].get("receipt")==stamp(original)),"ROUTE_AUTHORITY")
                    meta=dict(id=key,receipt=stamp(original),side=side,parent=original["parent"],
                              statement=p["value"],qualification=p["qualification"])
                else:
                    p=prior["products"][key]
                    require(p.get("mode")!="externalize" and (p["side"]=="evaluation" or payload.get(key)==p),"ROUTE_AUTHORITY")
                    meta=dict(id=key,receipt=stamp(p),owner=p["owner"],status=p["status"],side=p["side"])
                    if "interpretation" in p:
                        raw=p["interpretation"]
                        meta.update(statement=raw["finding"],grounds=raw["grounds"],stop=raw["stop"],conditional=p.get("fact") is False or bool(p.get("conditional_basis")))
                require(stamp(mark)==stamp(meta),"ROUTE_REASON")
                if n:
                    edge=route["edges"][n-1]
                    require(type(edge)==int and 0<=edge<len(prev["basis"]),"ROUTE_EDGE")
                    ref=prev["basis"][edge]
                    require((ref["result"],ref["hash"])==(key,meta["receipt"]),"ROUTE_PARENT")
                prev=p
            j=route["index"]
            kind=route["kind"]
            require(type(j)==int and j>=0 and type(route["basis"])==int and route["basis"]>=0,"ROUTE_NUMBER")
            if kind=="path":
                endpoint=p["effects"]["paths"][j]
                full=endpoint["witness"]
            elif kind=="station":
                endpoint=p["effects"]["relay"]["stations"][j]
                full=endpoint["span"]["text"]
            else:
                require(kind=="basis","ROUTE_TYPE")
                ref=p["basis"][j]
                endpoint=ref.get("witness",ref)
                require(ref.get("kind")!="claim","ROUTE_NEEDS_SOURCE")
                if "source" not in endpoint:
                    parent=prior["products"].get(ref.get("result"),{})
                    require(parent.get("mode")=="fetch" or
                            (parent.get("mode")=="locate" and len(parent["result"]["hits"])==1),"ROUTE_NEEDS_SOURCE")
                    endpoint=parent["result"]["quote"] if parent["mode"]=="fetch" else parent["result"]["hits"][0]
                full=endpoint["text"]
            require(rec==dict(steps=chain,endpoint=endpoint,word=route["word"],kind=kind,
                              link=route["link"],scope=route["scope"],strength="interpretation")
                    and route["word"].strip() and route["word"] in full,"ROUTE_LOSS")
    elif row in (47,52,54,57):require("routes" not in z,"UNASKED_ROUTE")
    if row==54:require(not o.get("intent_from_function"),"ASSUMED_INTENT")
    if row==57:require(o["criteria"] and all(k in set("1234") and v.strip() for k,v in o["criteria"].items()),"CRITERION")
    if row==46:require(o["weight"]==0,"AUTHORITY")
    if row==51:
        if s.seed.get("issues"):
            require(("performance" in o)==("performance" in z),"PERFORMANCE_MISSING")
            if "performance" in o:
                observed=[]
                for item in o["performance"]:
                    j=item["basis"]
                    require(type(j)==int and 0<=j<len(refs) and
                            all(item[k].strip() for k in ("observed","scope","bearing")),"OBSERVATION_SCOPE")
                    key=refs[j]["result"]
                    rec=payload.get(key) or prior["products"][key]
                    require(rec.get("mode")!="externalize" and (key in payload or rec["side"]=="evaluation"),"TRACE_SCOPE")
                    observed.append(dict(id=key,origin=stamp(rec),ref=stamp(refs[j]),observed=item["observed"],
                        scope=item["scope"],bearing=item["bearing"],qualification="reader assessment"))
                require(observed and observed==z["performance"],"PERFORMANCE_DRIFT")
            require(all(type(i)==int and 0<=i<len(refs) for i in o.get("demonstration",[])),"E7_INDEX")
        ids=[refs[i]["result"] for i in o.get("demonstration",[])]
        require([a["id"]for a in z["demonstration"]]==ids and (ids or not o.get("demonstrated")),"NO_EXECUTION")
        for rec in z["demonstration"]:
            item=payload[rec["id"]]
            require(rec["digest"]==stamp(item) and item.get("fact") is not False and item.get("mode")!="externalize","NO_RECEIPT")
            if s.seed.get("issues"):
                require(item.get("mode")!="record" and rec["kind"]==item.get("mode",item.get("op","reader"))
                        and item.get("interpretation",{}).get("stop","resolved")=="resolved" and
                        (item.get("mode")!="locate" or item["result"]["hits"]) and
                        (item.get("op")!="return" or any(r["state"]=="RETURNED" for r in item["result"]["ranges"])),
                        "E7_PERFORMANCE")

def check_steps(s,prior,post,reply,journal,s_result):
    expected=dict(prior.get("promised",{}))
    completed=dict(prior.get("achieved",{}))
    cancelled=dict(prior.get("released",{}))
    from .reading import values
    for tag,rec,_ in journal:
        if tag!="STEP_RELEASE":continue
        k=rec["id"];m=rec["change"]
        require(k in expected and k==m["id"] and k not in cancelled and k not in completed and
                rec["plan"]==stamp(expected[k]) and m in reply.get("release",[]) and
                m["settled"].strip() and m["why"].strip() and m["settled"]!=m["why"],"FALSE_RELEASE")
        t=m["turn"]
        require(type(t)==int and int(k[1:].split(".")[0])<t<=s.turn,"WRONG_RELEASE_TIME")
        tx=s.history[t-1]
        rid=m.get("result")
        bound=s.seed.get("search") and "literal" in m
        if bound:
            proof=lib.bind_literal(s,prior["products"][rid],m["literal"])
            require(m["excerpt"]==proof["needle"],"AUDIT_RELEASE_NEEDLE")
        if not rid:
            require(tx["kind"]=="ADD" and tx["instruction"],"NO_REQUEST")
            evidence=tx["instruction"]
        else:
            require(int(rid[1:].split(".")[0])==t and rid not in post.get("stale",{}) and
                    rid not in post.get("superseded",{}),"INVALID_SUPPORT")
            if rid in tx["entries"]:
                y=project(tx["entries"][rid])
                require(y["op"] not in ("keep","restore") and (y["op"]!="return" or
                        any(z["state"]=="RETURNED" for z in y["result"]["ranges"])),"NO_RETRIEVAL")
            else:
                y=tx["output"]["products"][rid]
                require(y.get("mode")!="externalize" and y.get("fact") is not False and
                        y.get("interpretation",{}).get("stop","resolved")=="resolved" and
                        (y.get("mode")!="locate" or y["result"]["hits"] or bound),"NOT_SUPPORT")
            require(post["layer"]!="evaluation" or rid in post["payload"] or y.get("side")=="evaluation","RELEASE_SCOPE")
            evidence=y["result"]
        require(stamp(evidence)==rec["pin"] and m["excerpt"].strip() and any(m["excerpt"] in z for z in values(evidence)),"RELEASE_ORIGIN")
        cancelled[k]=rec
    require(post.get("released",{})==cancelled,"RELEASE_HISTORY")
    observed={}
    for item in s_result:
        key=item["id"]
        if key in s.entries:
            require(key in reply.get("recall",[]) and item==project(s.entries[key]),"RECALL_BINDING")
            continue
        cmd=reply["work"][int(key.split(".")[1])-1]
        link=cmd.get("follow")
        if item["op"]=="probe" and item["result"].get("decision")=="NO_START":continue
        if item["op"]=="return":
            if not any(v["state"]=="RETURNED" for v in item["result"]["ranges"]):continue
            legacy=cmd["args"].get("action")
            if legacy in expected and legacy not in cancelled and not expected[legacy].get("step") and legacy not in completed:
                observed.setdefault(legacy,key)
        if link:observed[link]=key
    for k,p in post["products"].items():
        if p.get("mode")=="externalize":
            if k in prior.get("resolved_seats",{}) or k not in post.get("resolved_seats",{}):continue
            if "unavailable" in post["resolved_seats"][k]:continue
            follow=prior["products"][k].get("follow")
        elif k in prior["products"]:continue
        elif "interpretation" in p:
            if p["interpretation"]["stop"]!="resolved":continue
            follow=prior["active"][p["start"]].get("follow")
        else:follow=reply["work"][int(k.split(".")[1])-1].get("follow")
        if follow:observed[follow]=k
    events=[(v["selection"],v["execution"]) for tag,v,_ in journal if tag=="STEP_RESULT"]
    require(sorted(events)==sorted(observed.items()),"MISSING_STEP_RECEIPT")
    for kind,v,_ in journal:
        if kind in ("REGISTER","DECIDE"):
            key=v["id"];cmd=reply["work"][int(key.split(".")[1])-1]
            if cmd.get("follow"):
                selection=cmd["follow"];plan=prior["promised"][selection]["step"]
                require(selection not in post.get("stale",{}) and selection not in post.get("superseded",{}) and
                        selection not in completed and selection not in cancelled and s.pending[v["key"]]["origin"]["result"]==selection and
                        (plan["operation"],plan["row"])==(v["op"],v["row"]) and
                        all(stamp(cmd["args"][name])==stamp(value) for name,value in plan["match"].items()),"FALSE_STEP")
                if not plan["match"]:
                    owner=s.entries.get(selection) or prior["products"][selection]
                    require(v["op"]=="read" and not cmd["args"] and owner["scope"]==s.pending[v["key"]]["scope"],"READ_TASK_DRIFT")
            if v["row"]==12 and v["op"]=="inquiry" and cmd["args"].get("must_move"):
                result=next((x for x in s_result if x["id"]==key),None)
                if result:
                    name=result["result"]["next_action"]
                    source=next(y for y in cmd["args"]["actions"] if y["id"]==name)
                    expected[key]=dict(question=result["question"],action=name,unit=prior["unit"])
                    if "step" in source:expected[key]["step"]=source["step"]
        if kind=="PERFORM":
            k=v["id"];p=post["products"][k];obj=p["interpretation"]
            if p["row"]==12 and obj["stop"]=="resolved" and obj.get("must_move"):
                spec=obj["step"]
                require(type(spec["match"]) is dict and (spec["match"] or spec["operation"]=="read"),"EMPTY_STEP")
                expected[k]=dict(action=obj["pick"],step=obj["step"],unit=prior["unit"],
                                 question=prior["active"][p["start"]]["sign"]["question"])
        if kind!="STEP_RESULT":continue
        k=v["selection"];key=v["execution"]
        require(k in prior.get("promised",{}) and k not in completed and stamp(expected[k])==v["plan"],"STEP_WITHOUT_CHOICE")
        if key in post["products"]:
            p=post["products"][key]
            require(p["follow"]==k and p["row"]==expected[k]["step"]["row"],"WRONG_STEP_RESULT")
            if p.get("mode")=="externalize":
                require("unavailable" not in post["resolved_seats"][key],"NO_SEAT")
            elif "interpretation" in p:
                require(p["interpretation"]["stop"]=="resolved" and prior["active"][p["start"]]["follow"]==k,"UNFINISHED_STEP")
            else:require(reply["work"][int(key.split(".")[1])-1]["follow"]==k,"NOT_BOUND")
        else:
            result=next(x for x in s_result if x["id"]==key)
            cmd=reply["work"][int(key.split(".")[1])-1]
            require(cmd.get("follow")==k or (result["op"]=="return" and cmd["args"].get("action")==k and
                    "step" not in expected[k]),"UNTRUE_LINK")
            if result["op"]=="return":require(any(v["state"]=="RETURNED" for v in result["result"]["ranges"]),"NO_RETURN")
        completed[k]=key
    require(not set(cancelled)&set(completed) and expected==post.get("promised",{}) and completed==post.get("achieved",{}),"STEP_HISTORY")

def audit_inquiry(prior,post,known,key,p,issues=False):
    """Reconstruct each edge from the original inputs, not from the question register."""
    o=p["interpretation"];marks=p["effects"];refs=p["basis"]
    history=o.get("history",[])
    require(type(history)==list and marks["from_questions"]=={q:stamp(known[q]) for q in history}
        and not o.get("proved_by_question") and refs,"QUESTION_ANCESTRY")
    for q in history:
        ancestor=known[q].get("product")
        require(ancestor not in post.get("stale",{}) and ancestor not in post.get("superseded",{}),"QUESTION_REOPEN")
    for field in ("agenda","review_of","proposal","findings","positions"):
        require((field in o)==(field in marks),"INQUIRY_PRESENCE")
    findings=set()
    if "findings" in o:
        expected=[]
        for a in o["findings"]:
            require(a["observation"].strip() and a["basis"] and all(type(i)==int and 0<=i<len(refs)
                    for i in a["basis"]),"FINDING_SCOPE")
            pins=[stamp(refs[i]) for i in a["basis"]]
            findings.add((a["observation"],frozenset(pins)))
            expected.append(dict(observation=a["observation"],anchors=pins))
        require(expected and expected==marks["findings"],"FINDING_WITNESS")
    if issues:require(("retention" in o)==("retention" in marks),"RETENTION_PRESENCE")
    if issues and "retention" in o:
        require(not history and findings and o["retention"].strip() and marks["retention"]==o["retention"],"RETENTION_EVIDENCE")
    elif not history:
        origins={b.get("result") for b in refs}&prior["products"].keys()
        valid=[v for v in origins if prior["products"][v].get("fact") is not False and
               prior["products"][v].get("interpretation",{}).get("stop")=="resolved"]
        require(len(valid)>=2 or len(findings)>=2,"QUESTION_SOURCES")
    updates=o.get("reframe",[])
    if isinstance(updates,dict):updates=[updates]
    require(isinstance(updates,list) and bool(updates)==("reframe" in o)==("successor" in marks)
            and (len(updates)>1)==("branches" in marks),"BRANCH_COUNT")
    expected=[]
    for j,a in enumerate(updates,1):
        scope=a.get("scope",o.get("new_scope",o["extent"]))
        entry=dict(question=a["question"],gap=a["gap"],scope=scope,distinguishes=a["distinguishes"],
                   history=list(dict.fromkeys(history)),origin=o.get("residual",a["gap"]))
        if "delta" in a:entry["delta"]=a["delta"]
        require(type(a.get("research",False))==bool and a.get("research",False)==("requires" in a),"RESEARCH_TRANSITION")
        if a.get("research"):entry["requires"]=a["requires"]
        require(all(type(v)==str and v.strip() for k,v in entry.items() if k!="history"),"EMPTY_BRANCH")
        for name in history:
            old=known[name]
            if old["question"]==a["question"]:
                require("delta" in a or ("requires" in a and a["requires"]!=old.get("requires"))
                        or ("scope" in old and old["scope"]!=scope and ("scope" in a or "new_scope" in o)),
                        "QUESTION_DELTA")
        require(entry not in expected,"BRANCH_DUPLICATE")
        expected.append(entry)
        known["Q/"+key+("/"+str(j) if j>1 else "")]=dict(entry,product=key)
    require((([marks["successor"]] if updates else [])+marks.get("branches",[]))==expected,"QUESTION_BRANCH")
    if "agenda" in o:
        require(o["agenda"] and set(o["agenda"])<=set(history) and
                marks["agenda"]=={name:dict(open=v["open"],why=v["why"],anchor=stamp(known[name]))
                for name,v in o["agenda"].items()},"AGENDA_BINDING")
    if "review_of" in o:
        r=o["review_of"]
        parent=prior["products"][r["result"]]
        prev=parent["effects"]
        q=prev["proposal"]["question"] if "proposal" in prev else prev["review_of"]["question"]
        require(parent["row"]==37 and q in history and r["assessment"].strip() and r["delta"].strip()
                and any(b.get("result")==r["result"] and b["hash"]==stamp(parent) for b in refs)
                and marks["review_of"]==dict(result=r["result"],digest=stamp(parent),question=q,
                    assessment=r["assessment"],delta=r["delta"],scope=o.get("new_scope",o["extent"])),"CANDIDATE_REVIEW")


def check_questions(prior,post,reply,journal,modern=True,issues=False):
    known=dict(prior["questions"])
    for k,v in sorted(post["questions"].items(),key=lambda t: int(t[0].split(".")[-1].split("/")[0])):
        if k in known:continue
        if k.startswith("Q/p"):continue
        if modern:require(not {"product","history"} & v.keys(),"QUESTION_RESERVED")
        n,j=k[1:].split(".")
        require(int(j)>0 and v==reply["questions"][int(j)-1] and v["question"].strip() and
                v["origin"].strip() and ("prior" not in v or v["prior"] in known),"QUESTION_INPUT")
        known[k]=v
    for kind,data,_ in journal:
        if kind!="PERFORM":continue
        k=data["id"];p=post["products"][k];o=p["interpretation"]
        if p["row"] in (10,11,12) and o["stop"]=="resolved":
            marks=p.get("effects",{})
            row=p["row"]
            if row==11 or (row==12 and "query" in o):
                old=o["prior_question" if row==11 else "query"]
                q=known[old]
                require(marks["from_questions"]=={old:stamp(q)} and
                        ("product" not in q or any(e.get("result")==q["product"] for e in p["basis"])),"QUESTION_CHAIN")
            if row==11 and "concluded" in marks:
                require(o["delta"].strip() and o["disposition"].strip() and
                        not ({"question","gap","distinguishes"} & o.keys()) and not o.get("proved_by_question") and
                        marks==dict(from_questions={old:stamp(q)},concluded=old) and
                        any("source" in b or b.get("kind")=="instruction" or
                            ("result" in b and b["result"]!=q.get("product")) for b in p["basis"]),"QUESTION_CLOSURE")
                continue
            if row==12:
                if o["pick"] is None:
                    require(o.get("must_move") is False and "step" not in o and o["parallel"].strip() and o["choices"]
                        and marks["parallel"]==dict(options=sorted(o["choices"]),until=o["parallel"],executed=False)
                        and k not in post.get("promised",{}),"FORCED_SELECTION")
                else:require(o["pick"] in o["choices"] and "parallel" not in marks,"FALSE_PICK")
            else:
                original=prior["active"][p["start"]]["sign"]["question"]
                entry=dict(question=o.get("question",original),scope=p["scope"],origin=o["gap"],distinguishes=o["distinguishes"])
                if row==11:entry.update(prior=old,delta=o["delta"])
                require(marks["successor"]==entry and not o.get("proved_by_question"),"LOCAL_MEMORY")
                known["Q/"+k]=dict(entry,product=k)
        if p["row"]!=37:continue
        if o["stop"]!="resolved" and not (modern and "effects" in p):continue
        z=p["effects"]
        history=o.get("history",[])
        if modern:audit_inquiry(prior,post,known,k,p,issues)
        elif not history:
            origins={b.get("result") for b in p["basis"]}&prior["products"].keys()
            require("proposal" not in o and "reframe" in o and len([v for v in origins
                if prior["products"][v].get("fact") is not False and
                prior["products"][v].get("interpretation",{}).get("stop")=="resolved"])>=2,"QUESTION_SOURCES")
        require(z["from_questions"]=={q:stamp(known[q]) for q in history} and not o.get("proved_by_question"),"LOST_QUESTION")
        if not modern and "reframe" in o:
            a=o["reframe"]
            successor=dict(question=a["question"],origin=o["residual"],history=list(dict.fromkeys(history)),
                           gap=a["gap"],distinguishes=a["distinguishes"],scope=o["new_scope"])
            if a.get("research"):
                require(a["requires"].strip(),"RESEARCH_TRANSITION")
                successor["requires"]=a["requires"]
            require(successor==z["successor"] and all(a["question"]!=known[x]["question"] for x in history),"FALSE_SUCCESSOR")
            known["Q/"+k]=dict(successor,product=k)
        if "proposal" in o:
            h=o["proposal"]
            require(h["claim"].strip() and h.get("alternative")!=h["claim"] and
                    ("prediction" not in h or h.get("falsifier")!=h["prediction"]) and
                    all(type(j)==int and 0<=j<len(p["basis"]) for j in h["support"]) and
                    h["answers"] in o["history"] and h["support"] and
                    z["proposal"]==dict(question=h["answers"],witnesses=[stamp(p["basis"][i]) for i in h["support"]],
                    scope=o.get("new_scope",o["extent"]),qualification="candidate"),"CLAIM_PROMOTION")
    require(known==post["questions"],"QUESTION_HISTORY")

def verify_changes(s,prior,post,reply,journal,issues):
    from copy import deepcopy
    from . import reading_links as links
    expected=deepcopy(prior)
    received=[item for kind,item,_ in journal if kind=="IMPACT"]
    holds=[i for i in issues if i.get("field")=="changes"]
    for position,delta in enumerate(reply.get("changes",[])):
        try:
            for field in ("relation","reason"):
                require(type(delta[field])==str and delta[field].strip(),"RELATION_WORDS")
            impact=links.impact(s,prior,delta)
        except (KeyError,TypeError,IndexError,ValueError,AttributeError):
            require(holds and holds.pop(0)["position"]==position,"LOST_CHANGE_HOLD")
            continue
        ident=f"change/{s.turn+1}/{position+1}"
        require(received and received.pop(0)==dict(id=ident,change=delta,impact=impact),"IMPACT_ORDER")
        expected["relations"].append(dict(delta,id=ident,turn=s.turn+1,impact=impact))
        for k in impact["paths"]:
            expected.setdefault("open_changes",{}).setdefault(k,[]).append(ident)
            expected.setdefault("stale",{})[k]=s.turn+1
    require(not received and not holds and expected["relations"]==post["relations"],"CHANGE_HISTORY")
    if set(links.dependencies(prior["draft"]))&set(expected.get("stale",{})) and "draft" not in reply:
        require(not post["draft"],"OLD_ANSWER")
    return expected


def verify_revisions(s,prior,post,reply,journal,issues=()):
    from . import reading_links as links
    modern=s.seed.get("relations")
    if modern:
        snapshot=verify_changes(s,prior,post,reply,journal,issues)
        holds=[v["position"] for v in issues if v.get("field")=="reconsider"]
        require(holds==sorted(set(holds)) and set(holds)<=set(range(len(reply.get("reconsider",[])))) and
                [v for i,v in enumerate(reply.get("reconsider",[])) if i not in holds]==
                [v for k,v,_ in journal if k=="RECONSIDER"],"RECONSIDER_ORDER")
        if s.seed.get("relations",0)>=5 and any(k=="CLOSURE" for k,_,_ in journal):
            snapshot.update(layer=prior["layer"],payload=prior["payload"])
        else:snapshot.update(layer=post["layer"],payload=post["payload"])

    pending=dict(prior.get("stale",{}))
    old=dict(prior.get("superseded",{}))
    history=list(prior.get("rechecks",[]))
    for kind,item,_ in journal:
        if kind=="IMPACT":
            pending.update({key:s.turn+1 for key in item["impact"]["paths"]})
        if kind!="RECONSIDER":continue
        k=item["id"]
        require(item in reply["reconsider"] and k in pending,"REVISION_PARENT")
        when=pending.pop(k)
        decision=item["decision"]
        require(decision in ("suspend","retain","revise"),"REVISION_DECISION")
        if modern:
            causes=snapshot["open_changes"].pop(k)
            actual=[c for c in snapshot["relations"] if c["id"] in causes]
            require(causes and causes==[c["id"] for c in actual] and all(k in c["impact"]["paths"] for c in actual)
                    and item["why"].strip() and not set(item).intersection({"binding","turn","causes","change"}),"RECHECK_RELATIONS")
            if decision!="suspend":
                snapshot.update(stale=dict(pending,**{k:when}),superseded=old)
                links.check_causes(s,snapshot,k,item,actual)
            else:require(not {"evidence","checks","wording"}.intersection(item),"SUSPENSION")
            if decision=="retain" and k in old:
                require(item["recover"].strip(),"REOPEN")
                old.pop(k)
        if decision!="suspend":
            evidence=item["evidence"]
            require(evidence not in pending and evidence not in old and evidence!=k and
                    (1 if modern else when)<=int(evidence[1:].split(".")[0])<=s.turn,"REVISION_TIME")
            if evidence in prior["products"]:
                p=prior["products"][evidence]
                require(p.get("mode")!="externalize" and p.get("interpretation",{}).get("stop","resolved")=="resolved"
                        and (p.get("mode")!="locate" or p["result"]["hits"] or
                             (modern and s.seed.get("search") and any(d.get("evidence")==evidence and "literal" in d
                                 for d in [item,*item.get("checks",{}).values()]))),"REVISION_BASIS")
            else:
                p=project(s.entries[evidence])
                require(p["op"] not in ("keep","restore") and (p["op"]!="return" or
                        any(span["state"]=="RETURNED" for span in p["result"]["ranges"])),"REVISION_BASIS")
        recorded=dict(item,change=when,turn=s.turn+1)
        if modern:recorded["causes"]=causes
        if "wording" in item:
            before=prior["products"][k]
            f=item["wording"]
            require(decision=="revise" and "interpretation" in before and "interpretation" in p and
                before["side"]==p["side"] and p.get("fact") is not False and f["axis"].strip()
                and f["before"]!=f["after"] and f["before"].strip() and f["after"].strip() and
                f["before"] in before["result"] and f["after"] in p["result"],"REVISION_WORDS")
            ref=p["basis"][f["basis"]]
            surface=ref.get("witness",ref)
            require("edition" in surface and "source" in surface and f["anchor"].strip()
                    and f["anchor"] in surface["text"],"REVISION_ANCHOR")
            recorded["binding"]=dict(old=stamp(before),new=stamp(p),witness=stamp(surface))
        history.append(recorded)
        if decision!="retain":old[k]=item
    if modern:require(snapshot.get("open_changes",{})==post.get("open_changes",{}),"LOST_RELATION")
    require(history==post.get("rechecks",[]) and old==post.get("superseded",{})
            and pending==post.get("stale",{}),"REVISION_HISTORY")

def check_agenda(s,prior,post,reply,journal):
    from .protocol_review import verify_instruction
    events=list(prior.get("question_events",[]))
    opened=set(prior["questions"])
    for e in events:
        if e["open"]:opened.add(e["id"])
        else:opened.discard(e["id"])
    seen=set()
    for kind,v,_ in journal:
        if kind=="QUESTION_NOTE":
            i=v["position"]
            change=reply["settle"][i]
            k=change["id"]
            require(type(i)==int and i>=0 and change["why"].strip() and type(change["open"])==bool and
                    v==dict(turn=s.turn+1,position=i,id=k,anchor=stamp(prior["questions"][k]),
                        open=change["open"],why=change["why"],refs=v["refs"]),"AGENDA_NOTE")
            require(change["open"]==(k not in opened) and len(v["refs"])==len(change["refs"])>0,"AGENDA_CHANGE")
            owners=[]
            for spec,r in zip(change["refs"],v["refs"]):
                owners.append(r.get("result"))
                if s.seed.get("issues") and "claim" in spec:
                    from .reading_links import claims,claim_excerpt,usable
                    key=spec["claim"]
                    entry=dict(claims(s))[key]
                    require(entry["sides"]==["reading"] and r==claim_excerpt(s,spec),"AGENDA_LAYER")
                    usable(post,[key])
                    owners[-1]=entry.get("parent",key)
                elif "result" in spec:
                    if s.seed.get("issues"):audit_layers(s,prior,[spec["result"]],"reading",{})
                    key=spec["result"]
                    require(key==r["result"] and (key in prior["products"] or key in s.entries),"AGENDA_RESULT")
                    target=prior["products"][key] if key in prior["products"] else project(s.entries[key])
                    require(r["hash"]==stamp(target) and key not in post.get("stale",{}) and key not in post.get("superseded",{}),"AGENDA_HASH")
                elif "request" in spec:verify_instruction(s,spec,r)
                else:require(source(lib.view(s),spec)==r,"AGENDA_SOURCE")
            require(any(i is None or i!=prior["questions"][k].get("product") for i in owners),"CIRCULAR")
            events.append(v)
            if change["open"]:opened.add(k)
            else:opened.remove(k)
        elif kind=="PERFORM":
            p=post["products"][v["id"]]
            if s.seed.get("inquiry") and p["row"]==37:
                for key,move in p.get("effects",{}).get("agenda",{}).items():
                    require(key not in seen and type(move["open"])==bool and move["open"]==(key not in opened)
                            and move["why"].strip(),"AGENDA_EDIT")
                    seen.add(key)
                    if move["open"]:opened.add(key)
                    else:opened.remove(key)
                    events.append(dict(turn=s.turn+1,id=key,result=v["id"],**move))
                continue
            if "concluded" not in p.get("effects",{}):continue
            k=p["interpretation"]["prior_question"]
            require(k in opened and p["row"]==11 and p["interpretation"]["stop"]=="resolved" and
                    p["phase"]=="full" and p["effects"]["concluded"]==k,"FALSE_CONCLUSION")
            opened.remove(k)
            events.append(dict(id=k,turn=s.turn+1,open=False,anchor=stamp(prior["questions"][k]),result=v["id"]))
        else:continue
        require(k not in seen,"AGENDA_REWRITE")
        seen.add(k)
    require(events==post.get("question_events",[]),"QUESTION_EVENTS")

def transition(s,prior,post,reply,journal,issues=()):
    if s.seed.get("provenance"):check_agenda(s,prior,post,reply,journal)
    check_questions(prior,post,reply,journal,modern=bool(s.seed.get("inquiry")),issues=bool(s.seed.get("issues")))
    verify_revisions(s,prior,post,reply,journal,issues)
    layer=prior["layer"];evaluation=prior["evaluation"]
    payload=prior["payload"].copy()
    returning=prior.get("returning")
    for kind,v,_ in journal:
        if kind=="E0":
            require(reply["evaluate"]==v and not returning and v["basis"] in ("explicit","required","quality_comparison"),"FALSE_E0")
            evaluation=v;payload={};layer="reading"
        if kind=="E1_I2":
            require(layer=="evaluation" and v==reply["back"],"FALSE_BACK")
            layer="reading";returning=v
        if kind=="I1":
            require(evaluation and v["items"]==reply["handoff"],"NO_HANDOFF")
            if s.seed.get("issues"):
                from .reading_links import usable
                usable(post,v["items"])
                require(("return_check" in v)==("confirm_return" in reply),"RETURN_CHECK_LOST")
                if "return_check" in v:
                    record=reply["confirm_return"]
                    n=record["turn"]
                    require(returning and type(n)==int and n in range(1,s.turn+1) and record["why"].strip(),
                            "RETURN_TIME")
                    tx=s.history[n-1]
                    require(tx["kind"]=="TURN" and all(t["activity"].get("returning")==returning and
                        t["activity"]["layer"]=="reading" for t in s.history[n-1:] if t["kind"]=="TURN"),"RETURN_WINDOW")
                    q=tx["output"]
                    require(v["return_check"]==dict(turn=n,why=record["why"],request=stamp(returning),output=stamp(q)),
                            "RETURN_RECEIPT")
                    for k in v["items"]:
                        require(k in payload and (k in q["products"] or any(u["id"]==k for u in q["results"]) or
                            any(isinstance(page,dict) and "record" in page and (
                                (k.startswith("issue/") and page.get("card",{}).get("id")==k and
                                 page.get("digest")==payload[k]["receipt"]) or
                                (k.startswith("point/") and page.get("claim")==k and page["record"]==
                                 payload[k]["claim"]["record"]["qualification"])) for page in q["pages"])),"RETURN_SCOPE")
                else:require(not returning or any(k not in payload for k in v["items"]),"NO_NEW_RECEIPT")
            payload={k:p for k,p in payload.items() if k not in post.get("stale",{}) and k not in post.get("superseded",{})}
            for k in v["items"]:
                if k in s.entries:
                    require(s.entries[k]["op"] not in ("restore","keep"),"NOT_EVIDENCE")
                    audit_layers(s,prior,[k],"reading",{})
                    value=project(s.entries[k])
                elif s.seed.get("relations") and k not in prior["products"]:
                    from .reading_links import claim_transfer
                    value=claim_transfer(s,prior,k)
                else:
                    value=prior["products"][k]
                    require(value["side"]=="reading" and value.get("mode")!="externalize","NOT_READING")
                payload[k]=value
            require(v["pin"]==stamp(payload),"LOST_HANDOFF")
            layer="evaluation";returning=None
        if kind=="REGISTER":
            require(v["route"]["via"]==("E16-B" if layer=="evaluation" else "R20-B"),"SIDE")
            if 17<=v["row"]<=39 or v["op"]=="locate":require(layer=="reading","NEED_FIRST")
        if kind=="PERFORM":
            check_product(s,prior,post["products"][v["id"]],payload)
        if kind=="CLOSURE" and not any(d["via"]=="E16-B" for d in post["active"].values()):
            layer="reading";evaluation=None;payload={}
    require(post["payload"]==payload and post["layer"]==layer and post["evaluation"]==evaluation and
            post.get("returning")==returning,"LAYER_HISTORY")


def audit_path_rows(s,prior,refs,material,selected,anchors):
    marks=set()
    for p,m in zip(selected,anchors):
        require(type(m["evidence"])==int and 0<=m["evidence"]<len(material)
                and m["context"].strip() and m["action"].strip(),"PATH_INDEX")
        src=material[m["evidence"]];i=p["begin"];j=p["end"]
        require(src["source"]==p["source"] and src["edition"]==p["edition"] and
            src["begin"]<=i<j<=src["end"] and src["text"].encode()[i-src["begin"]:j-src["begin"]].decode()==
            p["witness"]==m.get("anchor",m["context"]) and p["action"]==m["action"] and p["context"]==m["context"],"PATH_WITNESS")
        if s.seed.get("witness"):
            value=src["text"]
            word=p["witness"]
            offset=m.get("offset",value.find(word))
            require(word and type(offset)==int and offset>=0 and value.startswith(word,offset) and
                    src["begin"]+len(value[:offset].encode())==i and
                    ("offset" in m or offset==value.rfind(word)),"PATH_OCCURRENCE")
        if "future" in m:
            f=m["future"]
            require(type(f["evidence"])==int and 0<=f["evidence"]<len(refs),"FUTURE_INDEX")
            k=refs[f["evidence"]]["result"]
            option=f["option"]
            r=project(s.entries[k])
            v=r["result"]
            require(r["op"]=="futures" and p["future"]==dict(id=k,receipt=r["receipt"],
                actor=v["actor"],at=v["at"],option=option,possibility=v.get("options",v["open"])[option],
                relation=f["relation"],available=None if option in v.get("uncertain",[]) else option in v["open"])
                and f["relation"].strip(),"ALTERED_FUTURE")
        else:require("future" not in p,"SPURIOUS_FUTURE")
        if "horizon" in m:
            h=m["horizon"];pos=h["evidence"]
            require(type(pos)==int and 0<=pos<len(refs) and h["relation"].strip(),"HORIZON_INDEX")
            k=refs[pos]["result"];entry=s.entries[k]
            v=project(entry)["result"]
            lane=v["paths"][h["path"]]
            require(entry["op"] in ("forecast","observe") and v["model"]=="paths" and
                p["horizon"]==dict(id=k,path=h["path"],scope=entry["scope"],receipt=entry["result_hash"],
                    then=lane["opened"],history=lane["changes"],actual=lane["actual"],remains=lane["still_open"],
                    origin=v["opened"],asof=entry["turn"],relation=h["relation"]),"HORIZON_DRIFT")
        else:require("horizon" not in p,"SPURIOUS_RHYTHM")
        mark=(p["edition"],i,j)
        related=audit_via(prior,material,refs,p,m,s.seed.get("lineage")) if s.seed.get("judgments") else set()
        marks.add((mark,frozenset(related-{mark})))
    require(len(marks)==len(selected),"NO_FORK")
