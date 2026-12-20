"""Independent finite reconstruction from admission, received bytes and instrumented calls."""
import ast
import sys
from pathlib import Path
from .q16_data import digest, encoded, load, parse, pin, require, store


def demands(p):
    text=p["request"]
    for index, change in enumerate(p.get("amendments",[]),1):
        require((change["old"],change["unit"],change["order"])==(text,p["run"],index),"REVISION")
        text=change["new"]
    ordered=[]
    if text.startswith("判定〈"):
        ordered.append(text.removeprefix("判定〈").removesuffix("〉"))
    pending=list(reversed(p["roots"]))
    nodes={n["id"]:n for n in p["draft"]}
    seen=set()
    while pending:
        key=pending.pop()
        if key in seen:
            continue
        seen.add(key)
        node=nodes[key]
        if node["kind"] in ("引用","例"):
            continue
        if node["kind"]=="主張" and node["text"] not in ordered:
            ordered.append(node["text"])
        pending.extend(reversed(node["refs"]))
    return ordered, ("E16-B" if text.startswith("根拠を評価〈") else "R20-B")


def entries(path):
    return [parse(b) for b in path.read_bytes().splitlines()]


def verdict(value, reason, route, checks=None):
    return {"verdict":value,"reason":reason,"route":route,"items":checks or []}


class EvidenceGap(Exception):
    pass


def meaning(method,line):
    _,_,key,kind,body=line.split("|")
    if method!="行為":
        return ("yes" if body.find(method.partition("=")[2])>=0 else "no"),"literal"
    if kind=="引用":
        return "no","quoted"
    words={("台詞","すみません"):"yes",("台詞","申し訳ない"):"yes",
           ("台詞","戸を開ける"):"no",("台詞","謝らない"):"no",("描写","頭を上げる"):"no"}
    val=words.get((kind,body),"unknown")
    return val,{"yes":"positive","no":"negative","unknown":"unknown"}[val]


def _match_paths(raw):
    """Line paths of the pinned, single-line Q16 guards in source order."""
    if sys.implementation.name != "cpython" or sys.version_info < (3, 10):
        raise EvidenceGap("METER_RUNTIME_UNSUPPORTED")

    def supported(ok):
        if not ok:
            raise EvidenceGap("METER_SOURCE_UNSUPPORTED")

    try:
        module = ast.parse(raw)
    except (SyntaxError, ValueError) as exc:
        raise EvidenceGap("METER_SOURCE_UNSUPPORTED") from exc
    matches = [node for node in module.body
               if isinstance(node, ast.FunctionDef) and node.name == "match"]
    supported(len(matches) == 1)
    fn = matches[0]
    signature = ast.parse("def match(unit, index, line, method): pass").body[0].args
    supported(ast.dump(fn.args) == ast.dump(signature) and not fn.decorator_list
              and len(fn.body) == 6)
    unpack, *guards, fallback = fn.body
    expected_unpack = ast.parse('_, speaker, key, kind, body = line.split("|")').body[0]
    supported(ast.dump(unpack) == ast.dump(expected_unpack) and unpack.lineno == unpack.end_lineno)

    # meaning() selects the branch independently from the observed arguments.
    # Check the pinned predicates as well as the return bodies: a shape with
    # different semantics is not evidence for this finite path model.
    schema = (
        ("literal", 'method.startswith("表記=")', '"yes" if method[3:] in body else "no"'),
        ("quoted", 'kind == "引用"', '"no"'),
        ("positive", 'kind == "台詞" and body in ("すみません", "申し訳ない")', '"yes"'),
        ("negative", '(kind, body) in (("台詞","戸を開ける"),("台詞","謝らない"),("描写","頭を上げる"))', '"no"'),
    )
    prefix = [unpack.lineno]
    paths = {}
    for guard, (branch, predicate, answer) in zip(guards, schema):
        supported(isinstance(guard, ast.If) and not guard.orelse and len(guard.body) == 1)
        supported(guard.lineno == guard.test.end_lineno and guard.lineno > prefix[-1]
                  and ast.dump(guard.test) == ast.dump(ast.parse(predicate, mode="eval").body))
        ret = guard.body[0]
        supported(isinstance(ret, ast.Return) and ret.lineno == ret.end_lineno
                  and ret.lineno > guard.lineno
                  and ret.value is not None and ast.dump(ret.value) == ast.dump(ast.parse(answer, mode="eval").body))
        prefix.append(guard.lineno)
        paths[branch] = (*prefix, ret.lineno)
    supported(isinstance(fallback, ast.Return) and fallback.lineno == fallback.end_lineno
              and fallback.lineno > prefix[-1] and isinstance(fallback.value, ast.Constant)
              and fallback.value.value == "unknown")
    paths["unknown"] = (*prefix, fallback.lineno)
    return paths


def measured(loc,p,wanted):
    path=loc/"meter.jsonl"
    if not path.exists():
        raise EvidenceGap("METER_UNAVAILABLE")
    rows=entries(path)
    source=Path(__file__).with_name("q16_worker.py")
    raw=pin(source,p["code"]["q16_worker.py"])
    if not rows:
        raise EvidenceGap("METER_EMPTY")
    require(rows[0]==["start",p["code"]["q16_worker.py"]],"METER_ID")
    paths = _match_paths(raw)
    complete=rows[-1]==["end",p["code"]["q16_worker.py"]]
    trace=iter(rows[1:-1] if complete else rows[1:])
    exhausted = object()

    def take():
        value = next(trace, exhausted)
        if value is exhausted and not complete:
            raise EvidenceGap("METER_INCOMPLETE")
        return value

    for args, outcome, branch in wanted:
        require(take() == ["call", args, digest(args[2].encode())], "MEASURED_ARGUMENTS_OR_MISSING_CALL")
        for lineno in paths[branch]:
            event = take()
            require(isinstance(event, list) and len(event) == 2 and event[0] == "line"
                    and type(event[1]) is int and event[1] == lineno, "MEASURED_LINE_PATH")
        require(take() == ["return", outcome], "MEASURED_RETURN")
    require(next(trace, exhausted) is exhausted, "EXTRA_MEASURED_CALL")
    if not complete:
        raise EvidenceGap("METER_INCOMPLETE")


def replay(loc,p,product,route):
    obligations,owner=demands(p)
    wire=entries(loc/"wire.jsonl")
    events=iter(wire)
    def pull(name):
        e=next(events,None)
        require(e is not None and e[0]==name,"ORDER_"+name)
        return e[1]
    def sent(op,uid=None):
        name,key,raw=pull("sent")
        require((name,key)==(op,uid),"WIRE_"+op)
        return parse(bytes.fromhex(raw))
    entry="evaluate" if owner=="E16-B" else "read"
    require(pull("entry")==[entry,p["run"]],"ENTRY_BINDING")
    for prior in p.get("other_routes",[]):
        require(pull("prior_route")==prior,"OTHER_ROUTE")
    pre=sent("pre")
    proj={k:p[k] for k in ("request","draft","roots","run")}
    proj.update(amendments=p.get("amendments",[]),units=[{k:m[k] for k in ("id","order","speaker","chapter")} for m in p["units"]])
    require(pre==proj,"PRE")
    scope=[]
    wanted=[]
    scans=[]
    holes=[]
    access=[]
    supplied={}
    if obligations:
        require(pull("register")==["0-16 量化検証",obligations] and sent("activate") is True,"REGISTRATION")
        require(route==owner,"DIRECT_OWNER")
    else:
        require(route is None,"NONFIRE_DISPATCH")
    state="nonfire"
    if len(obligations)>1:
        state="composite_held"
    elif obligations:
        form,chapter,speaker,cut,method=obligations[0].split("|")
        if form not in {"全称","唯一","不存在"}:
            state="unsupported"
        else:
            scope=[u for u in p["units"] if chapter in ("*",u["chapter"]) and speaker in ("*",u["speaker"])
                   and (cut=="*" or u["order"]<=int(cut))]
            certain=set()
            state="unresolved"
            for unit in scope:
                uid=unit["id"]
                require(pull("get")==uid,"OVERREAD_OR_SCOPE")
                availability=p["catalog"][uid]
                rows=[]
                if availability=="available":
                    require(pull("open")==uid,"OPEN")
                    # A failed open produces a response without a byte-read.
                    idx=next(i for i,e in enumerate(wire) if e==["open",uid])
                    if wire[idx+1][0]=="read":
                        who,hexraw=pull("read")
                        raw=bytes.fromhex(hexraw)
                        require(who==uid and digest(raw)==unit["sha"] and len(raw)==unit["size"],"SOURCE_PIN")
                        try:
                            lines=raw.decode().splitlines()
                            valid=2<=len(lines)<=33 and lines[0]=="#"+uid+"|"+unit["speaker"]
                            for i,line in enumerate(lines[1:],1):
                                cols=line.split("|")
                                valid=valid and len(cols)==5 and cols[:2]==[str(i),unit["speaker"]] and bool(cols[2]) and cols[3] in ("台詞","引用","描写") and bool(cols[4])
                                rows.append([uid,i,line])
                        except UnicodeError:
                            valid=False
                        require(pull("structure")==[uid,"valid" if valid else "invalid"],"STRUCTURE")
                        packet=sent("get",uid)
                        require(packet==({"status":"ok","rows":rows,"bytes":hexraw} if valid else {"status":"invalid"}),"SUPPLIED_BYTES")
                    else:
                        packet=sent("get",uid)
                        require(packet in ({"status":"missing"},{"status":"denied"}),"OPEN_FAILURE")
                else:
                    packet=sent("get",uid)
                    require(packet=={"status":availability},"ACCESS")
                supplied[uid]=packet["status"]
                if packet["status"]!="ok":
                    access.append([uid,packet["status"]])
                    holes.append([uid,packet["status"]])
                    continue
                matches=[]
                for _,i,line in rows:
                    value,branch=meaning(method,line)
                    wanted.append(([uid,i,line,method],value,branch))
                    scans.append([uid,i,value])
                    matches.append(value)
                    if value=="yes":
                        if form=="全称":
                            break
                        if form=="不存在":
                            state="refuted"
                            break
                        key=line.split("|")[2]
                        if key=="?":
                            holes.append([uid,"instance"])
                        else:
                            certain.add(key)
                        if len(certain)>=2:
                            state="refuted"
                            break
                if form=="全称" and "yes" not in matches and "unknown" not in matches:
                    state="refuted"
                if state=="refuted":
                    break
                if "unknown" in matches and (form!="全称" or "yes" not in matches):
                    holes.append([uid,"meaning"])
            if state!="refuted" and scope and not holes:
                state="refuted" if form=="唯一" and not certain else "supported"
    expected={"obligations":obligations,"state":state,"S":[u["id"] for u in scope],"I":scans}
    if len(obligations)==1 and form in ("全称","不存在","唯一"):
        if state=="refuted" and (form!="唯一" or len(certain)>1):
            why="decisive_witness"
        elif state=="unresolved":
            why="insufficient_evidence" if scope else "empty_scope"
        else:
            why="sufficient_scope"
        expected.update(stop={"reason":why,"last_semantic_position":scans[-1][:2] if scans else None},
                        handoff={"0-4":{"Pq":obligations[0],"verification":state},
                                 "0-6":access,"R17":"not_requested"})
    require(pull("stop")==product==expected,"SEMANTIC_OR_STOP")
    require(sent("finish") is True and next(events,None) is None,"AFTER_STOP")
    # Independent retained acquisition transcript per unit against wire and selected set.
    actual={f.name for f in loc.glob("provider-*.json")}
    exp={"provider-"+k+".json" for k in supplied}
    require(not actual-exp,"PROVIDER_EXTRA")
    if exp-actual:
        raise EvidenceGap("PROVIDER_RECEIPT_MISSING")
    for uid in supplied:
        seq=[e for e in wire if (e[0]=="open" and e[1]==uid)
             or (e[0] in ("read","structure") and e[1][0]==uid)]
        require(load(loc/("provider-"+uid+".json"))==seq,"PROVIDER_RECEIPT")
    measured(loc,p,wanted)
    # Only evaluated axes are marked. A syntactically recognized out-of-contract
    # duty has no completed range or method examination.
    ran=bool(scope)
    checks=[] if not obligations else [
        [1,"bounded" if ran else "unreached",expected["S"]],
        [2,"bounded" if ran else "unreached",state],
        [3,"bounded_method" if ran else "unreached",len(wanted)],
        [4,"bounded" if ran and form=="不存在" else "not_applicable",holes],
        [5,"bounded" if ran else "unreached",state],
        [6,"bounded",len(scans)],[7,"bounded" if ran else "unreached",expected["S"]],
        [8,"received",owner]]
    return verdict("UNCONFIRMED" if state in ("unsupported","composite_held") else "PASS_LIMITED","finite_reconstruction",route,checks)


def assess(loc,p,product,route):
    try:
        report=replay(loc,p,product,route)
    except (EvidenceGap,FileNotFoundError,PermissionError) as exc:
        report=verdict("UNCONFIRMED",str(exc),route)
    except (ValueError,TypeError,IndexError,KeyError,StopIteration) as exc:
        report=verdict("VIOLATION",str(exc),route)
    return report


def receive(loc,p,product,route):
    require(route in ("R20-B","E16-B"),"AUDIT_OWNER")
    report=assess(loc,p,product,route)
    store(loc/"delivery.json",report)
    return report


def check_nonfire(loc,p,product):
    report=assess(loc,p,product,None)
    store(loc/"nonfire-check.json",report)
    return report


def inspect_saved(manager,anchor,authority,output):
    try:
        p=parse(pin(Path(manager)/"admission.json",anchor))
        loc=Path(authority)/p["run"]
        require(pin(loc/"admission.json",anchor)==encoded(p) or load(loc/"admission.json")==p,"ADMISSION")
        saved=load(Path(output)/"run.json")
        if (loc/"failure.json").exists():
            require(saved==load(loc/"failure.json"),"FAILURE_CHANGED")
            reason=saved["failure"]
            return verdict("VIOLATION" if reason in ("MATERIAL_CHANGED","CATALOG_BINDING","CODE_ID","CODE_SET","ANCHOR_MISMATCH") else "UNCONFIRMED",reason,None)
        live=replay(loc,p,saved["result"],saved["route"])
        wire=entries(loc/"wire.jsonl")
        delivered={e[1][1]:parse(bytes.fromhex(e[1][2]))["status"] for e in wire if e[0]=="sent" and e[1][0]=="get"}
        require(saved["entry"]==wire[0][1][0] and saved["other_routes"]==p.get("other_routes",[]),"ENTRY_OR_OTHER_ROUTE")
        observed=saved["result"]
        require(saved["observations"]==dict(available=p["catalog"],supplied=delivered,scope=observed["S"],
                inspected=observed["I"],unrequested=[u for u in observed["S"] if u not in delivered]),"OBSERVATION_AXES")
        terminal=load(loc/"terminal.json")
        require(saved["run"]==p["run"] and saved["admission"]==anchor and
                saved["audit"]==live==load(loc/("delivery.json" if saved["route"] else "nonfire-check.json")) and saved["links"]==load(loc/"links.json"),"RECEIPT")
        expected={"run":digest(encoded(saved)),"wire":digest((loc/"wire.jsonl").read_bytes()),
                  "meter":digest((loc/"meter.jsonl").read_bytes()),"audit":digest(encoded(live))}
        require(terminal==expected,"TERMINAL_BINDING")
        return live
    except (FileNotFoundError,PermissionError,EvidenceGap) as exc:
        return verdict("UNCONFIRMED",str(exc),None)
    except (ValueError,KeyError,IndexError,TypeError,StopIteration) as exc:
        return verdict("VIOLATION",str(exc),None)


def audit_text_quantify(q,r):
    from .text_evidence import stamp
    require(q["form"] in {"all","none","unique","at_least","exists","exactly","at_most"} and
            type(q["threshold"])==int and (q["threshold"]>=0 if q["form"] in {"at_most","exactly"} else q["threshold"]>0),"BOUND")
    require(r["S"]==q["domain"] and stamp(r["S"])==q["domain_sha"],"UNIVERSE")
    seen=[]
    pulls=[]
    absent=[]
    yes=set()
    state="UNRESOLVED"
    for uid in r["S"]:
        row=next((x for x in q["interpretations"] if x["id"]==uid),None)
        if row:pulls.append(uid)
        if not row or not row["available"]:
            absent.append(uid)
            continue
        m=q["method"]
        if m["kind"]=="literal":
            outcome=["no","yes"][row["quote"]["text"].find(m["needle"])>=0]
        else:
            votes=[v["truth"]for v in row["relations"] if (v["subject"],v["predicate"],v["voice"])==
                   (row["subject"],m["predicate"],"assertion")]
            outcome=votes[0] if votes and votes[0] in ("yes","no") and all(x==votes[0] for x in votes) else "unknown"
        seen.append([uid,outcome])
        if outcome=="yes":yes.add(row["subject"])
        if outcome=="unknown":absent.append(uid)
        if (q["form"],outcome) in (("all","no"),("none","yes")) or q["form"]=="unique" and len(yes)>=2:
            state="REFUTED"
            break
        if q["form"] in {"exactly","at_most"} and len(yes)>=1+q["threshold"]:
            state="REFUTED"
            break
        if q["form"] in {"exists","at_least"} and len(yes)>=(1 if q["form"]=="exists" else q["threshold"]):
            state="SUPPORTED"
            break
    else:
        if q["closed"] and not absent and seen:
            truth={"none":not yes,"all":True,"unique":len(yes)==1,"exactly":len(yes)==q["threshold"],"at_most":len(yes)<=q["threshold"]}
            state="SUPPORTED" if truth.get(q["form"],False) else "REFUTED"
    require(r["requests"]==pulls and r["I"]==r["meter"]==seen and r["missing"]==absent and
            r["state"]==state and r["basis"]==("LITERAL" if q["method"]["kind"]=="literal" else "INTERPRETATION"),"FALSE_COVERAGE")
