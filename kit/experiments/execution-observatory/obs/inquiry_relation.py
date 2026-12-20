"""Finite ROW 11 judgment inside the isolated receiving process."""
import json
import re
import sys
from . import inquiry_worker as u8
from .inquiry_rule_supply import inspect, VERSION
from .inquiry_store import raw, sha


def source_paths(p, facts, other):
    """Bind an actual X -> other source row to this question and judgment."""
    old=p["old"]
    direct=set(old["条件"]).intersection(p["j"]["条件"])
    bridge=[r for r in facts if r[1:]==(old["版"],"layout",old["対象"],"共通する")]
    if bridge:
        bridge += [r for r in facts if r[1:]==(old["版"],"layout",old["対象"],"分かれる")]
    paths={}
    for r in facts:
        if r[1:3]!=(old["版"],"source-column") or r[4:]!=(old["対象"],other):
            continue
        side=r[3]
        if side in direct or bridge:
            links,connector=paths.setdefault(side,([],[] if side in direct else bridge))
            links.append(r)
    return paths


def path_material(old, event, cond, linked, bridge, facts):
    """Collect literal operands on this source path; do not assign a relation."""
    edition, subject = old["版"], old["対象"]
    other = event[3]
    own = [r for r in facts if r[1:] == (edition, "source-column", cond, subject, subject)]
    explanation = [r for r in facts if r[1:] == (edition, "説明", other+"は昼夜共通の欄で説明できる")]
    material = [event, *linked, *bridge, *own, *explanation]
    contrary = [*own, *(r for r in bridge if r[4] == "分かれる")]
    if event[1] == edition:
        return material, contrary, bool(explanation)

    positions = [r for r in facts if r[1] in ("旧稿", "現稿") and r[2:5] == ("position", cond, other)]
    material.extend(positions)
    endpoints = []
    for version in ("旧稿", "現稿"):
        at_version = [r for r in positions if r[1] == version]
        values = {r[5] for r in at_version}
        if len(values) > 1:
            contrary.extend(at_version)
        endpoints.append(values)
    if any(len(values) != 1 for values in endpoints):
        return material, contrary, False

    a, b = (next(iter(values)) for values in endpoints)
    exact = f"旧稿の{a}は現稿の{b}に対応する。"
    indices = [(r, re.fullmatch(r"旧稿の([123])は現稿の([123])に対応する。", r[3]))
               for r in facts if r[1:3] == (edition, "索引")]
    matches = [r for r, pair in indices if pair and r[3] == exact]
    if matches:
        opposed = [r for r, pair in indices if pair and r[3] != exact
                   and (pair[1] == a or pair[2] == b)]
        material.extend(matches + opposed)
        contrary.extend(opposed)
    return material, contrary, bool(matches and explanation)


def covered(p, material, basis):
    coords = {(c["id"], c["edition"], c["sha256"]) for c in basis}
    examined = {tuple(r[1:]) for r in p["rows"] if (r[0], r[1], sha(raw(r))) in coords}
    ids = {r[0] for r in material}
    return all(tuple(r[1:]) in examined for r in p["rows"] + p["new"] if r[0] in ids)


def event_keys(p):
    return {row[0]: tuple(row[1:]) for row in p["rows"] + p["new"]}


def layout_events(typed, keys):
    seen = set()
    for row in typed:
        if row[2] == "layout" and keys[row[0]] not in seen:
            seen.add(keys[row[0]])
            yield row


def path_record(p, previous, keys, event, cond, path, material, contrary, supported):
    if not previous or not (contrary or supported):
        return None
    for original_path in ([path, "bridge"] if path == "direct" and not contrary else [path]):
        for rec in previous["path_history"]:
            if (keys[rec["event_id"]], rec["condition"], rec["path"]) != (keys[event], cond, original_path):
                continue
            if ((rec["relation"] == "関係未識別") == bool(contrary) and covered(p, material, rec["basis"])):
                return rec
    return None


def newly_required(p, previous):
    if previous is None:
        return set()
    return set(p["j"]["条件"]).difference(previous["j_conditions"])


def fresh_ids(p, keys):
    previous_content = {keys[row[0]] for row in p["rows"]}
    return {row[0] for row in p["new"] if keys[row[0]] not in previous_content}


def split_path_checks(p, previous, event, typed, keys, fresh, local, additions):
    for cond, (linked, bridge) in sorted(source_paths(p, typed, event[3]).items()):
        path = "bridge" if bridge else "direct"
        material, contrary, supported = path_material(p["old"], event, cond, linked, bridge, typed)
        record = path_record(p, previous, keys, event[0], cond, path, material, contrary, supported)
        changed = any(r[0] in fresh for r in material)
        newly_involved = cond in additions and local[cond]["state"] != "確定" and (supported or contrary)
        entered_bridge = (previous and bridge and cond in previous["j_conditions"]
                          and cond not in p["j"]["条件"] and (supported or contrary))
        required = record is None and bool(changed or newly_involved or entered_bridge or contrary)
        yield path, record, required


def cue(p, previous=None):
    old = p["old"]
    all_rows = u8.facts(p["rows"]+p["new"])
    keys = event_keys(p)
    fresh = fresh_ids(p, keys)
    local = u8.reference_cells(p["j"],all_rows)
    complete=all(c["state"]=="確定" for c in local.values())
    shared=u8.shared_column(all_rows,old)
    if complete and (not shared or all(c["state"]!="矛盾保留" for c in
            u8.reference_cells(dict(old,条件=["昼","夜"]),all_rows).values())):
        return []
    additions = newly_required(p, previous)
    events = list(layout_events(all_rows, keys))
    cues = []
    for event in events:
        if event[3]==old["対象"] or event[4]!="分かれる":
            continue
        if event[1]!=old["版"] and {event[1],old["版"]}!={"旧稿","現稿"}:
            continue
        checks = split_path_checks(p, previous, event, all_rows, keys, fresh, local, additions)
        if any(required for path, record, required in checks):
            cues.append(event[0])
    for event in events:
        if event[1:]!=(old["版"],"layout",old["対象"],"共通する"): continue
        if joint_signs(p,all_rows,fresh,event,previous,keys):
            cues.append(event[0])
    return cues


def joint_operands(p, rows, event, trigger):
    old = p["old"]
    far = "昼" if trigger == "夜" else "夜"
    outside = [r for r in rows if r[1] == old["版"] and r[2] in ("yes","no")
               and r[3:5] == (far,old["対象"])]
    local = [r for r in rows if r[1] == old["版"] and r[3:5] == (trigger,old["対象"])
             and (r[2] == "yes" or r[2] == "candidate" and r[5] not in old["候補"])]
    return [event, *outside, *local] if local and len({r[2:] for r in outside}) >= 2 else []


def joint_record(p, previous, keys, event_id, trigger, far, operands):
    for rec in (previous or {}).get("joint_history", []):
        if (keys[rec["event_id"]], rec["trigger_side"], rec["far_side"]) == (keys[event_id], trigger, far):
            if covered(p, operands, rec["examined_operands"]):
                return rec
    return None


def joint_signs(p, rows, fresh, event, previous, keys):
    additions = newly_required(p, previous)
    sides = []
    for trigger in p["j"]["条件"]:
        far = "昼" if trigger == "夜" else "夜"
        operands = joint_operands(p, rows, event, trigger)
        if not operands or joint_record(p, previous, keys, event[0], trigger, far, operands):
            continue
        if any(r[0] in fresh for r in operands) or trigger in additions or (previous is None and not p["new"]):
            sides.append(far)
    return sorted(sides)


def coordinate(p,row):
    before = row[0] in {r[0] for r in p["rows"]}
    return dict(id=row[0],edition=row[1],time="PRE" if before else "incoming",sha256=sha(raw(row)))


def judge(p, ids, section, previous):
    # Resolve operative clauses from the received text, then apply their finite predicates.
    clauses = section["text"].splitlines()
    prefixes = ("対象の外部にあることだけ", "検査の射程は", "ただし、根拠のない", "関係が変化した場合")
    citations = {key:next(i for i,s in enumerate(clauses,section["line_start"]) if s.startswith(key))
                 for key in prefixes}
    rows = p["rows"]+p["new"]
    typed = u8.facts(rows)
    old = p["old"]
    result = []
    for event in (r for r in typed if r[0] in ids):
        if event[3]==old["対象"]:
            keys = event_keys(p)
            sides=joint_signs(p,typed,fresh_ids(p, keys),event,previous,keys)
            scope=[]
            disputed=False
            for side in sides:
                cell=u8.reference_cells(dict(old,条件=[side]),typed)[side]
                disputed |= cell["state"]=="矛盾保留"
                evidence={event[0],*cell["conflict_sources"]}
                scope.append(dict(condition=side,basis=[coordinate(p,r) for r in rows if r[0] in evidence]))
            result.append(dict(event=event[0],relation="共通欄矛盾" if disputed else "共通欄確認",
                               scope=scope,reevaluate=sides,rule=dict(version=VERSION,sha256=section["sha256"],lines=list(citations.values()))))
            continue
        spans = []
        for cond,(linked,bridge) in sorted(source_paths(p,typed,event[3]).items()):
            path = "bridge" if bridge else "direct"
            evidence, contrary, supported = path_material(old, event, cond, linked, bridge, typed)
            disputed = bool(contrary)
            if not supported and not disputed:
                continue
            keys={r[0] for r in evidence}
            spans.append(dict(condition=cond,path=path,relation="関係未識別" if disputed else "独立残差",
                              basis=[coordinate(p,r) for r in rows if r[0] in keys]))
        resolved = any(span["relation"]=="独立残差" for span in spans)
        result.append(dict(event=event[0],relation="独立残差" if resolved else "関係未識別",scope=spans,
                           rule=dict(version=VERSION,sha256=section["sha256"],lines=list(citations.values())),
                           reevaluate=[s["condition"] for s in spans]))
    for use in result:
        use["necessity"]="依存部分を限定再評価" if use["scope"] else "根拠不足・追加拡張保留"
    return result


def restore(p, previous, typed, ids, out):
    retained = {k:v for k,v in previous["relations"].items() if k not in ids and k not in out.get("relations", {})}
    scopes = {k:v for k,v in previous["scopes"].items() if k in retained}
    applied = []
    joints = []
    old = p["old"]
    local = u8.reference_cells(p["j"], typed)
    complete = all(c["state"] == "確定" for c in local.values())
    if complete and (not u8.shared_column(typed,old) or all(c["state"] != "矛盾保留" for c in
            u8.reference_cells(dict(old,条件=["昼","夜"]),typed).values())):
        typed = []
    keys = event_keys(p)
    fresh = fresh_ids(p, keys)
    additions = newly_required(p, previous)
    for event in layout_events(typed, keys):
        if event[0] in ids:
            continue
        if event[1:] == (old["版"],"layout",old["対象"],"共通する"):
            for trigger in p["j"]["条件"]:
                far = "昼" if trigger == "夜" else "夜"
                operands = joint_operands(p, typed, event, trigger)
                rec = operands and joint_record(p, previous, keys, event[0], trigger, far, operands)
                if rec:
                    joints.append({k:v for k,v in rec.items() if k != "examined_operands"})
        if event[0] not in retained or event[3] == old["対象"] or event[4] != "分かれる":
            continue
        checks = list(split_path_checks(p, previous, event, typed, keys, fresh, local, additions))
        if any(required for path, rec, required in checks):
            # A required inspection has no reuse outcome. A missing handoff leaves
            # the predecessor snapshot intact for the independent delivery audit.
            continue
        restored = []
        for path, rec, required in checks:
            if rec:
                restored.append({k:rec[k] for k in ("condition","path","relation","basis")})
                applied.append(dict(rec, applied_path=path))
        if restored:
            relation = "独立残差" if any(r["relation"] == "独立残差" for r in restored) else "関係未識別"
            if relation != retained[event[0]] or any(r not in scopes.get(event[0],[]) for r in restored):
                scopes[event[0]] = restored
            retained[event[0]] = relation
        else:
            retained[event[0]] = "関係未識別"
            scopes[event[0]] = []
    if retained:
        out.update(retained_relations=retained, retained_scopes=scopes)
    if applied:
        out["reused_paths"] = applied
    if joints:
        out["reused_joint"] = joints


def operate(p, draw, register, ids, uses, fault, previous):
    # Independent local facts remain available even when the cross-object basis is missing.
    typed=u8.facts(p["rows"]+p["new"])
    joined={r[0] for r in typed if r[0] in ids and r[2:]==("layout",p["old"]["対象"],"共通する")}
    representatives = {r[0] for r in layout_events(typed, event_keys(p))}
    # Foreign layout changes are exclusively owned by the receiving ROW 11 worker.
    foreign = {r[0]:r for r in u8.facts(p["new"]) if r[2]=="layout" and r[3]!=p["old"]["対象"]}
    core=dict(p,new=[r for r in p["new"] if r[0] not in foreign])
    blocked=bool(joined) and (fault or any(u["relation"]=="共通欄矛盾" for u in uses))
    if blocked or (p["new"] and not core["new"]):
        # No PRE-only handoff on a genuine incoming occasion.
        cells=u8.reference_cells(p["old"],typed)
        scoped=dict(p["old"],条件=sorted(set(p["old"]["条件"])|set(p["j"]["条件"])))
        if u8.shared_column(typed,p["old"]): scoped=dict(scoped,条件=["昼","夜"])
        state = "維持"
        if blocked or any(cell["state"]=="矛盾保留" for cell in cells.values()):
            state = "未識別"
        elif all(cell["state"]=="確定" for cell in cells.values()):
            state = "閉鎖"
        out=dict(request=p["request"],old=p["old"],state=state,reference_cells=u8.reference_cells(scoped,typed))
    else:
        out=u8.decide(core,draw,register)
    out["confirmed"]=p["rows"]+p["new"]
    # An unresolved request may acknowledge an unclassified new layout. Only
    # judge() can supply positive relation evidence. Local closure stays local.
    undecided = any(out["reference_cells"][s]["state"]!="確定" for s in p["j"]["条件"])
    pending = {k:"関係未識別" for k,r in foreign.items() if k in representatives and k not in ids
               and (r[1]==p["old"]["版"] or {r[1],p["old"]["版"]}=={"旧稿","現稿"})}
    sides = set(p["old"]["条件"]).intersection(p["j"]["条件"])
    self_only = bool(sides) and all(
        {r[5] for r in typed if r[1:5]==(p["old"]["版"],"source-column",s,p["old"]["対象"])}=={p["old"]["対象"]}
        for s in sides)
    if out["state"]=="維持" and undecided and pending and not self_only:
        out.update(state="関係未識別",relations=pending,residual=[])
    if set(ids)-joined:
        relations={r["event"]:r["relation"] for r in uses if r["event"] not in joined} if not fault else {k:"関係未識別" for k in ids if k not in joined}
        relations = {**out.get("relations",{}), **relations}
        out["relations"]=relations
        out["residual"]=[k for k,v in relations.items() if v=="独立残差"]
        if out["state"] in ("維持","関係未識別","独立残差"):
            out["state"]="独立残差" if out["residual"] else "関係未識別" if "関係未識別" in relations.values() else "維持"
    if previous:
        restore(p, previous, typed, ids, out)
    out["use"]=uses
    out["held"]=ids if fault else [r["event"] for r in uses if r["relation"]=="関係未識別"]
    return out


def main():
    def rpc(kind,value):
        print(json.dumps([kind,value],ensure_ascii=True),flush=True)
        return json.loads(sys.stdin.buffer.readline())
    sites={f.__code__ for f in (cue,inspect,judge,operate,u8.revise,u8.related_layout)}
    def trace(frame,event,arg):
        if frame.f_code in sites and event in ("call","return"):
            data=dict(frame.f_locals) if event=="call" else arg
            if event=="call" and frame.f_code==operate.__code__:
                data={k:v for k,v in data.items() if k!="register"}
            print(json.dumps([event,frame.f_code.co_name,sha(raw(data))]),file=sys.stderr,flush=True)
    sys.setprofile(trace)
    p,draw,previous = rpc("pre",{"optimized":sys.flags.optimize})
    ids=cue(p,previous) if previous else cue(p)
    packet=rpc("screen",ids)
    uses=[]
    fault=None
    if ids:
        fault=inspect(packet)
        receipt=dict(fault=fault)
        if not fault:
            section=packet["section"]
            receipt.update(sha256=sha(section["text"].encode()),bytes=len(section["text"].encode()),
                           common_sha256=sha(packet["common"].encode()),owner_sha256=sha(packet["owner"].encode()))
        rpc("receipt",receipt)
        if not fault: uses=judge(p,ids,section,previous)
        rpc("judgment",uses)
    elif packet is not None:
        raise ValueError("unsolicited rule")
    def register(name):
        if rpc("register",name)!="registered": raise ValueError("registration")
    out=operate(p,draw,register,ids,uses,fault,previous)
    rpc("stop",out)
    sys.setprofile(None)


def text_inquiry(p):
    """Unpinned lexicon, version-bound roles. Keep the existing ROW11 cell evaluator."""
    from .text_evidence import checked
    j=p["judgment"]
    u8.need(p["scope"]==j["対象"] and j["条件"] and len(set(j["条件"]))==len(j["条件"]),"SCOPE")
    rows=[]
    for a in checked(p):
        u8.need(a["relation"] in ("candidate","yes","no") and a["person"].strip(),"RELATION")
        rows.append((a["id"],a["version"],a["relation"],a["condition"],a["target"],a["person"]))
    cells=u8.reference_cells(j,rows)
    domain=sorted({r[5]for r in u8.bound(rows,j) if r[2]=="candidate"})
    prior=p["old"]
    u8.need(not prior or prior["対象"]==j["対象"] and prior["変数"]==j["変数"],"UNRELATED")
    changed={}
    pending={}
    for key,c in cells.items():
        available={r[5]for r in u8.bound(rows,j) if r[3]==key and r[2]=="candidate"}
        outside={r[5]for r in u8.bound(rows,j) if r[3]==key and r[2]!="candidate"}-available
        if outside or not available or key not in p["closed"]:
            c["state"]="集合未確定" if c["state"]!="矛盾保留" else c["state"]
        previous=set(prior["members"].get(key,())) if prior else set()
        changed[key]=dict(added=sorted(available-previous),removed=sorted(previous-available),members=sorted(available))
        if c["state"]!="確定":pending[key]=c["state"]
    scores={}
    for method in p["actions"]:
        u8.need(method["id"] not in scores,"ACTION_ID")
        separates=[]
        for cond,c in cells.items():
            values=c["values"]
            partition=method["predict"].get(cond,{})
            if cond in pending and c["state"]=="競合" and all(v in partition for v in values):
                separates.extend([cond,x,y]for x,y in u8.combinations(values,2)if partition[x]!=partition[y])
        scores[method["id"]]=separates
    best=max(map(len,scores.values()),default=0)
    eligible=sorted(k for k,v in scores.items() if best and len(v)==best)
    choice=eligible[0] if len(eligible)==1 else None
    if "select" in p:
        chosen=p["select"]
        if p.get("withhold") is True:
            u8.need(chosen is None and not p["must_move"],"CONFLICTING_CHOICE")
            choice=None
        u8.need(type(p["must_move"]) is bool and p["rationale"].strip(),"MOTIVE")
        if chosen is not None:
            u8.need(chosen in scores and scores[chosen],"NO_DISCRIMINATION")
            choice=chosen
        if p["must_move"]:u8.need(choice is not None,"CHOOSE_EFFECTIVE_STEP")
    return dict(question=u8.question(j,domain,"条件別",j["条件"]),cells=cells,changes=changed,pending=pending,
                distinctions=scores,eligible=eligible,next_action=choice)

if __name__=="__main__": main()
