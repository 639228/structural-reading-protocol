"""Saved evidence auditor. Its lexical tables and routing do not call the reader."""
import argparse
import itertools
import re
from pathlib import Path
from .r4_store import NORM, encode, parse, read, sha

PEOPLE=("葵","澪")
OBJECTS=("灯","札")
PLACES=("舟着場","広場")
PEOPLE_B=("帰る人","番人")
LEX={"H":{},"A":{},"C":{}}
for place,person,obj in itertools.product(PLACES,(*PEOPLE,"その人"),OBJECTS):
    LEX["H"][f"{place}で、{person}は{obj}に手を伸ばした。"]=(place,person,obj)
for person,obj,(tail,v) in itertools.product(PEOPLE,OBJECTS,(("残した","yes"),("残さなかった","no"))):
    LEX["A"][f"{person}は{obj}を{tail}。"]=(person,obj,v)
for b,(tail,v) in itertools.product(PEOPLE_B,(("だった","yes"),("ではなかった","no"))):
    LEX["C"][f"それは{b}のため{tail}。"]=(b,v)
EXTRA={"版注の記述も確かめよ":"0-18","引用元を特定せよ":"R5","当時の読みからの更新を示せ":"R18"}


def lines(path):
    return [parse(x) for x in path.read_bytes().splitlines()]


def sense(slot,t,b):
    if t=="……。":
        return "unknown"
    fact=LEX[slot].get(t)
    if fact is None:
        return "contract"
    if slot=="C":
        if fact[0]==b[3]:
            return fact[1]
        return "other" if fact[1]=="yes" else "unknown"
    if slot=="A":
        return fact[-1] if list(fact[:2])==b[1:3] else "unknown"
    if fact[0]!=b[0] or fact[2]!=b[2]:
        return "different"
    if fact[1]=="その人":
        return "antecedent"
    return "same" if list(fact)==b[:3] else "different"


def oracle(p,reused,lookup,progress,out):
    q=p["question"]
    scope="行為と目的" if "行為と目的" in q else "行為" if "行為" in q else None
    phases,windows,calls,ops=progress
    facts=[None,None,None]
    out.update(current=facts,past_reader=p["recognition"],scope=scope,basis=[],components={},handoffs=[],reused=None)
    if p["extra"]:
        out["handoffs"].append([EXTRA[p["extra"]],p["extra"]])

    def finish(reason,value="not-tested",owner=None):
        out.update(reason=reason,contribution=value)
        if q=="手掛かりの箇所を示せ":
            coords={r["id"]:[r["episode"],r["id"]] for r in p["past"]}
            out["location"]=coords.get((p["locator"] or {}).get("id"))
        if out["components"].get("C")=="other":
            out["purpose_detail"]=dict(requested_beneficiary="unresolved",observed="different-beneficiary")
        if owner:
            out["handoffs"].append([owner,reason])
        return out,phases,windows,calls,ops

    def invalid(reason):
        return dict(reason="contract:"+reason,contribution="outside-contract"),phases,windows,calls,ops

    named=re.fullmatch(r"第([1-9][0-9]{0,2})回の箇所([A-Za-z0-9_-]{1,24})に今の(行為|行為と目的)の根拠はあるか",q)
    scenes={"・".join(s):list(s) for s in itertools.product(PLACES,PEOPLE,OBJECTS)}
    conditional=next((s for k,s in scenes.items() if scope and q==f"手掛かりが{k}の場面なら、そこに今の{scope}の根拠はあるか"),None)
    scene_only=q in {f"手掛かりは{k}の場面か" for k in scenes}
    now=q in ("今の回の行為を述べよ","今の回の行為と目的を述べよ")
    if not (named or conditional or scene_only or now or q in ("","手掛かりの箇所を示せ")):
        return invalid("question-grammar")
    ranks=[]
    for raw in p["later"]:
        t=raw.rstrip(" ")
        if t=="……。":
            continue
        kind=next((k for k in ("H","A","C") if t in LEX[k]),None)
        if not kind:
            return invalid("N-grammar")
        ranks.append("HAC".index(kind))
        f=LEX[kind][t]
        if kind=="A" and f[2]=="yes":
            facts[:2]=f[:2]
        if kind=="C" and f[1]=="yes" and facts[0]:
            facts[2]=f[0]
    if ranks!=sorted(set(ranks)):
        return invalid("N-grammar")
    if not named and not conditional:
        return finish("scene-only" if scene_only else "current-only" if now else "no-history-demand")
    if reused:
        out["reused"]=reused
        return finish("already-checked")
    if facts[0] is None or scope=="行為と目的" and facts[2] is None:
        return finish("meaning-unresolved",owner="R10")
    i=named[2] if named else (p["locator"] or {}).get("id")
    row=next((r for r in p["past"] if r["id"]==i and (not named or r["episode"]==int(named[1]))),None)
    if not row:
        return finish("reference-unfixed",owner="0-1")
    if row["role"]=="未確定":
        return finish("role-unresolved",owner="0-8")
    if row["access"]=="不可":
        return finish("inaccessible","unresolved","0-6")
    scene=conditional or [row["place"],row["person"],row["object"]]
    if named and (None in scene or scene[1:]!=facts[:2]):
        return finish("binding-unfixed",owner="0-1")
    if conditional and scene[1:]!=facts[:2]:
        return finish("different-current-target")
    binding=scene+[facts[2]]
    def phase(name):
        phases.append(["0-17","R4",name,i,NORM])
        ops.append(["register",name,i])
    def inspect(slot):
        windows.append([i,slot])
        ops.append(["get",i,slot])
        reply=lookup(i,slot)
        if reply[0]!="text":
            return None,reply
        if reply[2]!=row["version"]:
            return None,["contract","version"]
        raw=bytes.fromhex(reply[1])
        value=sense(slot,raw.decode().rstrip(" "),binding)
        calls.append((["call",slot,binding,reply[1],["window",len(windows),i,slot]],value))
        if value=="contract":
            return None,["contract",{"H":"heading","A":"action","C":"purpose"}[slot]+"-grammar"]
        out["basis"].append([i,row["version"],slot,reply[1],value])
        return value,None
    def problem(err):
        if err[0]=="inaccessible":
            return finish("inaccessible","partial" if out["components"].get("A")=="yes" else "unresolved","0-6")
        return finish(":".join(err),"outside-contract" if err[0]=="contract" else "unconfirmed")
    if conditional:
        phase("candidate")
        h,err=inspect("H")
        if err:
            return problem(err)
        if h!="same":
            return finish({"unknown":"candidate-unresolved","different":"nonmaterial","antecedent":"antecedent"}[h],
                          owner="R1" if h=="antecedent" else None)
    phase("full")
    a,err=inspect("A")
    if err:
        return problem(err)
    out["components"]["A"]=a
    if scope=="行為と目的":
        out["components"]["C"]="unexamined"
    if a!="yes":
        return finish("action-"+a,{"no":"absent","unknown":"unresolved"}[a])
    if scope=="行為":
        return finish("action-sufficient","present")
    c,err=inspect("C")
    if err:
        return problem(err)
    out["components"]["C"]=c
    return finish("purpose-"+c,"present" if c=="yes" else "partial")


class ReplayGap(Exception):
    """The next conditional branch has no usable execution evidence."""


def inspect(run,vault,authority,delivery,depth=0,issues=None):
    bad,gaps=issues if issues is not None else ([],[])
    def load(path,seq=False):
        try:
            return lines(path) if seq else read(path)
        except FileNotFoundError:
            gaps.append("missing:"+path.name)
        except (ValueError,UnicodeError):
            bad.append("invalid:"+path.name)
        return None
    def match(value,expected,label):
        if value is not None and encode(value)!=encode(expected):
            bad.append(label)
    def seqmatch(actual,expected,label):
        if actual is None:
            return
        if actual!=expected:
            if actual==expected[:len(actual)] and len(actual)<len(expected):
                gaps.append("incomplete:"+label)
            else:
                bad.append(label)
    p=load(vault/"pre.json")
    cat=load(vault/"catalog.json")
    intake=load(authority/(vault.name+".intake.json"))
    ready=load(run/"pre.json")
    route=load(run/"route.jsonl",True)
    wire=load(run/"wire.jsonl",True)
    store=load(run/"store.jsonl",True)
    meter=load(run/"meter.jsonl",True)
    stop=load(run/"stop.json")
    inbox=load(run/"inbox.json")
    rc=load(run/"exit.json")
    match(rc,[0,0],"process-exit")
    model=read(Path(__file__).with_name("r4_model.json"))
    seal=load(authority/(run.name+".execution.json"))
    if seal:
        match(seal.get("model"),sha(Path(__file__).with_name("r4_model.json").read_bytes()),"model-anchor")
        if intake is not None:
            match(seal.get("intake"),intake,"intake-anchor")
        match(seal.get("run"),run.name,"run-binding")
        match(seal.get("vault"),vault.name,"vault-binding")
        for name,digest in seal["channels"].items():
            f=run/name
            if f.is_file() and sha(f.read_bytes())!=digest:
                if name.endswith(".jsonl") and sha(f.read_bytes()) in seal.get("prefixes",{}).get(name,[]):
                    gaps.append("sealed-prefix:"+name)
                else:
                    bad.append("seal:"+name)
    complete=False
    deferred=set()
    window_evidence=[]
    expected_route=[]
    measured_windows=[]
    required_windows=[]
    trace_complete=False
    if p is not None and cat is not None:
        match(intake,sha(encode([p,cat])),"source-anchor")
        reused=None
        if ready:
            match(ready["pre"],p,"PRE")
            hist=ready["history"]
            if hist:
                if depth or any(Path(hist[k]).name!=hist[k] for k in ("run","vault")):
                    bad.append("history-bound")
                else:
                    old=run.parent/hist["run"]
                    ov=vault.parent/hist["vault"]
                    old_report=assess(old,ov,authority,depth+1)
                    oldseal=authority/(old.name+".json")
                    if oldseal.exists():
                        match(hist["seal"],{oldseal.name:sha(oldseal.read_bytes())},"history-anchor")
                    elif hist["seal"]:
                        gaps.append("missing:history/"+oldseal.name)
                    if ready["reused"] and old_report["verdict"]!="PASS_LIMITED":
                        # Re-auditing an earlier run today does not change the PRE
                        # that the later reader actually received at that time.
                        gaps.extend("history/"+old.name+"/"+g for g in old_report["gaps"])
                        bad.extend("history/"+old.name+"/"+v for v in old_report["violations"])
                        deferred.add("independent-history-eligibility")
                        reused=ready["reused"]
                        if ov.resolve()!=vault.resolve() or reused.get("run")!=old.name:
                            bad.append("history-reuse")
                        if (old/"stop.json").is_file():
                            match(reused.get("contribution"),read(old/"stop.json").get("contribution"),"history-contribution")
                    if old_report["verdict"]=="PASS_LIMITED" and ov.resolve()==vault.resolve():
                        previous=read(old/"stop.json")
                        if previous["contribution"] in ("present","absent","partial") and previous["reason"]!="inaccessible":
                            reused=dict(run=old.name,contribution=previous["contribution"])
            match(ready["reused"],reused,"history-reuse")
        elif wire and wire[0][0]==["pre"] and wire[0][1][0]=="ok":
            reused=wire[0][1][1][1]
            deferred.add("independent-history-eligibility")
        expected_store=[]
        progress=([],[],[],[])
        expected_route,windows,calls,ops=progress

        def lookup(i,slot):
            # The independent copy is observed now. A reply is observed on a
            # historical channel. Neither observation can stand in for the other.
            key=[i,slot]
            meta=cat[i][slot]
            source_path="original/"+i+"."+slot
            state={"window":key,"independent_original":"unverified",
                   "store_response":None,"broker_response":None,"physical_read":None,
                   "comparison_basis":None}
            window_evidence.append(state)
            try:
                original=(vault/source_path).read_bytes()
            except OSError as exc:
                gaps.append(("missing:" if isinstance(exc,FileNotFoundError) else "unreadable:")+source_path)
                state["independent_original"]="unavailable-at-audit"
                deferred.add("independent-original-comparison:"+i+"."+slot)
                original=None
            else:
                if len(original)==meta["size"] and sha(original)==meta["sha"]:
                    state["independent_original"]="matches-catalog"
                else:
                    bad.append("independent-original")
                    state["independent_original"]="catalog-mismatch"
                    original=None

            records=[event for event in store or [] if event[1:3]==key]
            replies=[event[3] for event in records if event[0]=="reply"]
            reads=[event for event in records if event[0]=="read"]
            deliveries=[answer[1] for msg,answer in wire or []
                        if msg==["get",i,slot] and answer[0]=="ok"]
            if not replies:
                deferred.add("physical-acquisition-outcome:"+i+"."+slot)
            if not deliveries:
                deferred.add("broker-delivery:"+i+"."+slot)
            if store is not None:
                state["physical_read"]=reads[0][3:] if reads else None
            if replies:
                state["store_response"]=replies[0][0]
            if deliveries:
                state["broker_response"]=deliveries[0][0]
            if len(replies)>1 or len(reads)>1:
                bad.append("store-access")
            if replies and deliveries and replies[0]!=deliveries[0]:
                bad.append("supply")
                deferred.add("dependent-semantic-result")
                state["comparison_basis"]="conflicting-store-and-broker"
                raise ReplayGap
            if not replies and not deliveries:
                deferred.update(("dependent-semantic-result","dependent-route-suffix","required-delivery-scope"))
                gaps.append("unresolved:runtime-reply:"+i+"."+slot)
                raise ReplayGap
            reply=replies[0] if replies else deliveries[0]
            # When only the broker survived, this constrains the child-facing
            # projection. It supplies no observation of the storage outcome.
            kind=reply[0]
            state["comparison_basis"]="store-reply" if replies else "broker-reply-only"
            expected_store.append(["open",i,slot])
            if kind=="inaccessible":
                expected_store.append(["reply",i,slot,reply])
                return reply
            if kind=="text":
                raw=bytes.fromhex(reply[1])
                if len(raw)>192 or len(raw)!=meta["size"] or sha(raw)!=meta["sha"] or reply[2]!=meta["version"]:
                    bad.append("recorded-text/catalog")
                    raise ReplayGap
                if original is not None and original!=raw:
                    bad.append("independent-original")
                if original is None and intake!=sha(encode([p,cat])):
                    gaps.append("unverified:comparison-input:"+i+"."+slot)
                    raise ReplayGap
                state["comparison_basis"] += ("+independent-original" if original is not None else "+catalog-digest")
                expected_store.append(["read",i,slot,len(raw),sha(raw)])
            elif kind=="contract" and reply==["contract","size"]:
                if original is not None:
                    raw=original[:193]
                    expected_store.append(["read",i,slot,len(raw),sha(raw)])
                elif reads:
                    expected_store.append(reads[0])
                if meta["size"]<=192 and reads and reads[0][3]<=192:
                    bad.append("unsupported-size-rejection")
            elif reply==["integrity","material-changed"]:
                if reads:
                    expected_store.append(reads[0])
                    if meta["size"]<=192 and reads[0][3:]==[meta["size"],meta["sha"]]:
                        bad.append("unsupported-integrity-rejection")
                    else:
                        bad.append("material-changed")
            else:
                bad.append("invalid-runtime-reply")
                raise ReplayGap
            expected_store.append(["reply",i,slot,reply])
            return reply

        known={}
        try:
            result,expected_route,windows,calls,ops=oracle(p,reused,lookup,progress,known)
            complete=True
        except ReplayGap:
            result=None

        def check_progress(actual,expected,label):
            # Beyond the last justified decision the allowable suffix is unknown.
            prefix=actual if complete or actual is None else actual[:len(expected)]
            seqmatch(prefix,expected,label)

        required_windows=[[c[0][4][2],c[0][1]] for c in calls]
        check_progress(store,expected_store,"store-access")
        check_progress(route,expected_route,"0-17")
        if expected_route:
            target=expected_route[0][3]
            direct=expected_route[0][2]=="full"
            for event in store or []:
                if event[0]=="open" and (event[1]!=target or (direct and event[2]=="H")):
                    bad.append("store-access")
        if inbox is not None and inbox.get("owner_starts"):
            bad.append("owner-fanout")
        if result is None and stop is not None:
            # These claims were already determined before the unsupported read.
            # Pending components (e.g. C="unexamined") are not final claims.
            for field in ("current","past_reader","scope"):
                if field not in stop or stop[field]!=known[field]:
                    bad.append("historical-judgment")
            for component,value in known["components"].items():
                if value!="unexamined" and stop.get("components",{}).get(component)!=value:
                    bad.append("historical-judgment")
            if stop.get("basis",[])[:len(known["basis"])]!=known["basis"]:
                bad.append("historical-judgment")
        if result is not None:
            match(stop,result,"historical-judgment")
            handoffs=result.get("handoffs",[])
            received=[dict(kind="candidate",run=run.name,owner=o,dependency=d,judgment=p["question"],
                           restart="reassess-after-owner-evidence") for o,d in handoffs]
            match(inbox,dict(candidate_receipts=handoffs,received=received,owner_starts=[]),"owner-fanout")
        if wire is not None:
            expected_ops=[["pre"],*ops]+([["stop",result]] if complete else [])
            check_progress([x[0] for x in wire if x[0][0]!="retry-get"],expected_ops,"wire-order")
            for index,(msg,answer) in enumerate(wire):
                if msg[0]=="retry-get":
                    previous=wire[index-1] if index else None
                    if not previous or previous!=[["get",*msg[1:]],answer] or answer[0]!="ok":
                        bad.append("invalid-retransmission")
            supplies=[e[3] for e in expected_store if e[0]=="reply"]
            check_progress([x[1] for x in wire if x[0][0]=="get"],[["ok",s] for s in supplies],"supply")
            if wire:
                match(wire[0][1],["ok",[p,reused]],"pre-disclosure")
            for req,reply in wire:
                if req[0]=="register" and (reply[0]!="ok" or reply[1].get("source")!=NORM or sha(reply[1].get("body","").encode())!="ac5f8cd76bb3406a7a26a4c5b36ec8f225d4c04471df05e6bbb46dfc487aed5d"):
                    bad.append("procedure")
                if req[0]=="stop":
                    match(reply,["ok","stopped"],"terminal-ack")
        if meter is not None:
            if not meter or meter[:1]!=[["start",sha(encode(model))]]:
                (bad if meter else gaps).append("meter-start")
            ended=meter[-1:]==[["end"]]
            trace_complete=ended and bool(meter) and meter[0]==["start",sha(encode(model))]
            if not ended:
                gaps.append("meter-end")
            timeline=[]
            expected_time=[]
            by_window={(call[4][2],call[1]):call for call,value in calls}
            transactions=[row[0] for row in wire] if wire is not None else []
            for pos,request in enumerate(transactions):
                op=request[0]
                if op=="pre":
                    continue
                expected_time.append(["rpc","stop"] if op=="stop" else ["rpc",*request])
                if op in ("get","retry-get") and tuple(request[1:]) in by_window:
                    following=transactions[pos+1] if pos+1<len(transactions) else []
                    if following!=["retry-get",*request[1:]]:
                        expected_time.append(["compare",*request[1:]])
            groups=[]
            for event in meter[1:-1] if ended else meter[1:]:
                if event[0]=="rpc":
                    timeline.append(event)
                elif event[0]=="call":
                    origin=event[4]
                    if len(origin)==4 and origin[0]=="window" and origin[3]==event[1]:
                        measured_windows.append(origin[2:4])
                    else:
                        bad.append("actual-arguments/origin")
                    timeline.append(["compare",origin[2] if len(origin)>3 else None,event[1]])
                    groups.append([event,[]])
                elif groups:
                    groups[-1][1].append(event)
                else:
                    bad.append("orphan-meter-event")
            if ["rpc","stop"] in timeline and any(e[0]=="compare" for e in timeline[timeline.index(["rpc","stop"])+1:]):
                bad.append("comparison-causal-order")
            if wire is not None and complete:
                seqmatch(timeline,expected_time,"comparison-causal-order")
            check_progress([g[0] for g in groups],[call for call,value in calls],"actual-arguments/origin")
            for event,trace in groups[len(calls):] if not complete else []:
                # A measured call and its raw argument still constrain its
                # internal line path, even without evidence of a physical read.
                slot,binding,raw=event[1:4]
                value=sense(slot,bytes.fromhex(raw).decode().rstrip(" "),binding)
                paths=model["paths"][slot+"/"+value]
                if trace not in paths and (ended or not any(path[:len(trace)]==trace for path in paths)):
                    bad.append("impossible-line-path")
            for (event,trace),(call,value) in zip(groups,calls):
                paths=model["paths"][call[1]+"/"+value]
                if trace not in paths:
                    if not ended and any(path[:len(trace)]==trace for path in paths):
                        gaps.append("meter-prefix")
                    else:
                        bad.append("impossible-line-path")
    if delivery:
        final=load(authority/(run.name+".json"))
        paths=["dispatch.json","receipt.json"]
        actual={n:sha((run/n).read_bytes()) for n in paths if (run/n).exists()}
        if final:
            if seal:
                match(final["execution"],sha((authority/(run.name+".execution.json")).read_bytes()),"execution-link")
            for n,d in actual.items():
                if final["delivery"].get(n)!=d:
                    bad.append("delivery-seal:"+n)
        # A registered route also supports delivery checks when the oracle
        # can establish only a prefix. Do not turn an unknown route into [].
        delivery_route=expected_route if complete else route
        if delivery_route:
            match(load(run/"dispatch.json"),dict(sender="R20-B",target="R4",run=run.name,route=delivery_route),"dispatch")
            receipt=load(run/"receipt.json")
            if receipt:
                match(receipt["route"],delivery_route,"receipt-scope")
                match(receipt["receiver"],"R4","recipient")
                if trace_complete:
                    match(receipt.get("windows",[]),measured_windows,"receipt-windows")
                if complete:
                    match(receipt.get("required_windows",[]),required_windows,"receipt-required-scope")
                if not bad and not gaps:
                    match(receipt["verdict"],"PASS_LIMITED","receipt-finding")
        elif actual and (complete or delivery_route==[]):
            bad.append("unregistered-delivery")
    return dict(verdict="VIOLATION" if bad else "UNCONFIRMED" if gaps else "PASS_LIMITED",
                violations=sorted(set(bad)),gaps=sorted(set(gaps)),route=expected_route,required_windows=required_windows,windows=measured_windows,
                replay_scope=("response-conditioned" if deferred else "determined") if complete else "prefix-only",
                deferred=sorted(deferred),window_evidence=window_evidence)


def assess(run,vault,authority,depth=0):
    issues=([],[])
    try:
        return inspect(Path(run),Path(vault),Path(authority),True,depth,issues)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
        return dict(verdict="VIOLATION",violations=sorted(set(issues[0]+["malformed-evidence:"+type(exc).__name__])),gaps=sorted(set(issues[1])))


def receive(run,vault,authority):
    dispatch=read(run/"dispatch.json")
    if dispatch!={"sender":"R20-B","target":"R4","run":run.name,"route":lines(run/"route.jsonl")}:
        raise ValueError("unbound dispatch")
    finding=inspect(run,vault,authority,False)
    return dict(receiver="R4",**finding)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for field in ("run","vault","authority"):
        parser.add_argument(field,type=Path)
    args=parser.parse_args()
    print(encode(assess(**vars(args))).decode())

