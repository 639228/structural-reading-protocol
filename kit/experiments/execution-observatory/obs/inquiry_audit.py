"""Independent finite-state and evidence audit, with dependency-local gaps."""
import itertools
import json
from pathlib import Path
from .inquiry_store import load,sha

def lines(path):
    return [json.loads(x) for x in path.read_bytes().splitlines()]

def local_domains(rows, j):
    universe = {None, "葵", "澪", "陸"}
    material = [(loc, line) for loc, edition, kind, line in rows
                if (edition, kind) == (j["版"], "本文")]
    split = any(line == j["対象"] + "の参照欄は昼夜で分かれる。" for _, line in material)
    domains, names, report = {}, {}, {}
    for s in j["条件"]:
        prefix = "［" + s + "］" + j["対象"]
        constraints = []
        named = set()
        for person in universe - {None}:
            for loc, line in material:
                if line == prefix + "は" + person + "を指す。":
                    constraints.append((loc, {person}))
                elif line == prefix + "は" + person + "を指さない。":
                    constraints.append((loc, universe - {person}))
                elif line == prefix + "の候補欄に" + person + "がある。":
                    named.add(person)
        possible = {v for v in universe if all(v in permitted for _, permitted in constraints)}
        conflicts = {loc for (a, left), (b, right) in itertools.combinations(constraints, 2)
                     if left.isdisjoint(right) for loc in (a, b)}
        if not possible:
            state, values = "矛盾保留", []
        elif None not in possible and len(possible) == 1:
            state, values = "確定", sorted(possible)
        else:
            values = sorted(named & possible)
            state = "競合" if len(values) > 1 else "開放"
        domains[s], names[s] = possible, named
        report[s] = dict(state=state, values=values, conflict_sources=sorted(conflicts))
    return domains, names, split, report


def enumerate_cells(rows, j):
    domains, names, split, _ = local_domains(rows, j)
    worlds = [dict(zip(domains, vs)) for vs in itertools.product(*domains.values())]
    return worlds, names, split

def rivals(p):
    j=p["j"]
    domains,n,_,_=local_domains(p["rows"],j)
    pairs={}
    for s in j["条件"]:
        values=domains[s]
        if j["変数"]=="参照先":
            pairs[s]=sorted(n[s]&values) if len(values)>1 else []
        elif j["変数"]=="時制":
            pairs[s]=[] if any(r[1:3]==[j["版"],"本文"] and r[3].startswith("［"+s+"］"+j["対象"]+"の用例は")
                               for r in p["rows"]) else ["過去","現在"]
        else:
            pairs[s]=["共通","分割"] if j["変数"]=="条件" else ["支持あり","支持なし"]
    return pairs

def faithful(p):
    j=p["j"]
    subject=j["対象"]
    forms={"参照先":{subject+"の参照先を説明せよ"},
           "時制":{subject+"の用例の時制を確認せよ"},"歴史的支持":{subject+"の歴史的支持を確認せよ"}}
    if set(j["条件"])=={"昼","夜"}:
        forms["参照先"].add(subject+"の参照先を昼夜別に説明せよ")
    req=p["request"]
    if req["完了"]!="記述":
        return req["原文"]=={"一手":"この判断の次の一手を一つ決めよ","候補提示":"確認候補を示せ"}.get(req["完了"])
    old=p["old"] if p["occasion"]=="更新" else None
    return req["原文"] in forms.get(j["変数"],set()) and (not old or
                all(old[k]==j[k] for k in ("対象","版","変数")))

def layout_relations(p):
    old=p["old"]
    other="Y" if old["対象"]=="X" else "X"
    rows=p["rows"]+p["new"]
    evidence={(v,kind,line) for _,v,kind,line in rows}
    def has(v,kind,line): return (v,kind,line) in evidence
    edition=old["版"]
    source={s:{t for t in ("X","Y") if has(edition,"本文","［"+s+"］"+old["対象"]+"の参照根拠は"+t+"の欄である。")} for s in old["条件"] if s in p["j"]["条件"] and old["変数"]=="参照先"}
    result={}
    for loc,v,kind,line in p["new"]:
        if kind!="本文" or line not in {other+"の参照欄は昼夜で"+suffix+"。" for suffix in ("共通する","分かれる")}:
            continue
        state="関係未識別"
        if source and all(names=={old["対象"]} for names in source.values()):
            state="非関与"
        elif line.endswith("分かれる。") and has(edition,"説明",other+"は昼夜共通の欄で説明できる"):
            for s,names in source.items():
                if names!={other}: continue
                if v==edition:
                    state="独立残差"
                    break
                at={ver:{i for i in range(1,4) if has(ver,"本文",f"［{s}］{other}の参照欄は位置{i}にある。")} for ver in ("現稿","旧稿")}
                if {v,edition}!=set(at): continue
                for i,k in itertools.product(range(1,4),repeat=2):
                    if at["旧稿"]=={i} and at["現稿"]=={k} and has(edition,"索引",f"旧稿の{i}は現稿の{k}に対応する。"):
                        state="独立残差"
        result[loc]=state
    return result

def missing_candidates(p):
    j, old = p["j"], p["old"]
    domains, names, _, _ = local_domains(p["rows"], j)
    active = {s for s,domain in domains.items() if None in domain}
    if (not old or old["関係"]!="条件別" or not active.issubset(old["条件"])
            or any(old[k]!=j[k] for k in ("対象","版","変数"))):
        return []
    missing = []
    for s in active:
        for value in (names[s] & domains[s]) - set(old["候補"]):
            text = f"［{s}］{j['対象']}の候補欄に{value}がある。"
            missing.extend(dict(版=j["版"],対象=j["対象"],条件=s,変数=j["変数"],値=value,出典=loc)
                           for loc,v,kind,line in p["rows"] if (v,kind,line)==(j["版"],"本文",text))
    return sorted(missing,key=lambda item:item["出典"])


def connected_scope(rows, scope):
    shared = scope["対象"]+"の参照欄は昼夜で共通する。"
    if any(r[1:]==[scope["版"],"本文",shared] for r in rows):
        return dict(scope, 条件=["昼","夜"])
    return scope


def formation_expectation(p):
    j, old, catalog = p["j"], p["old"], p["candidates"]
    if j["変数"] != "参照先":
        return "停止", None, None
    domains, names, split, _ = local_domains(p["rows"], j)
    # None is allowed exactly while a referent has not been asserted and
    # the constraints remain compatible. It is never a named alternative.
    scope = {s for s, domain in domains.items() if None in domain}
    if not scope:
        return "停止", None, {"reason":"全確定" if all(domains.values()) else "矛盾保留"}
    texts = {line for _, edition, kind, line in p["rows"] if (edition, kind) == (j["版"], "説明")}
    evidence = [("同対象・同版の共通欄説明", j["対象"]+"は昼夜共通の欄で説明できる" in texts),
                ("同対象・同版の欄分割根拠", split)]
    missing = [label for label, found in evidence if not found]
    if missing:
        return "停止", None, {"reason":"説明との差未識別", "missing":missing}
    if (old and all(old[k] == j[k] for k in ("対象","版","変数"))
            and not scope.difference(old["条件"]) and old["関係"] == "条件別"):
        if missing_candidates(p):
            return "更新候補配送", None, None
        return "停止", None, {"reason":"既存問いで被覆"}
    if len(catalog) == 1:
        c = catalog[0]
        if (scope == {c["条件"]} and (c["対象"], c["版"]) == (j["対象"], j["版"])
                and (c["手法"], c["access"], c["依存"]) == ("参照欄", "可", None)):
            return "直接確認", None, None
    q = dict(j, 条件=sorted(scope), 候補=sorted(set.union(*(names[s] for s in scope))), 関係="条件別")
    return "形成", q, None


def reference_update(p, *, external_layout=True):
    old = p["old"]
    before, _, _, prior = local_domains(p["rows"], old)
    rows = p["rows"] + p["new"]
    after, _, _, current = local_domains(rows, old)
    held = sorted(s for s, domain in after.items() if not domain)
    fixed = sorted(s for s, domain in after.items() if domain and None not in domain)
    active = sorted(set(after) - set(fixed) - set(held))
    material = [(loc,text) for loc,edition,kind,text in rows
                if (edition,kind) == (old["版"],"本文")]
    incoming = {r[0] for r in p["new"]}
    subject = old["対象"]
    split = subject+"の参照欄は昼夜で分かれる。"
    common = subject+"の参照欄は昼夜で共通する。"
    binding = sorted(loc for loc,text in material if text == split)
    separate = old["関係"] == "条件別" and binding and all(text != common for _,text in material)
    changed, basis, added = set(), set(), set()
    for s in fixed:
        value, = after[s]
        sentence = f"［{s}］{subject}は{value}を指す。"
        basis.update(loc for loc,text in material if text == sentence)
        if after[s] != before[s]:
            changed.add(s)
    for s in active:
        new_names = set(current[s]["values"]) - set(prior[s]["values"]) - set(old["候補"])
        for name in new_names:
            sentence = f"［{s}］{subject}の候補欄に{name}がある。"
            witnesses = {loc for loc,text in material if text == sentence and loc in incoming}
            if witnesses:
                basis.update(witnesses)
                added.add(name)
                changed.add(s)
    if not incoming and p["request"]["完了"]=="記述":
        for item in missing_candidates(p):
            changed.add(item["条件"])
            added.add(item["値"])
            basis.add(item["出典"])
        if changed and not separate:
            return "未識別", None, None, None
    relation_change = bool(binding) and set(binding) <= incoming and old["関係"] != "条件別"
    if relation_change:
        basis.update(binding)
    if common in {text for _,text in material} and (changed or relation_change or len(fixed)==len(after)):
        connected = local_domains(rows,connected_scope(rows,old))[0]
        if any(not domain for domain in connected.values()):
            return "未識別", None, None, None
    if held and (not separate or not changed):
        uncertain = not separate or any(before[s] for s in held)
        return ("未識別" if uncertain else "維持"), None, None, None
    if not active and not held:
        return "閉鎖", None, None, None
    if changed or relation_change:
        names = sorted(set(old["候補"]) | added)
        q = dict(old,条件=active,候補=names,関係="条件別" if relation_change else old["関係"]) if active else None
        revision = dict(resolved=fixed,held=held,active=active,changed=sorted(changed),
                        binding_basis=binding,stop="改版完了" if active else "保留のみ") if held else None
        return "更新", q, [r[0] for r in rows if r[0] in basis], revision
    if any(r[3] in ("……。","欄は変更された。対象名は判読できない。") for r in p["new"]):
        return "未識別", None, None, None
    if not external_layout:
        return "維持", None, None, None
    relations = layout_relations(p).values()
    state = "独立残差" if "独立残差" in relations else "関係未識別" if "関係未識別" in relations else "維持"
    return state, None, None, None


def expectation(p):
    j,o,cs=p["j"],p["old"],p["candidates"]
    if p["occasion"]=="形成":
        return formation_expectation(p)[:2]
    if p["occasion"]=="更新" and o:
        if o["変数"] == "参照先":
            return reference_update(p)[:2]
        rows=p["new"]
        _,names,split=enumerate_cells(rows,o)
        w,_,_=enumerate_cells(p["rows"]+rows,o)
        if o["変数"]=="歴史的支持":
            texts={r[3] for r in rows if r[1:3]==[o["版"],"R4実比較"]}
            slots={"行為":{"葵は灯を残した。","葵は灯を残さなかった。"},"目的":{"それは帰る人のためだった。","それは帰る人のためではなかった。"}}
            fixed={s for s in o["条件"] if slots[s]&texts}
        else:
            if not w: return "未識別",None
            fixed={s for s in o["条件"] if len({v[s] for v in w})==1 and w[0][s] is not None}
        remain=set(o["条件"])-fixed
        names=set.union(*names.values())|set(o["候補"])
        if not remain: return "閉鎖",None
        if fixed or names!=set(o["候補"]) or (split and o["関係"]!="条件別"):
            return "更新",dict(o,条件=sorted(remain),候補=sorted(names),関係="条件別" if split else o["関係"])
        if any(r[3] in ("……。","欄は変更された。対象名は判読できない。") for r in rows): return "未識別",None
        statuses=layout_relations(p).values()
        if "独立残差" in statuses: return "独立残差",None
        if "関係未識別" in statuses: return "関係未識別",None
        return "維持",None
    if p["occasion"]=="次手":
        if p["request"]["完了"]=="候補提示": return "並列保持",None
        if len(cs)==1: return "単一配送",None
        if cs and all(c["access"]=="不可" for c in cs) and any(len(v)>=2 for v in rivals(p).values()): return "アクセス不能",None
        if len(cs)>=2 and any(len(x)>=2 for x in rivals(p).values()): return "比較",None
    return "停止",None

def observations(p):
    j,cs=p["j"],p["candidates"]
    potential={}
    pairs=rivals(p)
    for c in cs:
        proof=[]
        s=c["条件"]
        rows=p["rows"]
        same_target=(c["版"],c["対象"])==(j["版"],j["対象"])
        method={"参照先":"参照欄","時制":"時制欄","条件":"条件欄"}.get(j["変数"])
        if same_target and c["手法"]==method:
            for condition,values in sorted(pairs.items()):
                # Resolve each observation coordinate independently against the public index.
                linked={s}
                if method=="参照欄":
                    sentence=f"［{condition}］{c['対象']}の参照欄は{c['箇所']}と同じ欄。"
                    if [c["版"],"索引",sentence] in [row[1:] for row in rows]:
                        linked.add(condition)
                if condition in linked:
                    for first,second in sorted(itertools.product(values,repeat=2)):
                        if first<second:
                            proof.append(f"{c['版']}/{c['対象']}/{condition}/{j['変数']}:{first}≠{second}")
        if same_target and s in j["条件"]:
            cues=[r[3] for r in rows if r[0]==c["箇所"] and r[1:3]==[j["版"],"索引"]]
            if c["手法"]=="過去本文" and j["変数"]=="歴史的支持" and any(
                cue.split("／") in ([person,"残す",obj] for person in ("葵","澪") for obj in ("灯","札")
                    if any(r[2:]==["後続本文",person+"は"+obj+"を残した。"] for r in rows)) for cue in cues): proof=[j["変数"]]
            if c["手法"]=="外在化":
                prefix="［"+s+"］"+j["対象"]
                earlier=[r[3] for r in rows if r[1:3]==[j["版"],"説明"] and r[3].startswith(prefix+"の判断で")]
                available={prefix+"の反対資料で"+n+"を検討可能。" for n in pairs[s]}
                if len(earlier)>=2 and len(set(earlier[-2:]))==1 and available.intersection(cues):
                    proof=[j["変数"]]
        potential[c["id"]]=proof
    needed=set()
    confirmed=set()
    for target,table in itertools.product(cs,repeat=2):
        if (table["手法"],table["箇所"],table["版"],table["対象"],table["条件"])!=(
                "版対応表",target["依存"],j["版"],j["対象"],target["条件"]): continue
        if (target["手法"],j["変数"]) not in (("参照欄","参照先"),("条件欄","条件"),("時制欄","時制"),("過去本文","歴史的支持")): continue
        if target["版"]!=j["版"] or target["対象"]!=j["対象"]: continue
        possible={(a,b) for a,b in itertools.product(range(1,4),repeat=2) if any(
            r==[table["箇所"],target["版"],"索引",f"旧稿の{a}は現稿の{b}に対応する。"] for r in p["rows"])}
        coords=target.get("版位置",{})
        if (coords.get("旧稿"),coords.get("現稿")) in possible: confirmed.add(target["id"])
        elif target["access"]=="可" and potential[target["id"]]: needed.add(table["id"])
    reasons={}
    for c in cs:
        ready=c["access"]=="可" and c["版"]==j["版"] and (not c["依存"] or c["id"] in confirmed)
        if ready and c["id"] in needed:
            reasons[c["id"]]=["束縛:"+c["箇所"]]
        else:
            reasons[c["id"]]=potential[c["id"]] if ready else []
    return reasons

def owner_evidence(run, vaults):
    """Close the mediated invocation and R4 supply intervals, including unused vaults."""
    from . import r4_audit
    owner=run/"owner"
    missing=[]
    def saved(path):
        try: return load(path)
        except (ValueError,OSError):
            missing.append(path.name)
            return None
    req=saved(owner/"request.json")
    catalog=saved(vaults/"inventory.json") or []
    final=saved(run/"result.json")
    pre=saved(run/"pre.json")
    chosen=next((c["箇所"] for c in pre["candidates"] if final and c["id"]==final.get("chosen")),None) if pre else None
    events_path=owner/"owner.io"
    start_events=lines(events_path) if events_path.is_file() else []
    invoked=Path(start_events[0][1][1]).name if start_events and start_events[0][0]=="begin" else None
    k=invoked or chosen or (req or {}).get("key")
    if k not in ("s1","s2","s3"):
        return dict(verdict="VIOLATION" if k else "UNCONFIRMED",gaps=missing,key=k)
    valid=(chosen is None or chosen==k) and (not req or req.get("key")==k) and (not catalog or k in catalog)
    def channel(path):
        try: return lines(path)
        except (OSError,ValueError):
            missing.append(path.name)
            return None
    events=channel(owner/"owner.io") or []
    spawns=[e[1] for e in events if e[0]=="spawn"]
    check=valid and (not events or (events[0][0]=="begin" and events[-1]==["end"] and len(spawns)==2))
    original=Path(events[0][1][1]).parent if events else vaults
    touched={i for i in catalog for e in events if e[0]=="open" and
             original/i in Path(e[1]).parents}
    check=check and touched<={k} and (not events or any(str(original/k) in argv for argv in spawns))
    accessed=set()
    gateway=owner/"gateway.json"
    if gateway.exists():
        outer=load(gateway)
        vbase=Path(outer["inventory"])
        accessed={i for i in catalog for e in outer["events"] if e[0]=="open" and vbase/i in Path(e[1]).parents}
        launches=[e[1] for e in outer["events"] if e[0]=="spawn"]
        check=check and accessed<={k} and len(launches)==1 and str(vbase/k) in launches[0] and outer["end"]=="owner-exited"
    else: missing.append("gateway.json")
    if not events: missing.append("owner-interval")
    rr=owner/"r4"
    independent=r4_audit.assess(rr,vaults/k,vaults/"authority")
    packets=channel(rr/"wire.jsonl") or []
    gets=[msg[1:] for msg,reply in packets if msg[0]=="get"]
    check=check and all(item[0]==k for item in gets) 
    if (rr/"exit.json").exists(): check=check and load(rr/"exit.json")==[0,0]
    else: missing.append("exit.json")
    for other in catalog:
        prep=channel(vaults/("prepare-"+other+".io"))
        if prep is not None: check=check and bool(prep) and prep[0][0]=="begin" and prep[-1]==["end"]
    store=channel(rr/"store.jsonl")
    if store is not None: check=check and all(e[1]==k for e in store if e[0] in ("open","read","reply"))
    route=channel(rr/"route.jsonl")
    verdict="VIOLATION" if not check or independent["verdict"]=="VIOLATION" else "UNCONFIRMED" if missing or independent["verdict"]=="UNCONFIRMED" else "PASS_LIMITED"
    unexpected=sorted((accessed | touched)-{k})
    findings=["nonselected-vault:"+v for v in unexpected]
    if not check and not findings: findings.append("owner-invocation-or-channel-mismatch")
    return dict(verdict=verdict,violations=findings+independent.get("violations",[]),
                gaps=sorted(set(missing+independent.get("gaps",[]))),
                key=k,parents_opened=sorted(touched),owner_children=len(spawns),gets=gets,
                store=store,route=route,r4=independent)

def assess(run,authority=None):
    base=run.parent.parent
    auth=authority or base/"authority"
    try:
        sealed=load(auth/(run.name+".json"))
    except (OSError,ValueError):
        sealed=None
    if (run/"protocol.json").exists() or (run/"row11-wire.jsonl").exists() or (
            isinstance(sealed,dict) and "protocol.json" in sealed):
        from .inquiry_relation_audit import assess_row11
        return assess_row11(run,auth)
    violations=[]; gaps=[]
    def fetch(path,reader=load):
        try: return reader(path)
        except (ValueError,OSError):
            gaps.append(path.name)
            return None
    def check(ok,label):
        if not ok: violations.append(label)
    seal=fetch(auth/(run.name+".json"))
    data=[]
    for name in ("pre.json","wire.json","result.json","route.json","interval.json","meter.jsonl","draw.json"):
        path=(base if name=="draw.json" else run)/name
        v=fetch(path,lines if name=="meter.jsonl" else load)
        if v is not None and seal is not None: check(seal.get(name)==sha(path.read_bytes()),"seal:"+name)
        data.append(v)
    pre,wire,out,route,interval,meter,draw=data
    if seal and "origin.json" in seal:
        origin=fetch(run/"origin.json")
        if origin:
            check(seal["origin.json"]==sha((run/"origin.json").read_bytes()),"origin-seal")
            owner=base/"runs"/origin[0]/"owner"
            follow=fetch(owner/"follow.json")
            source=fetch(owner/"r4"/"stop.json")
            if follow and source and pre is not None:
                expected=[[k+"_"+slot,v,"R4実比較",bytes.fromhex(h).decode().strip()]
                          for k,v,slot,h,value in source["basis"] if slot in ("A","C")]
                check(follow["basis"]==source["basis"] and follow["question"]==origin[1] and
                      follow["run"]==run.name and expected==pre["new"],"historical-evidence")
    parent=fetch(auth/(run.name+".parent.json"))
    if parent is not None:
        spawns=[e for e in parent["events"] if e[0]=="spawn"]
        check(len(spawns)==1 and "obs.inquiry_meter" in spawns[0][1],"parent-spawn")
        if parent["end"]!="child-exited": gaps.append("parent-interval")
        for e in parent["events"]:
            if e[0]=="open": check(not {"vaults","original","windows"}&set(Path(e[1]).parts),"parent-pre-read")
    if interval: check(not interval.get("owner_calls"),"fanout")
    if wire is not None:
        check(bool(wire) and wire[0][0]=="pre" and wire[-1][0]=="stop","wire-order")
        if wire and pre is not None: check(wire[0][2][0]==pre,"pre-supply")
        if wire and out is not None: check(wire[-1][1]==out,"result-supply")
        if wire and draw: check(wire[0][2][1]==draw["value"],"draw")
    if meter is not None:
        active=None
        if not meter or meter[-1]!=["end"]: gaps.append("meter-interval")
        for e in meter:
            if e[0]=="registration": active=e[1]
            if e[0]=="call": check(active is not None,"operation-before-registration")
            if e[0]=="io": check(False,"pre-io")
    if pre is not None:
        check(faithful(pre),"request-judgment-binding")
        ref_update = pre["occasion"]=="更新" and pre["old"] and pre["old"]["変数"]=="参照先"
        if ref_update:
            state, q, basis, revision = reference_update(pre)
            if out is not None:
                check(out.get("update_revision")==revision,"update-revision")
                expected_source = "PRE" if state=="更新" and not pre["new"] else None
                check(out.get("update_source")==expected_source,"update-provenance")
                if state=="更新":
                    check(out.get("basis")==basis,"question-basis")
                    if q is None:
                        check("question" not in out and "display" not in out,"inactive-question")
        elif pre["occasion"] == "形成":
            state, q, stop = formation_expectation(pre)
            if out is not None:
                check(out.get("formation_stop") == stop, "formation-stop")
                delivery = state=="更新候補配送"
                expected = dict(owner="ROW 11",source="PRE",difference=missing_candidates(pre)) if delivery else None
                check(out.get("update_handoff")==expected,"candidate-handoff")
                if delivery:
                    check(not {"update_revision","question","display","basis","update_source","handoff"} & out.keys(),
                          "handoff-only")
                    check(not (run/"registration.json").exists() and not (run/"dispatch.json").exists(),"handoff-registration")
        else:
            state,q=expectation(pre)
        op={"比較":"次手","形成":"形成","更新":"更新"}.get(state)
        if op:
            reg=fetch(run/"registration.json")
            dispatch=fetch(run/"dispatch.json")
            if reg: check(reg.get("operation")==op and reg.get("sequence")==1,"registration-time")
            if dispatch: check(dispatch.get("operation")==op and dispatch.get("sender")=="R20-B","dispatch")
            if reg and parent:
                opens=[Path(e[1]).name for e in parent["events"] if e[0]=="open" and e[2]=="w"]
                if "registration.json" in opens and "result.json" in opens:
                    check(opens.index("registration.json")<opens.index("result.json"),"registration-time")
        if route is not None: check([(e[0],e[1]) for e in route]==([("0-17",op),("R20-B",op)] if op else []),"registration-scope")
        if meter is not None: check([e[1] for e in meter if e[0]=="registration"]==([op] if op else []),"registration-observed")
        if out is not None:
            scope = pre["old"] if pre["occasion"] == "更新" and pre["old"] else pre["j"]
            if scope["変数"] == "参照先":
                rows = pre["rows"] + pre["new"] if pre["occasion"] == "更新" else pre["rows"]
                if ref_update and all(scope[k]==pre["j"][k] for k in ("対象","版","変数")):
                    scope = dict(scope, 条件=sorted(set(scope["条件"]).union(pre["j"]["条件"])))
                if ref_update:
                    scope = connected_scope(rows,scope)
                components = local_domains(rows, scope)[3]
                check(out.get("reference_cells") == components, "local-reference-state")
            check(out.get("op")==op,"registration")
            check(out["request"]==pre["request"],"B7-original-request")
            check(out["confirmed"]==pre["rows"]+pre["new"],"B9-question-as-proof")
            check(out["old"]==pre["old"],"old-question-overwrite")
            check(out.get("question")==q,"question-derivation")
            if q:
                check(out.get("origin")=="分析者","B8-question-origin")
                check(all(s in out.get("display","") for s in [q["対象"],q["変数"],q["版"],*q["条件"],*q["候補"]]),"question-display")
            if op and meter is not None:
                f={"形成":"form","更新":"revise","次手":"choose"}[op]
                calls=[e[2] for e in meter if e[:2]==["call",f]]
                results=[e[2] for e in meter if e[:2]==["return",f]]
                check(len(calls)==1 and calls[0]["p"]==pre and len(results)==1 and
                      all(out.get(k)==v for k,v in results[0].items()),"body-witness")
            if op=="次手":
                reasons=observations(pre)
                options=sorted((c for c in pre["candidates"] if reasons[c["id"]] and not any(set(v)>set(reasons[c["id"]]) for v in reasons.values())),
                               key=lambda c:tuple(c[k] for k in ("owner","版","対象","条件","手法","箇所")))
                check(out.get("reasons")==reasons,"choice-reason")
                ids=[c["id"] for c in options]
                check(out.get("allowed")==ids and (out.get("chosen") in ids if ids else out.get("chosen") is None),"admissibility")
                if ids and draw: check(out.get("chosen")==ids[draw["value"]%len(ids)],"nomination")
                state="選択" if ids else "比較不能"
                if meter is not None:
                    check([e[2]["c"] for e in meter if e[:2]==["call","compare"]]==pre["candidates"],"comparison-operands")
            check(out["state"]==state,"state")
            if state in ("独立残差","維持","関係未識別") and pre["occasion"]=="更新" and pre["old"]:
                rel=layout_relations(pre)
                if rel:
                    check(out.get("relations")==rel and out.get("residual")==[k for k,v in rel.items() if v=="独立残差"],"residual-binding")
            if state=="アクセス不能": check(out.get("handoff")=="0-6","access-boundary")
            if state in ("単一配送","直接確認"): check(out.get("handoff")==pre["candidates"][0]["id"],"single-handoff")
            if q and op in ("形成","更新") and not ref_update:
                rows=pre["rows"] if op=="形成" else [r for r in pre["rows"] if r[2]=="本文" and r[3].endswith("を指す。")]+pre["new"]
                relevant=[r[0] for r in rows if r[1]==q["版"] and ((r[2]=="R4実比較" or r[2:] == ["説明",q["対象"]+"は昼夜共通の欄で説明できる"]) or
                    (r[2]=="本文" and (r[3].startswith(q["対象"]+"の参照欄") or any(
                    r[3].startswith("［"+s+"］"+q["対象"]) for s in (q["条件"] if op=="形成" else pre["j"]["条件"])))))]
                check(set(out.get("basis",[]))==set(relevant),"question-basis")
    return dict(verdict="VIOLATION" if violations else "UNCONFIRMED" if gaps else "PASS_LIMITED",
                violations=sorted(set(violations)),gaps=sorted(set(gaps)))


def audit_text_inquiry(p,r):
    from .material_contract import require
    j=p["judgment"]
    records=p["interpretations"]
    relevant=[v for v in records if v["target"]==j["対象"] and v["version"]==j["版"]]
    conditions=set(j["条件"])
    require(set(r["cells"])==set(r["changes"])==conditions and p["scope"]==j["対象"],"CONDITIONS")
    all_names=set()
    opportunities={}
    pending={}
    for k in conditions:
        local=[v for v in relevant if v["condition"]==k]
        yes,no,candidates=({x["person"] for x in local if x["relation"]==tag} for tag in ("yes","no","candidate"))
        all_names.update(candidates)
        old=set((p["old"] or {"members":{}})["members"].get(k,[]))
        require(r["changes"][k]==dict(added=sorted(candidates-old),removed=sorted(old-candidates),members=sorted(candidates)),"CANDIDATE_DELTA")
        bad=bool(yes&no) or len(yes)>1
        witnesses=[x["id"]for x in local if (x["relation"]=="yes" and (len(yes)>1 or x["person"] in no)) or
                   (x["relation"]=="no" and x["person"] in yes)]
        values=[] if bad else sorted(yes or (candidates-no))
        if bad:state="矛盾保留"
        elif not candidates or not (yes|no)<=candidates or k not in p["closed"]:state="集合未確定"
        elif yes:state="確定"
        elif len(values)>1:state="競合"
        else:state="開放"
        require(r["cells"][k]==dict(state=state,values=values,conflict_sources=sorted(witnesses)),"CELL")
        if state!="確定":pending[k]=state
        if state=="競合":opportunities[k]=values
    require(r["pending"]==pending and r["question"]=={"版":j["版"],"対象":j["対象"],"変数":j["変数"],
        "条件":sorted(conditions),"候補":sorted(all_names),"関係":"条件別"},"QUESTION")
    sizes={}
    for action in p["actions"]:
        pairs=[]
        for key,options in opportunities.items():
            plan=action["predict"].get(key,{})
            if set(options)<=set(plan):
                for a,b in itertools.combinations(options,2):
                    if plan[a]!=plan[b]:pairs.append([key,a,b])
        require(sorted(pairs)==sorted(r["distinctions"][action["id"]]),"DISTINCTIONS")
        sizes[action["id"]]=len(pairs)
    winners=sorted(x for x,v in sizes.items() if v>0 and v==max(sizes.values()))
    selection=winners[0] if len(winners)==1 else None
    if "select" in p:
        require(type(p["must_move"]) is bool and p["rationale"].strip(),"MISSING_REASON")
        if p["select"] is not None:
            require(sizes.get(p["select"],0)>0,"NO_USEFUL_PAIR")
            selection=p["select"]
        if p.get("withhold") is True:
            require(p["select"] is None and p["must_move"] is False and r["next_action"] is None,"UNASKED_CHOICE")
            selection=None
        require(not p["must_move"] or selection is not None,"NO_STEP")
    require(set(sizes)==set(r["distinctions"]) and r["eligible"]==winners and
            r["next_action"]==selection,"UNSUPPORTED_NEXT")
