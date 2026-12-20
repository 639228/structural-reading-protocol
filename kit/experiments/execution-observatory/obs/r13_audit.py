"""Read-only reconstruction of an archived run. No product controller is imported."""
import argparse
import re
from pathlib import Path
from .r13_data import admit, digest, encode, load, parse, write
from .r13_oracle import A, B, D, TERMS, Oracle, fields


class Reconstruction:
    def __init__(self,folder,model,nonce,recovered=None):
        self.q,self.catalog,self.data=admit(folder)
        self.data.update(recovered or {})
        self.nonce=nonce
        self.model=model
        self.refs={}
        self.calls={}
        self.oracle=Oracle(model)
        self.wire=[]
        self.phases=[]
        self.facts={}
        self.observed=[]
        self.pending=[]
        self.ctx={k:self.q[k] for k in ("version","scene","u","t","main")}
        self.available=set(self.q["focus"]).intersection(self.data)
        self.result=None

    def exchange(self,op,arg=None,reply=None):
        self.oracle.log.append(["rpc",op])
        self.wire.append([[op,arg],[True,reply]])

    def enter(self,phase):
        self.exchange("register",phase)
        self.phases.append(phase)

    def compare_row(self,i):
        p=self.data.get(i)
        if i in self.facts:
            ref=dict(n=i,offset=p["offset"],size=p["size"],sha=p["sha"],version=self.q["version"],
                     scene=self.q["scene"],u=self.q["u"],point=self.q["t"],
                     received=["pre" if i in self.q["focus"] else "ack",self.nonce,i,p["sha"]])
            self.exchange("raw-ref",ref)
            self.exchange("reuse",dict(ref,function="F",call=self.calls[i],source=self.model["sha256"],
                                       runtime=self.model["runtime"],args=digest(encode([self.ctx,p])),
                                       result=self.refs[i],binding=self.facts[i]))
            return
        if i not in self.available:
            if i in self.q["focus"]:
                return
            self.exchange("get",i,p)
            if p is None:
                return
            self.exchange("ack",["ack",self.nonce,i,p["sha"]])
            self.available.add(i)
        value=self.oracle.identify(self.ctx,p)
        self.calls[i]=len(self.calls)+1
        self.refs[i]=value
        self.facts[i]=digest(encode(["F",self.ctx,p,value]))
        self.observed.append(i)

    def stop(self,out,why,owner=None):
        q=self.q
        checks=["checked" if out in {"required","negative","handoff"} else "limited",
                "checked" if out in {"required","negative"} else "not-applicable" if out=="pending" else "not-reached",
                "checked" if out=="required" or why=="quote" or q["note"] else "not-applicable"]
        orig=[fields(self.data[i])[4] for i in self.observed if fields(self.data[i])[3] not in {"N","Q"}]
        kinds={"AかBか":"answer",q["u"]+"案を採決にかけたい":"proposal"}
        applies=out=="required" or why=="processed"
        actions=[fields(self.data[i])[-1] for i in self.observed if fields(self.data[i])[3]=="N" and fields(self.data[i])[-1] in TERMS]
        self.result=dict(target=q["u"],point=q["t"],main=q["main"],basis=q["known"],
                         response_target=q["u"] if applies else None,
                         **{"class":kinds.get(orig[0]) if applies and len(orig)==1 else None},
                         processing=actions[-1] if why=="processed" and actions else None,
                         prior_requirement_processed=False,route=list(self.phases),outcome=out,reason=why,owner=owner,pending=self.pending,
                         companions=[x for x in q["known"] if x["kind"] in {"cause","prediction","desire"}],
                         evidence=self.observed,delivery=[["R20-B","R13",checks]] if self.phases else [])
        self.result["items"] = [dict(item=item,status=status,target=q["u"],
                                    positions=list(self.observed) if status in {"checked","limited"} else [])
                                for item,status in zip(("distinction","target-and-class","desire"),checks)] if self.phases else []
        self.exchange("finish",self.result)

    def derive(self):
        q=self.q
        idx=self.catalog
        focus=q["focus"]
        projection=[{k:r[k] for k in ("n","u","lane")} for r in idx["rows"]]
        local=[r for r in projection if r["u"]==q["u"]]
        initial=[self.data[i] for i in focus if i in self.data]
        self.exchange("pre",reply=dict(nonce=self.nonce,source=self.model["sha256"],runtime=self.model["runtime"],request=q,rows=projection,focus=initial,links=idx["links"],complete=idx["complete"]))
        main=q["main"]
        if main=="全件が処理されたか":
            return self.stop("unsupported","quantifier","0-16")
        reported={"既知の事実を記述せよ":"fact","既知の期待を記述せよ":"prediction","既知の原因を記述せよ":"cause"}
        if main in reported:
            return self.stop("no-start","known" if reported[main] in [x["kind"] for x in q["known"]] else "premise-missing")
        status_only=main=="何がまだ決まっていないか"
        if status_only and any(x["kind"]=="fact" and x["quote"] in {B,D} for x in q["known"]):
            return self.stop("no-start","known")
        roles=[fields(p)[3:] for p in initial]
        open_fixed=["N",A] in roles or any(x["kind"]=="fact" and x["quote"]==A for x in q["known"])
        direct=(status_only and "状態" in [r["lane"] for r in local]) or (
            not status_only and main!="この場面の待ちに効くのは何か" and open_fixed and any(a not in {"Q","N"} for a,_ in roles))
        if not direct:
            links=idx["links"]
            sign=any((who not in {"N","Q"} and (word in {"AかBか","返してほしい","異議を申し立てる","和解したい"} or word.endswith("案を採決にかけたい")))
                     or (who=="N" and word in {A,B,D,"返答を待って採決を中断した"}) for who,word in roles)
            located=bool(q["note"] and any(projection[i-1]["lane"] in {"引用","発話"} for i in links))
            if not links or not (sign or located):
                return self.stop("no-start","no-candidate")
            self.enter("candidate")
            for i in focus:
                self.compare_row(i)
                if i not in self.data:
                    return self.stop("unconfirmed","inaccessible")
            for i in links[:2]:
                if i not in self.facts:
                    self.compare_row(i)
                if i not in self.data:
                    return self.stop("unconfirmed","inaccessible")
                only_claim=(idx["complete"] and set(links)<=self.facts.keys()
                            and not {"手続","状態"}.intersection(r["lane"] for r in local)
                            and (bool(q["note"]) or set(self.refs.values())=={"quote"}))
                out,val=self.oracle.relation(self.ctx,"candidate",[self.data[n] for n in sorted(self.facts)],
                                             None,"attribution-only" if only_claim else "limited")
                if out=="handoff":
                    return self.stop(out,"other-owner",val)
                if out=="nonmaterial":
                    return self.stop(out,val)
                if out=="material":
                    break
            else:
                return self.stop("unconfirmed","window-limit" if len(links)>2 else
                                 "no-additional" if idx["complete"] else "location-unknown")
        self.enter("full")
        eligible={"状態","発話","手続"} if status_only else {"発話","状態","手続","引用"}
        ns=[r["n"] for r in local if r["lane"] in eligible]
        if len(ns)>8:
            return self.stop("unconfirmed","window-limit")
        for i in sorted(ns,key=lambda n:(n not in self.facts,n)):
            self.compare_row(i)
        cover="inaccessible" if any(i not in self.data for i in ns) else "complete" if idx["complete"] else "location-unknown"
        body=[self.data[i] for i in ns if i in self.data]
        timeline=self.oracle.state(self.ctx,[p for p in body if p["lane"] in {"状態","手続"} or status_only and p["lane"]=="発話"],cover)
        seq=timeline["timeline"]
        self.pending=[i for i,word in seq if word in {B,D}]
        if status_only:
            value=timeline["status"]
            outcomes={"pending":("pending","state"),"blank-vote-closed":("pending",value),
                      "proposal-decided":("resolved",value),"answer-recorded":("resolved",value),
                      "closed-without-answer":("resolved",value)}
            return self.stop(*outcomes.get(value,("unconfirmed",value)))
        return self.stop(*self.oracle.relation(self.ctx,"full",body,timeline,cover))


_UNREAD = object()
_CORE = {"admission.json","model.json","prior.json","wire.json","meter.jsonl",
         "route.json","result.json","exit.json","source/request.json","source/catalog.json"}


def _hex(value, length):
    return isinstance(value,str) and re.fullmatch("[a-f0-9]{%d}" % length,value) is not None


def _positions(value):
    return isinstance(value,list) and all(type(i) is int and 1<=i<=16 for i in value) and len(set(value))==len(value)


def _report(record):
    arrays={"basis","companions","delivery","evidence","items","pending","route"}
    texts={"target","main","outcome","reason"}
    optional={"class","owner","processing","response_target"}
    return (isinstance(record,dict) and set(record)==arrays|texts|optional|{"point","prior_requirement_processed"}
            and type(record["point"]) is int and 1<=record["point"]<=16
            and type(record["prior_requirement_processed"]) is bool
            and all(isinstance(record[k],list) for k in arrays)
            and all(isinstance(record[k],str) for k in texts)
            and all(record[k] is None or isinstance(record[k],str) for k in optional)
            and all(isinstance(x,dict) for k in ("items","basis","companions") for x in record[k])
            and all(_positions(record[k]) for k in ("pending","evidence")))


def _wire_event(event):
    if not isinstance(event,list) or len(event)!=2:
        return False
    request,response=event
    return (isinstance(request,list) and len(request)==2 and isinstance(request[0],str)
            and isinstance(response,list) and len(response)==2 and type(response[0]) is bool)


def _evidence_shape(name, value):
    if name=="wire.json":
        return isinstance(value,list) and all(_wire_event(e) for e in value)
    if name=="route.json":
        return isinstance(value,list) and all(p in ("candidate","full") for p in value)
    if name=="exit.json":
        return type(value) is int
    if name=="admission.json":
        return (isinstance(value,dict) and set(value)=={"nonce","present"} and _hex(value["nonce"],32)
                and _positions(value["present"]) and sorted(value["present"])==value["present"])
    if name=="source/request.json":
        return isinstance(value,dict) and set(value)==set("contract version scene u t main side focus known note".split())
    if name=="source/catalog.json":
        return isinstance(value,dict) and set(value)=={"rows","links","complete"} and isinstance(value["rows"],list)
    if name=="result.json":
        return _report(value)
    if name=="prior.json":
        return value is None or (isinstance(value,dict) and set(value)=={"point","seal","outcome"}
                                and type(value["point"]) is int and _hex(value["seal"],64) and _report(value["outcome"]))
    return isinstance(value,dict)


def _check_seal(folder, recorded, admission, prior, complete_channels, bad, gaps):
    required=set(_CORE)
    row_pattern=r"source/rows/([1-9]|1[0-6])\.bin"
    if admission is not _UNREAD:
        required.update(f"source/rows/{i}.bin" for i in admission["present"])
    previous=folder/"previous"
    if previous.is_dir():
        required.add("previous/seal.json")
        try:
            nested=load(previous/"seal.json")
            if isinstance(nested,dict):
                required.update("previous/"+key for key in nested)
        except (OSError,ValueError):
            gaps.append("previous seal unavailable")
    if recorded is _UNREAD:
        return
    for key in sorted(required-recorded.keys()):
        bad.append(["seal omission",key])
    for key, fingerprint in recorded.items():
        parts=key.split("/")
        if any(part in ("",".","..") or ":" in part or chr(92) in part for part in parts):
            bad.append(["invalid seal path",key])
            continue
        local=list(parts)
        while local and local[0]=="previous":
            local.pop(0)
        entry="/".join(local)
        nested=len(local)!=len(parts)
        if entry not in _CORE and not re.fullmatch(row_pattern,entry) and not (nested and entry=="seal.json"):
            bad.append(["unexpected seal member",key])
            continue
        if key not in required and (not nested and admission is not _UNREAD or
                                    nested and not previous.is_dir() and prior is None):
            bad.append(["unexpected seal member",key])
            continue
        if not _hex(fingerprint,64):
            bad.append(["invalid seal digest",key])
            continue
        f=folder/key
        if not f.resolve().is_relative_to(folder.resolve()):
            bad.append(["invalid seal path",key])
            continue
        try:
            actual=digest(f.read_bytes())
        except OSError:
            gaps.append(["seal unavailable",key])
            continue
        if actual!=fingerprint:
            # A truncated channel can be a consistent prefix. Its independent sequence
            # check decides whether a concrete contradictory event was observed.
            if entry in ("meter.jsonl","wire.json") and key not in complete_channels:
                gaps.append(["channel fingerprint",key])
            else:
                bad.append(["seal fingerprint",key])
    rows=folder/"source/rows"
    if rows.is_dir() and admission is not _UNREAD:
        for f in rows.iterdir():
            if "source/rows/"+f.name not in required:
                bad.append(["unadmitted archived row",f.name])


def assess(folder):
    report, _ = _assess(Path(folder))
    return report


def _assess(folder):
    bad=[]
    gaps=[]
    model=load(Path(__file__).with_name("r13_model.json"))
    def evidence(name):
        try:
            value=load(folder/name)
        except (OSError,ValueError):
            gaps.append(name)
            return _UNREAD
        if not _evidence_shape(name,value):
            bad.append(["evidence type/structure",name])
            return _UNREAD
        return value

    saved=evidence("model.json")
    if saved is not _UNREAD and encode(saved)!=encode(model):
        bad.append("model identity")
    if digest(Path(__file__).with_name("r13_match.py").read_bytes())!=model["sha256"]:
        gaps.append("unsupported source")
    wire=evidence("wire.json")
    source_request=evidence("source/request.json")
    source_catalog=evidence("source/catalog.json")
    admission=evidence("admission.json")
    try:
        if any(item is _UNREAD for item in (admission,source_request,source_catalog)):
            raise ValueError("admission unavailable")
        source=folder/"source"
        req,cat,available=admit(source)
        if any(i>req["t"] for i in admission["present"]) or set(available)-set(admission["present"]):
            bad.append("admission presence")
        lost=set(admission["present"])-set(available)
        recovered={}
        if lost:
            gaps.append(["archived source missing",sorted(lost)])
            # A receipt supplies a copy only if every pinned physical coordinate matches.
            for (op,arg),(ok,reply) in (wire if wire is not _UNREAD else []):
                copies=reply["focus"] if ok and op=="pre" else [reply] if ok and op=="get" and isinstance(reply,dict) else []
                for p in copies:
                    n=p.get("n")
                    if n in lost:
                        raw=bytes.fromhex(p["raw"])
                        expected=dict(cat["rows"][n-1],version=req["version"],scene=req["scene"],raw=raw.hex())
                        if encode(expected)==encode(p) and digest(raw)==expected["sha"] and len(raw)==expected["size"]:
                            recovered[n]=p
                        else:
                            bad.append(["source/receipt mismatch",n])
            if set(recovered)!=lost:
                raise OSError("source not recoverable")
        reconstruction=Reconstruction(source,model,admission["nonce"],recovered)
        reconstruction.derive()
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        reconstruction=None
        gaps.append("source: "+str(exc))
    def sequence(actual,wanted,complete,label):
        for i,(a,b) in enumerate(zip(actual,wanted)):
            if encode(a)!=encode(b):
                bad.append([label,i,"unexpected event"])
                break
        else:
            if len(actual)>len(wanted) or complete and len(actual)!=len(wanted):
                bad.append([label,"length"])
            elif len(actual)<len(wanted):
                gaps.append([label,"prefix"])
    if wire is not _UNREAD:
        for i,event in enumerate(wire):
            if not event[1][0]:
                bad.append(["denied request",i])
    rp=evidence("result.json")
    route=evidence("route.json")
    rc=evidence("exit.json")
    if rc is not _UNREAD and rc!=0:
        bad.append(["process exit",rc])
    # Independently bind the predecessor through its actual saved source and sealed outcome.
    history=evidence("prior.json")
    previous=folder/"previous"
    prior_out=None
    complete_channels=set()
    if previous.is_dir():
        try:
            old_report, prior_channels = _assess(previous)
            complete_channels.update("previous/" + key for key in prior_channels)
            if old_report["verdict"]=="VIOLATION":
                bad.append("previous violation")
            elif old_report["verdict"]!="PASS_LIMITED":
                gaps.append("previous incomplete")
            prev_q,prev_cat,_=admit(previous/"source")
            now_q,now_cat,_=admit(folder/"source")
            prior_out=load(previous/"result.json")
            anchor=dict(seal=digest((previous/"seal.json").read_bytes()),point=prev_q["t"],outcome=prior_out)
            if (history is not _UNREAD and encode(history)!=encode(anchor)) or prev_q["t"]>=now_q["t"] or encode(prev_cat["rows"])!=encode(now_cat["rows"][:prev_q["t"]]) or (prev_q["version"],prev_q["scene"])!=(now_q["version"],now_q["scene"]):
                bad.append("prior binding")
        except (OSError,ValueError,KeyError,TypeError):
            gaps.append("previous evidence")
    elif history is not None and history is not _UNREAD:
        gaps.append("predecessor missing")
    if reconstruction is not None:
        if wire is not _UNREAD:
            if encode(wire)==encode(reconstruction.wire):
                complete_channels.add("wire.json")
            sequence(wire,reconstruction.wire,bool(wire and wire[-1][0][0]=="finish"),"wire")
        expected=dict(reconstruction.result)
        if prior_out and expected["reason"]=="processed":
            expected["prior_requirement_processed"]=(prior_out.get("outcome")=="required" and
                prior_out.get("target")==expected["target"] and prior_out.get("class")==expected["class"])
        if rp is not _UNREAD and encode(rp)!=encode(expected):
            bad.append("outcome/stop/delivery")
        if route is not _UNREAD and encode(route)!=encode(reconstruction.phases):
            bad.append("registration")
    meter=[]
    try:
        for row in (folder/"meter.jsonl").read_bytes().splitlines():
            try:
                meter.append(parse(row))
            except ValueError:
                gaps.append("meter undecodable")
                break
    except OSError:
        gaps.append("meter missing")
    if reconstruction is not None:
        want=[["start",model["sha256"],model["runtime"],model["bytecode"]],*reconstruction.oracle.log,["end",model["sha256"]]]
        if encode(meter)==encode(want):
            complete_channels.add("meter.jsonl")
        sequence(meter,want,bool(meter and meter[-1]==want[-1]),"meter")
    # Check observed calls against the original admission even when another channel is absent.
    try:
        q=load(folder/"source"/"request.json")
        for i,event in enumerate(meter):
            if event[0]=="call":
                context=event[2][0]
                if any(encode(context.get(k))!=encode(q[k]) for k in ("version","scene","u","t","main")):
                    bad.append(["call scope",i])
    except (OSError,ValueError,TypeError,IndexError,KeyError,AttributeError):
        gaps.append("call evidence")
    # Recheck every observable comparison locally, even if the full schedule is unverifiable.
    index=0
    while index<len(meter):
        event=meter[index]
        if not isinstance(event,list) or not event or event[0]!="call":
            index+=1
            continue
        try:
            _,which,args=event
            trace=Oracle(model)
            method={"F":trace.identify,"S":trace.state,"R":trace.relation}[which]
            method(*args)
            actual=meter[index:index+len(trace.log)]
            sequence(actual,trace.log,bool(actual and actual[-1][0]=="return"),"observed "+which)
        except (ValueError,TypeError,IndexError,KeyError,AttributeError):
            bad.append(["invalid measured call",index])
        index+=1
    recorded=evidence("seal.json")
    _check_seal(folder,recorded,admission,history,complete_channels,bad,gaps)
    report = dict(verdict="VIOLATION" if bad else "UNCONFIRMED" if gaps else "PASS_LIMITED",
                  contradictions=bad,gaps=gaps)
    return report, complete_channels


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("run",type=Path)
    ap.add_argument("report",type=Path)
    args=ap.parse_args()
    report=assess(args.run)
    write(args.report,report)
    print(report["verdict"])


if __name__=="__main__":
    main()
