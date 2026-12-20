"""Reader-selected connections between returned material, judgments and wording."""
import re
from .material_contract import require
from . import reading_sources as lib, reading_links as links
from .reading_ops import project, text
from .text_evidence import stamp

GUIDE="""attend DIR は受領対象。分割時 --more、状況 --trail。返信前に request, last、新しい current、追加 further を開く。
--show instructions protocol directory で共通規則と入口。--show form.N で当該行の書式、row.N で全欄、law.ID で条文。表示は操作開始にならない。
--reply FILE は UTF-8 の単一 JSON。ack に今回の receipt、thought に返す認識と根拠。内部の思考過程は不要。
必要な場合だけ find:[{row,sign,question,scope,doc,line}]。後の受領時に --show task.候補ID で固有手順を開ける。
work:[{candidate,need:yes|no|unknown,why,difference,operation,args}]。yes で操作、read は後の perform で active の固有欄を併用。
uses:[{id,basis,effect}] は直近に届いた result 内の文字列の値そのものと、別の文で述べる作用。再提示は recall:[器具ID] / retrieve:[読解結果ID] 後に受領。
原文部分は fragment に basis と同一の逐字列。重複時は from_doc,at_byte 等。point 指定時はその statement。UNVERIFIED は未照合。CITED でも意味は要判断。
history:[{support:結果ID,through?:ターン番号}] または [{compare:true,through?:番号}] で当時の照合資料を返信後に受領。--show compare は現在の草案、--show support.ID は結果と利用・草案の対照。草案の任意の bindings:[{side,answer,offset?,result?,source?,quote?,why?}]。
answer は該当層の本文中の逐語。重複時は0始まり文字位置。result は grounds のID、source は reading_refs の0始まり添字。quote は本文と指定原文で一致させる逐語のみ。解釈・要約は quote を付けず why に関係を記せる。
draft 受領後に missing、必要な review と cross、finish。訂正時は新しい draft を先に返す。閉鎖後 --show impact.wording/単位番号/対応番号（各1始まり）で各対応の影響を追える。詳細は READING_ja.md。監査一致は解釈の認証を含まない。"""


def witness(product):
    mode=product.get("mode")
    value=product.get("result")
    if mode=="fetch":return [value["quote"]]
    if mode=="locate":return value["hits"]
    return []


def received_quotes(s):
    """Only returned bytes, never unreturned archive documents or whole fetched editions."""
    for tx in s.history:
        if tx["kind"]!="TURN":continue
        for row in tx["output"].get("results",[]):
            if row["op"]=="return":
                for r in row["result"]["ranges"]:
                    if r["state"]=="RETURNED":yield row["id"],r
            if row["op"]=="support":
                for r in row["result"]["basis"]:yield row["id"],r["quote"]
        for k,v in tx["output"].get("products",{}).items():
            p=tx["activity"]["products"].get(k,{})
            if p.get("mode")=="fetch":yield k,p["result"]["quote"]

def compare_returned(s,draft,comparison):
    if not comparison:return
    material=list(received_quotes(s))
    other=[]
    for miss in comparison["unmatched_examples"]:
        side=miss["side"]
        word=draft[side][miss["offset"]:][:miss["length"]]
        hits=[]
        for k,r in material:
            pos=r["text"].find(word)
            if pos<0:continue
            hits.append(dict(result=k,source=r["source"],edition=r["edition"],
                first_byte=r["begin"]+len(r["text"][:pos].encode()),repeated=r["text"].rfind(word)!=pos))
        if hits:other.append(dict(miss,receipts=hits))
    if not other:return
    comparison["returned_matches"]=other
    comparison["help"]+=" returned_matches は上記のうち既返却片と逐字一致するもの。資料登録や意味判断・利用とは区別。"

def bind(s,st,d):
    """A source number and a result ID are separate, declared dependencies."""
    rows=d.get("bindings",[])
    require(type(rows)==list,"OUTPUT_LINKS")
    if not rows:return []
    spans=links.reading_basis(s,d)["basis"]
    records=[]
    for row in rows:
        require(type(row)==dict and set(row)<=set("side answer offset result source quote why".split())
                and row.get("side") in ("reading","evaluation") and row["side"] in d,"OUTPUT_LINK")
        side=row["side"]
        body=d[side]
        phrase=text(row["answer"])
        at=row.get("offset",body.find(phrase))
        require(type(at)==int and at>=0 and body.startswith(phrase,at) and
                ("offset" in row or body.rfind(phrase)==at),"OUTPUT_ANCHOR")
        if "why" in row:text(row["why"])
        require("result" in row or "source" in row,"OUTPUT_BASIS")
        possible=[]
        if "result" in row:
            key=row["result"]
            require(key in d.get("grounds",[]) and key in d.get("by_side",{}).get(side,[key]),"OUTPUT_RESULT")
            links.basis_layer(s,st,[key],side)
            possible=witness(st["products"].get(key,{}))
            if s.seed.get("fidelity",0)>=4 and key in s.entries:
                possible=[span for k,span in received_quotes(s) if k==key]
        if "source" in row:
            i=row["source"]
            require(side=="reading" and type(i)==int and 0<=i<len(spans),"OUTPUT_SOURCE")
            possible=[spans[i]]
        rec=dict(row,offset=at)
        if "quote" in row:
            q=row["quote"]
            require(type(q)==str and q and q in phrase and any(q in w["text"] for w in possible),"OUTPUT_QUOTE")
            rec["witnesses"]=[stamp(w) for w in possible if q in w["text"]]
        records.append(rec)
    return records


def locations(s,hits):
    for h in hits:
        mark={k:h[k] for k in ("source","edition","begin","end")}
        doc=s.docs.get(h["source"])
        if doc and doc["edition"]==h["edition"] and "body" in doc:
            prefix=doc["body"].encode()[:h["begin"]]
            mark["line"]=1+sum(1 for _ in re.finditer(rb"\r\n|[\r\n]",prefix))
        yield mark


def overview(s,st,key):
    item=st["products"].get(key,{})
    if item.get("mode")=="locate":
        a=item["result"]
        return dict(extent=lib.search_extent(a),returned=len(a["hits"]),
                    first=list(locations(s,a["hits"][:8])),more=len(a["hits"])>8)
    if "counted" in item:return item["counted"]
    if key in s.entries and s.entries[key]["op"] in ("forecast","observe"):
        r=project(s.entries[key])["result"]
        if r.get("model")=="paths":
            rows=[]
            for name,path in r["paths"].items():
                move=path["changes"][-1] if path["changes"] else {}
                m=move.get("reading",{})
                rows.append(dict(id=name,expected=path["opened"]["expected"],condition=path["opened"].get("condition"),
                    test=path["opened"].get("test"),actual=path["actual"],open=path["still_open"],
                    condition_met=m.get("condition_met"),frame=m.get("frame"),exposure=move.get("exposure"),
                    condition_basis=m.get("condition_basis"),actual_basis=m.get("actual_basis")))
            return dict(paths=rows)
    return None


def feedback(s,st,d,full=False):
    bound=bind(s,st,d)
    notes={}
    for key in d.get("grounds",[]):
        detail=overview(s,st,key)
        if detail:notes[key]=detail if full or len(str(detail))<1600 else dict(show="support."+key)
    # Visible text only. Quotation marks also delimit terms, dialogue and
    # paraphrases. A miss is neither a falsehood nor an obligation to search.
    windows=lib.received_windows(s)
    misses=[]
    for side in ("reading","evaluation"):
        for m in re.finditer(r"「([^「」]+)」",d.get(side,"")):
            if not full and len(misses)>=8:break
            part=m[1].encode()
            if not any(s.docs[k]["body"].encode().find(part,a,b)>=0 for k,(_,a,b) in windows.items()):
                misses.append(dict(side=side,offset=m.start(1),length=len(m[1]),prefix=m[1][:50]))
    if not (bound or notes or misses):return None
    return dict(anchors=bound if full else len(bound),records=notes,unmatched_examples=misses,semantic="REVIEW_REQUIRED",
        help=("表示原文と逐次資料の既受領部分" if s.seed.get("fidelity",0)>=2 else "現在の表示原文")+"に逐字で見当たらない括弧内の例。草案受領後 --show compare で全候補。用語・要約等も含み、誤り認定をしない。--show support.ID で根拠と記述の対応へ。件数の対象範囲、条件と到来、当時の見通しと後知恵を区別。")


def draft_scene(s,d):
    scene=s
    if s.seed.get("fidelity",0)>=4 or (s.seed.get("fidelity",0)>=2 and any("page_bytes" in m for m in s.docs.values())):
        from .full_audit import read_journal
        # Compare at the last acceptance of this wording. Reconstructing
        # the following plan would examine a possibly unread page.
        for n in range(s.turn,0,-1):
            tx=s.history[n-1]
            if tx["kind"]!="TURN" or tx["activity"]["draft"]!=d:continue
            log=read_journal(s.root/f"t{n:07d}")
            if any(tag=="DRAFT" and v["body"]==stamp(d) for tag,v,_ in log):
                require(log[-1][1]==tx,"DRAFT_PIN")
                scene=lib.position_view(s,n-1)
                require(lib.exposed(scene)==tx["exposure"],"DRAFT_SCENE")
                break
        else:raise ValueError("NO_ACCEPTED_DRAFT")
    return scene


def page_for(s,name):
    from .reading_protocol import state, portal
    if name=="guide":
        extra=""
        if s.seed.get("fidelity",0)>=3:
            extra="\nrecall は器具台帳の結果、retrieve は fetch・locate を含む読解結果。先頭文字で区別しない。--show support.ID は参照のみ。逐次資料の読了後も reading_refs の原文座標に received:true を添えられる。--resource ID=目録JSON は資料ごとに単一オブジェクト。--show provenance は登録・取得・検索、provenance.ID は認識の射程・依存・後続記述。複数 support の $wording は同じ sections の shared_wording を引く。"
        if s.seed.get("fidelity",0)>=4:
            extra+="\n--essential で必須資料と要点。--show concordance.検索ID で検索時の前後。--show brief / archive / contrast.結果ID で進捗、保管目録、根拠と草案の対照。単独 support も履歴で同文なら shared_wording。再開は work.args.resume:停止済み開始ID と new_sign:新しい事情。同じ行で問いと射程を更新可。"
        if s.seed.get("fidelity",0)>=5:
            extra+="\n外部の concordance.検索ID は一致位置。既返却の前後には +取得ID を付ける。fetch の around:{result:検索ID,hit:0始まり,chars?:片側字数}。--show encounters.検索ID は原文位置から認識・記述へ。history:[{encounters:検索ID,through?:ターン}] で当時に戻る。"
        return GUIDE+extra+("\n逐次資料の既受領部分も含めて指定するときは原文座標に received:true。history:[{passage:{doc,line,excerpt},through?:番号}] で過去に受領した箇所と初出時点を再表示。逐次資料の locate で既受領部と現在表示を通して照合する場合は docs と received:true。" if s.seed.get("fidelity",0)>=2 else "")
    if name=="compare":
        d=state(s)["draft"]
        require(d,"NO_ACCEPTED_DRAFT")
        scene=draft_scene(s,d)
        comparison=feedback(scene,state(s),d,full=True)
        if s.seed.get("fidelity",0)>=4:compare_returned(scene,d,comparison)
        return dict(draft=d,comparison=comparison,source=links.reading_basis(scene,d))
    cmd,_,k=name.partition(".")
    if cmd=="form":
        row=int(k)
        require(1<=row<=61,"ROW_RANGE")
        item=dict(s.index.brief(row),origin={})
        s.format_item(item,portal(s))
        if s.seed.get("fidelity",0)>=5 and row in (16,21,23,24):
            item["lookup"]="--show concordance.検索ID / encounters.検索ID。前者は照合範囲、後者は座標に重なる記録。within の要素には {result:器具ID,citation:引用番号} または {result:U6のID,observation:観測ID} も使える。"
            if row!=16:
                item["lookup"]+=" 外部検索は位置のみ。必要な周辺は fetch の args={doc,around:{result:検索ID,hit:0始まり,chars?:左右字数}}。既返却片は concordance.検索ID+取得ID。"
        return item
    st=state(s)
    require(k in st["products"] or k in s.entries,"NO_PRIOR_RESULT")
    product=st["products"][k] if k in st["products"] else project(s.entries[k])
    uses=[]
    drafts=[]
    for n,t in enumerate(s.history,1):
        uses.extend(dict(turn=n,**u) for u in t.get("uses",[]) if u["id"]==k)
        if t["kind"]!="TURN":continue
        d=t["output"].get("published") or t["activity"]["draft"]
        if k in d.get("grounds",[]) and (not drafts or drafts[-1]["digest"]!=stamp(d)):
            drafts.append(dict(turn=n,digest=stamp(d),bindings=[a for a in d.get("bindings",[]) if a.get("result")==k],
                               quantified=[a for a in d.get("quantified",[]) if a.get("result")==k],
                               wording={a:d[a] for a in ("reading","evaluation") if a in d}))
    return dict(record=product,locations=list(locations(s,witness(product))),summary=overview(s,st,k),
                uses=uses,drafts=drafts,reception=lib.reception(s,k),
                qualification="履歴上の受領と出力の比較。意味の同一性・事実性や現在の再利用可能性を保証しない。")


def compact(items):
    """Share only repeated draft bodies in one display, never across receipts."""
    from collections import Counter
    counts=Counter(stamp(d["wording"]) for k,v in items.items() if k.startswith("support.")
                   for d in v["drafts"])
    if not any(n>1 for n in counts.values()):return items
    pool={}
    out=dict(items)
    for k,v in items.items():
        if not k.startswith("support."):continue
        drafts=[]
        for d in v["drafts"]:
            body=d["wording"]
            key=stamp(body)
            if counts[key]>1:
                require(pool.setdefault(key,body)==body,"WORDING_COLLISION")
                d=dict(d,wording={"$wording":key})
            drafts.append(d)
        out[k]=dict(v,drafts=drafts)
    out["shared_wording"]=pool
    return out


def expand(items):
    if "shared_wording" not in items:return items
    out=dict(items)
    pool=out.pop("shared_wording")
    used=set()
    for k,v in items.items():
        if not k.startswith("support."):continue
        drafts=[]
        for d in v["drafts"]:
            if "$wording" in d["wording"]:
                key=d["wording"]["$wording"]
                require(len(d["wording"])==1 and key in pool and stamp(pool[key])==key,"WORDING_REFERENCE")
                used.add(key)
                d=dict(d,wording=pool[key])
            drafts.append(d)
        out[k]=dict(v,drafts=drafts)
    require(used==set(pool) and compact(out)==items,"WORDING_TABLE")
    return out


def external_positions(s,key,st,result,receipts):
    """A search returns spellings, not the surrounding text or an entire edition."""
    require(len(result["coverage"])==1,"SEARCH_EDITION")
    area=result["coverage"][0]
    name,ed=area["source"],area["edition"]
    permit=s.docs[name].get("permit",{})
    require(permit.get("sha256")==ed and permit.get("manifest")==area["manifest"],"SEARCH_EDITION")
    start,stop,total=area["begin"],area["end"],area["total"]
    cursor=result["next_byte"]
    require(0<=start<=stop<=total and (stop==total if cursor is None else cursor==stop<total)
            and len(result["hits"])==len(result["lines"]),"SEARCH_SCOPE")
    # Never open acquired.bin or the operator's file for a display. Join only
    # named, published excerpts. Separate windows stay separate, even if adjacent.
    windows={}
    for rid in receipts:
        product=st["products"].get(rid,{})
        require(product.get("mode")=="fetch" and rid not in windows,"CONTEXT_FETCH")
        v=product["result"]
        q=v["quote"]
        require((q["source"],q["edition"],v["manifest"])==(name,ed,area["manifest"]),"CONTEXT_EDITION")
        require(any(k==rid and span==q for k,span in received_quotes(s)),"CONTEXT_DELIVERY")
        require(0<=q["begin"]<q["end"]<=total and q["end"]-q["begin"]==len(q["text"].encode()),"CONTEXT_LENGTH")
        windows[rid]=q
    rows=[]
    matched=set()
    last=start-1
    word=result["needle"].encode()
    for i,hit in enumerate(result["hits"]):
        a,b=hit["begin"],hit["end"]
        require(last<a<stop and b==a+len(word) and b<=total and
                (hit["source"],hit["edition"],hit["text"])==(name,ed,result["needle"]),"SEARCH_CONTEXT")
        last=a
        contexts=[]
        for rid,q in windows.items():
            if q["begin"]<=a and b<=q["end"]:
                left,right=a-q["begin"],b-q["begin"]
                buf=q["text"].encode()
                require(buf[left:right]==word,"CONTEXT_ANCHOR")
                contexts.append(dict(receipt=rid,window=[q["begin"],q["end"]],
                    before=buf[:left].decode()[-32:],after=buf[right:].decode()[:32],
                    stale=st.get("stale",{}).get(rid),superseded=rid in st.get("superseded",{})))
                matched.add(rid)
        rows.append(dict(source=name,edition=ed,begin=a,end=b,line=result["lines"][i],hit=i,
            contexts=contexts,fetch=dict(doc=name,around=dict(result=key,hit=i))))
    require(matched==set(windows),"CONTEXT_NO_HIT")
    return dict(id=key,needle=result["needle"],rows=rows,coverage=area,extent=lib.search_extent(result),
                next_byte=cursor,stale=st.get("stale",{}).get(key),superseded=key in st.get("superseded",{}),
                limit="coverage はこの回の一致開始位置。extent は継続を含む。前後は明示した fetch 片の内側だけ。"
                      "必要なら行の fetch を args に使う。長い行には around.chars。表示は concordance."+key+"+取得ID。")


def concordance(s,key,receipts=()):
    """Context clipped to the exact search material. A later receipt never enlarges it."""
    from .reading_protocol import state
    from hashlib import sha256
    st=state(s)
    p=st["products"].get(key,{})
    require(p.get("mode")=="locate","EXPECTED_LOCATE --show searches")
    result=p["result"]
    if "next_byte" in result:
        return external_positions(s,key,st,result,receipts)
    require(not receipts,"CONTEXT_RESOURCE_ONLY")
    regions=[]
    for m in result.get("coverage",[]):
        doc=s.docs[m["source"]]
        require(doc["edition"]==m["edition"] and doc["visibility"]=="current","SEARCH_EDITION")
        raw=doc["body"].encode()[m["begin"]:m["end"]]
        require(sha256(raw).hexdigest()==m["sha256"],"SEARCH_SCOPE")
        regions.append((m["source"],m["edition"],m["begin"],raw))
    if "windows" in result:
        quotes={}
        for rid,ref in received_quotes(s):
            quotes.setdefault(rid,[]).append(ref)
        # A within selector may also have been a witnessed part of an earlier locate.
        for m in result["windows"]:
            previous=st["products"].get(m["id"],{})
            if previous.get("mode")=="locate" and m["id"] not in quotes:
                quotes[m["id"]]=witness(previous)
            candidates=quotes.get(m["id"],[])
            if "selection" in m:
                entry=project(s.entries[m["id"]])
                label=m["selection"]
                if "citation" in label:
                    pos=label["citation"]
                    require(type(pos)==int and 0<=pos<len(entry["sources"]),"CITATION_INDEX")
                    q=entry["sources"][pos]
                    require(stamp(q)==label["digest"],"CITATION_RECORD")
                else:
                    require(entry["op"]=="obligations","OBSERVATION_OWNER")
                    chosen=[r for r in entry["result"]["product"]["record"] if r["id"]==label["observation"]]
                    require(len(chosen)==1 and stamp(chosen[0])==label["digest"] and
                            chosen[0]["role"]==label["role"],"OBSERVATION_RECORD")
                    q=chosen[0]["quote"]
                    require(q in entry["sources"],"OBSERVATION_QUOTE")
                candidates=[q]
            for ref in candidates:
                if (ref["source"],ref["edition"])!=(m["doc"],m["edition"]):continue
                start,end=m["begin"]-ref["begin"],m["end"]-ref["begin"]
                if not 0<=start<end<=ref["end"]-ref["begin"]:continue
                raw=ref["text"].encode()[start:end]
                seal=dict(source=m["doc"],edition=m["edition"],begin=m["begin"],end=m["end"],text=raw.decode())
                require(stamp(seal)==m["sha"],"WINDOW_DIGEST")
                regions.append((m["doc"],m["edition"],m["begin"],raw))
                break
            else:raise ValueError("SEARCH_RECEIPT --show search."+key)
        if result.get("joined"):
            name,edition,start,_=regions[0]
            data=b"".join(r[3] for r in regions)
            require(sha256(data).hexdigest()==result["joined"]["sha256"],"JOIN_LENGTH")
            regions=[(name,edition,start,data)]
    rows=[]
    # Reconstruct occurrences in search order, including intersecting windows.
    for name,edition,base,data in regions:
        needle=result["needle"].encode()
        at=data.find(needle)
        while at>=0:
            right=at+len(needle)
            left_text=data[max(0,at-128):at].decode("utf8","ignore")[-32:]
            right_text=data[right:right+128].decode("utf8","ignore")[:32]
            rows.append(dict(source=name,edition=edition,begin=base+at,end=base+right,
                             before=left_text,after=right_text))
            at=data.find(needle,at+1)
    require(len(rows)==len(result["hits"]) and all(all(row[k]==hit[k] for k in
            ("source","edition","begin","end")) for row,hit in zip(rows,result["hits"])),"SEARCH_CONTEXT")
    return dict(id=key,needle=result["needle"],rows=rows,stale=st.get("stale",{}).get(key),
                limit="前後各32文字以内。座標は一致語。検索時の照合範囲外は含めず、話者・意味の同定は読者による。")

def contrast(s,key):
    """Material for the reader's comparison. Does not settle a claim or introduce graph edges."""
    from .reading_protocol import state
    st=state(s)
    draft=st["draft"] or (s.last.get("published") or {})
    route=provenance(s,key)
    records=route["records"]
    turns={}
    for n,tx in enumerate(s.history,1):
        if tx["kind"]!="TURN":continue
        for k in tx.get("entries",{}):turns[k]=n
        for k in tx["output"].get("products",{}):turns[k]=n
    chronology=[]
    sources={}
    for k in sorted(records,key=lambda k:(turns.get(k,0),k)):
        p=st["products"].get(k,{})
        record=records[k]
        record.update(id=k,turn=turns.get(k),scope=p.get("scope",s.entries.get(k,{}).get("scope")))
        if k in s.entries:
            entry=s.entries[k]
            record["question"]=entry["question"]
            record["link"]=entry.get("scope_change")
            record["evidence"]="support."+k
            if entry["op"]=="support":record["assessment"]=project(entry)["result"]
        if p.get("interpretation"):
            o=p["interpretation"]
            record["qualifications"]={field:v for field,v in o.items() if field not in
                ("refs","id","sequence","grounds","reason","finding","extent","status","stop")}
            record["held"]={field:p[field] for field in ("points","world","fact","revision","transmission","scope_change") if field in p}
            record["basis"]=[]
            record["started"]=p.get("start")
            if "sequence" in o:record["sequence"]=o["sequence"]
            for ref in p.get("basis",[]):
                w=ref.get("witness",ref)
                if not {"source","edition","begin","end","text"}<=w.keys():continue
                ident=stamp(w)
                sources[ident]=dict(next(locations(s,[w])),id=ident,text=w["text"])
                record["basis"].append(ident)
        chronology.append(record)
    sentences=[]
    if draft:
        for row in draft.get("bindings",[]):
            if row.get("result") not in records:continue
            body=draft[row["side"]]
            at=row.get("offset",body.find(row["answer"]))
            end=at+len(row["answer"])
            sentences.append(dict(binding=row,root=row["result"]==key,begin=at,
                surrounding=body[max(0,at-120):end+120]))
    # A passage can occur in more than one returned window. Preserve each recorded delta.
    windows=[]
    for tx in s.history:
        for doc,event in (tx.get("progress") or {}).items():
            overlaps=[i for i,v in sources.items() if v["source"]==doc and v["edition"]==event["edition"]
                      and v["begin"]<event["end"] and event["begin"]<v["end"]]
            if overlaps:windows.append(dict(event,doc=doc,overlaps=overlaps))
    return dict(through=s.turn,target=key,history=chronology,windows=windows,
        sources=sorted(sources.values(),key=lambda r:(r["source"],r["edition"],r["begin"])),
        uses=route["uses"],wording=route["wording"],bindings=sentences,
        review="結果の成立順と原文座標は別。各記述の前後、留保・条件・局所の異なる働きと照合。関連づけのない箇所と解釈の妥当性は自動判定しない。")

def provenance(s,key=None):
    """A read-only join. A registration, a returned span and a claim are different records."""
    from .reading_protocol import state
    st=state(s)
    products=st["products"]
    graph=links.dependency_graph(s,st,{})[0]
    if key is None:
        register={k:dict(edition=d["permit"]["sha256"],manifest=d["permit"]["manifest"],
                         origin=d["origin"],returned=[],search=[])
                  for k,d in s.docs.items() if "permit" in d}
        for ident,p in products.items():
            if p.get("mode")=="fetch":
                q=p["result"]["quote"]
                register[q["source"]]["returned"].append(dict(id=ident,begin=q["begin"],end=q["end"],
                    edition=q["edition"],via=p["result"]["receipt"]))
            if p.get("mode")=="locate":
                for area in p["result"].get("coverage",[]):
                    if area["source"] in register:
                        register[area["source"]]["search"].append(dict(id=ident,needle=p["result"]["needle"],
                            begin=area["begin"],end=area["end"],edition=area["edition"]))
        return dict(through=s.turn,resources=register,results=sorted(set(products)|set(s.entries)),
                    meaning="登録と取得と検索開始位置を区別。取得時の原版保存と読者に返した範囲も別。空欄は不在の証明にならない。--show provenance.ID")
    require(key in products or key in s.entries,"NO_PRIOR_RESULT")
    seen={}
    todo=[key]
    while todo:
        k=todo.pop()
        if k in seen:continue
        p=products.get(k,{})
        obj=p.get("interpretation",{})
        bases=sorted(graph.get(k,()))
        row=dict(depends=bases,stale=st.get("stale",{}).get(k),mode=p.get("mode",s.entries.get(k,{}).get("op")))
        if obj:
            row.update({n:obj[n] for n in ("finding","extent","grounds","status","stop","reason") if n in obj})
            row["locations"]=list(locations(s,[b for b in p["basis"] if "source" in b]))
        if row["mode"] in ("fetch","locate"):
            row["coverage"]=overview(s,st,k) if row["mode"]=="locate" else list(locations(s,witness(p)))
        seen[k]=row
        todo.extend(bases)
    drafts=[]
    current=None
    uses=[]
    for i,t in enumerate(s.history,1):
        if t["kind"]!="TURN":continue
        for u in t.get("uses",[]):
            if u["id"] in seen:
                uses.append(dict(turn=i,id=u["id"],status=u["status"],effect=u.get("effect")))
        published=t["output"].get("published")
        d=published or t["activity"]["draft"]
        marker=(stamp(d),bool(published))
        if marker==current:continue
        current=marker
        direct=sorted(set(d.get("grounds",[])) & seen.keys())
        if direct:
            drafts.append(dict(turn=i,stage="published" if published else "draft",digest=marker[0],grounds=direct,
                bindings=[v for v in d.get("bindings",[]) if v.get("result") in seen]))
            if s.seed.get("fidelity",0)>=4:
                drafts[-1].update(root_cited=key in direct,ancestors=[k for k in direct if k!=key])
    return dict(through=s.turn,root=key,records=seen,uses=uses,wording=drafts,
                dependents=sorted(k for k,l in graph.items() if key in l),
                meaning="refs 等の明示依存を遡る。uses は受領側の申告、grounds は草案単位、bindings はその記述への対応。意味の保存は原文・留保・反証に照らして判断。変更の波及は impact.ID。")

def encounters(s,key,hit=None):
    """Inverse lookup by document, edition and overlapping byte range, never by meaning."""
    from .reading_protocol import state
    st=state(s)
    product=st["products"].get(key,{})
    require(product.get("mode")=="locate","EXPECTED_LOCATE --show searches")
    matches=product["result"]["hits"]
    require(hit is None or type(hit)==int and 0<=hit<len(matches),"ENCOUNTER_HIT")
    chosen=range(len(matches)) if hit is None else [hit]
    rows={i:dict(hit=i,**matches[i],events=[]) for i in chosen}
    events=[]
    def add(q,**event):
        if not {"source","edition","begin","end"}<=q.keys():return
        ids=[i for i,r in rows.items() if q["source"]==r["source"] and q["edition"]==r["edition"]
             and q["begin"]<r["end"] and r["begin"]<q["end"]]
        if not ids:return
        for i in ids:rows[i]["events"].append(len(events))
        events.append(dict(event,begin=q["begin"],end=q["end"],hits=ids))
    # A search can be performed much later than an observation or a draft.
    current=None
    observed={}
    for n,tx in enumerate(s.history,1):
        if tx["kind"]!="TURN":continue
        for doc,delta in (tx.get("progress") or {}).items():
            add(dict(delta,source=doc),turn=n,kind="window",delta=delta["delta"],pending=delta["pending"])
        for k,p in tx["output"].get("products",{}).items():
            if k in observed:continue
            observed[k]=n
            item=st["products"].get(k,{})
            if item.get("mode") in ("locate","externalize"):continue
            obj=item.get("interpretation",{})
            info=dict(turn=n,id=k,side=item.get("side"),scope=item.get("scope"),
                      stale=st.get("stale",{}).get(k),superseded=k in st.get("superseded",{}))
            revision=item.get("revision",{})
            if "earlier" in revision:
                info["revision"]=dict(occasion=revision["occasion"],relation=revision["relation"],
                    prior=[dict(turn=h["turn"],origin=h["origin"]) for h in revision["earlier"]])
            for q in links.evidence_spans(s,st,k):
                add(q,kind="fetch" if item.get("mode")=="fetch" else "basis",
                    **info,**{name:obj[name] for name in ("finding","extent","stop","status","reason") if name in obj})
            if item.get("row")!=30:continue
            for j,q in enumerate(item.get("effects",{}).get("paths",[])):
                add(q,kind="path",**info,index=j,context=q["context"],action=q["action"],
                    follow=dict(path=k,index=j,through=s.turn))
        for k in tx.get("entries",{}):
            for q in links.evidence_spans(s,st,k):
                add(q,kind="instrument",turn=n,id=k,op=s.entries[k]["op"])
        published=tx["output"].get("published")
        draft=published or tx["activity"].get("draft")
        mark=(stamp(draft),bool(published))
        if not draft or mark==current:continue
        current=mark
        if draft.get("reading_refs"):
            scene=lib.position_view(s,n-1)
            if published:scene=draft_scene(s,draft)
            for j,q in enumerate(links.reading_basis(scene,draft)["basis"]):
                add(q,kind="published" if published else "draft",turn=n,source_index=j,
                    wording=[b for b in draft.get("bindings",[]) if b.get("source")==j])
    # Keep the revision order, including omission of a previous binding.
    # The search itself may have prompted the change, even without a per-hit link.
    ids={key}|{event["id"] for event in events if "id" in event}
    uses=[]
    wording=[]
    last=None
    for n,tx in enumerate(s.history,1):
        if tx["kind"]!="TURN":continue
        uses.extend(dict(turn=n,use=u) for u in tx.get("uses",[]) if u["id"] in ids)
        published=tx["output"].get("published")
        d=published or tx["activity"].get("draft")
        mark=(stamp(d),bool(published))
        if not d or last==mark:continue
        last=mark
        direct=sorted(ids.intersection(d.get("grounds",[])))
        wording.append(dict(turn=n,published=bool(published),grounds=direct,
                            bindings=[b for b in d.get("bindings",[]) if b.get("result") in ids]))
    return dict(through=s.turn,search=key,needle=product["result"]["needle"],
                rows=list(rows.values()),events=events,uses=uses,wording=wording,
                stale=st.get("stale",{}).get(key),superseded=key in st.get("superseded",{}),
                limit="指定検索の位置と重なる記録。events は0始まり。窓・根拠の重なりは語への注目や判断の証明を含まない。"
                      "経路の更新は history に follow、上流は --show contrast.ID、下流は --show impact.ID。")
