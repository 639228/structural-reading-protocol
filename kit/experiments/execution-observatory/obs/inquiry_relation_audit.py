"""Independent ROW 11 oracle over literal source rows, wire bytes and child observations."""
import json
import re
from pathlib import Path
from .inquiry_audit import connected_scope, faithful, local_domains, reference_update
from .inquiry_rule_supply import NAMES, FULL, VERSION
from .source_loader import NORM_HASHES, RULE_HASH
from .inquiry_store import load, raw, sha

OWNER_HASH = dict(full=NAMES[FULL],row11="aae3a4404149deafb31f2e0d5770d46f7dec97eecd39a56797df48e0c43e43a9",
                  field3="49fb61807a7ead38425b6c5a7f574e6262aa3a0ab2c540be4ecf3f8f189d85fb")
COMMON_HASH = "358ede89ec57c0b9dc1f5750ececc8732b0a134419190ce93b6bab252dc3de7a"


def opposite(side):
    return "夜" if side == "昼" else "昼"


def joint_ids(pre, event, trigger):
    old = pre["old"]
    far = opposite(trigger)
    subject = old["対象"]
    outside, local = [], []
    for key,version,kind,line in pre["rows"] + pre["new"]:
        if version != old["版"] or kind != "本文":
            continue
        if re.fullmatch(f"［{far}］{subject}は(葵|澪|陸)を指(す|さない)。",line):
            outside.append((key,line))
        elif re.fullmatch(f"［{trigger}］{subject}は(葵|澪|陸)を指す。",line) or any(
                line == f"［{trigger}］{subject}の候補欄に{n}がある。" for n in {"葵","澪","陸"}-set(old["候補"])):
            local.append(key)
    if len({line for key,line in outside}) < 2 or not local:
        return []
    return [event, *(key for key,line in outside), *local]


def expected_tables(name, protocol, pre, result):
    # A verified predecessor binds its result.use to a successful receipt and child judgment.
    inherited = protocol["previous"] or {}
    path_records = list(inherited.get("path_history", []))
    joint_records = list(inherited.get("joint_history", []))
    rows = pre["rows"] + pre["new"]
    contents = {row[0]: tuple(row[1:]) for row in rows}
    coords = {r[0]:dict(id=r[0],edition=r[1],time=time,sha256=sha(raw(r)))
              for time,group in (("PRE",pre["rows"]),("incoming",pre["new"])) for r in group}
    for use in result["use"]:
        for span in use["scope"]:
            event,side = use["event"],span["condition"]
            if "path" in span:
                path_records = [r for r in path_records if (contents[r["event_id"]],r["condition"],r["path"])
                                != (contents[event],side,span["path"])]
                path_records.append(dict(event_id=event,origin_run=name,**span))
            else:
                trigger = opposite(side)
                joint_records = [r for r in joint_records if (contents[r["event_id"]],r["trigger_side"],r["far_side"])
                                 != (contents[event],trigger,side)]
                cell = local_domains(rows,dict(pre["old"],条件=[side]))[3][side]
                joint_records.append(dict(event_id=event,origin_run=name,trigger_side=trigger,far_side=side,
                    relation="共通欄矛盾" if cell["state"] == "矛盾保留" else "共通欄確認", basis=span["basis"],
                    examined_operands=[coords[k] for k in joint_ids(pre,event,trigger)]))
    return (sorted(path_records,key=lambda r:(r["event_id"],r["condition"],r["path"])),
            sorted(joint_records,key=lambda r:(r["event_id"],r["trigger_side"],r["far_side"])))


def first_rows(rows):
    representatives = {}
    for row in rows:
        representatives.setdefault(tuple(row[1:]), row)
    return representatives.values()


def evidence(p, prior_conditions, paths, joints, applicable, reused_joint):
    old=p["old"]
    edition,subject=old["版"],old["対象"]
    other="Y" if subject=="X" else "X"
    rows=p["rows"]+p["new"]
    contents = {row[0]: tuple(row[1:]) for row in rows}
    representatives = first_rows(rows)
    new={r[0] for r in p["new"] if not any(r[1:]==s[1:] for s in p["rows"])}
    def accounts_for(ids, coords):
        observed = {(c["id"],c["edition"],c["sha256"]) for c in coords}
        known = {tuple(r[1:]) for r in p["rows"] if (r[0],r[1],sha(raw(r))) in observed}
        return {tuple(r[1:]) for r in rows if r[0] in ids} <= known
    def find(v,kind,text):
        return {r[0] for r in rows if r[1:]==[v,kind,text]}
    shared=find(edition,"本文",subject+"の参照欄は昼夜で共通する。")
    split=find(edition,"本文",subject+"の参照欄は昼夜で分かれる。")
    current_cells = local_domains(rows,p["j"])[3]
    complete=all(x["state"]=="確定" for x in current_cells.values())
    added = set(p["j"]["条件"]) - set(prior_conditions) if prior_conditions is not None else set()
    coupled=local_domains(rows,dict(old,条件=["昼","夜"]))[3] if shared else {}
    if complete and all(cell["state"]!="矛盾保留" for cell in coupled.values()): return {}
    results={}
    for loc,v,k,line in representatives:
        if (k,line)!=("本文",other+"の参照欄は昼夜で分かれる。"): continue
        if v!=edition and {v,edition}!={"現稿","旧稿"}: continue
        scopes=[]
        valid = []
        pending = False
        for s in ("昼", "夜"):
            direct = s in old["条件"] and s in p["j"]["条件"]
            path = "direct" if direct else "bridge"
            if not direct and not shared:
                continue
            links = find(edition, "本文", f"［{s}］{subject}の参照根拠は{other}の欄である。")
            if not links:
                continue
            competing = find(edition, "本文", f"［{s}］{subject}の参照根拠は{subject}の欄である。")
            explanation = find(edition, "説明", other+"は昼夜共通の欄で説明できる")
            basis = {loc} | links | explanation | competing
            conflict = bool(competing)
            if not direct:
                basis |= shared | split
                conflict |= bool(split)
            supported = bool(explanation)
            if v != edition:
                ends = {}
                for ver in ("旧稿", "現稿"):
                    values = {n: find(ver, "本文", f"［{s}］{other}の参照欄は位置{n}にある。")
                              for n in range(1, 4)}
                    ends[ver] = {n for n, ids in values.items() if ids}
                    for ids in values.values():
                        basis.update(ids)
                    conflict |= len(ends[ver]) > 1
                matches = set()
                if len(ends["旧稿"]) == len(ends["現稿"]) == 1:
                    a, = ends["旧稿"]
                    b, = ends["現稿"]
                    matches = find(edition, "索引", f"旧稿の{a}は現稿の{b}に対応する。")
                    if matches:
                        basis.update(matches)
                        for n in range(1, 4):
                            alternatives = set()
                            if n != b:
                                alternatives |= find(edition, "索引", f"旧稿の{a}は現稿の{n}に対応する。")
                            if n != a:
                                alternatives |= find(edition, "索引", f"旧稿の{n}は現稿の{b}に対応する。")
                            conflict |= bool(alternatives)
                            basis.update(alternatives)
                supported &= bool(matches)
            status = "関係未識別" if conflict else "独立残差"
            match = None
            if conflict or supported:
                candidates = [r for r in paths if contents[r["event_id"]] == contents[loc] and r["condition"] == s and
                              r["relation"] == status and (r["path"] == path or
                              (direct and not conflict and r["path"] == "bridge"))]
                match = next((r for r in sorted(candidates,key=lambda r:r["path"] != path)
                              if accounts_for(basis,r["basis"])),None)
                scopes.append((s, basis, path, status))
                if match:
                    valid.append(dict(match,applied_path=path))
            if not match:
                bridge_entry = (not direct and prior_conditions is not None and s in prior_conditions
                                and s not in p["j"]["条件"] and supported)
                pending |= bool(conflict or basis & new or bridge_entry or
                                (supported and s in added and current_cells[s]["state"] != "確定"))
        if not pending:
            applicable[loc] = sorted(valid,key=lambda r:r["condition"])
        else:
            resolved=any(span[3]=="独立残差" for span in scopes)
            results[loc]=("独立残差" if resolved else "関係未識別",scopes)
    for loc in (r[0] for r in representatives if r[0] in shared):
        spans=[]
        valid_directions=[]
        disputed=False
        for cond in p["j"]["条件"]:
            far="昼" if cond=="夜" else "夜"
            operands = joint_ids(p,loc,cond)
            if not operands:
                continue
            record = next((r for r in joints if (contents[r["event_id"]],r["trigger_side"],r["far_side"]) ==
                           (contents[loc],cond,far) and accounts_for(set(operands),r["examined_operands"])),None)
            if record:
                valid_directions.append({k:v for k,v in record.items() if k != "examined_operands"})
            elif set(operands)&new or cond in added or (prior_conditions is None and not p["new"]):
                cell=local_domains(rows,dict(old,条件=[far]))[3][far]
                disputed |= cell["state"]=="矛盾保留"
                spans.append((far,{loc,*cell["conflict_sources"]}))
        if spans:
            results[loc]=("共通欄矛盾" if disputed else "共通欄確認",spans)
        else:
            reused_joint.extend(valid_directions)
    return results


def received_judgment(wire, meter, pre, out, meta):
    """Bind a new positive determination to the actual body, receipt and child judgment."""
    try:
        if [r[0] for r in wire[:4]] != ["pre","screen","receipt","judgment"]:
            return False
        ids,packet = wire[1][1:]
        receipt = wire[2][1]
        uses = wire[3][1]
        section = packet["section"]
        body = section["text"].encode()
        claims = {k for k,v in out.get("relations",{}).items() if v=="独立残差"} | set(out.get("residual",[]))
        supported = {u["event"] for u in uses if u["relation"]=="独立残差"}
        return bool(claims and claims<=supported and ids and uses==out["use"]
                    and receipt["fault"] is None and receipt["bytes"]==len(body)==1308
                    and receipt["sha256"]==sha(body)==section["sha256"]==RULE_HASH
                    and section["version"]==VERSION and section["source_sha256"]==NORM_HASHES[VERSION]
                    and [section[k] for k in ("line_start","line_end","byte_start","byte_end")]==[3306,3326,101002,102310]
                    and packet["mode"]==meta["mode"] and packet["assets"]==NAMES
                    and sha(packet["owner"].encode())==receipt["owner_sha256"]==OWNER_HASH[meta["mode"]]
                    and sha(packet["common"].encode())==receipt["common_sha256"]==COMMON_HASH
                    and ["call","judge",sha(raw(dict(p=pre,ids=ids,section=section,previous=meta["previous"])))] in meter
                    and ["return","judge",sha(raw(uses))] in meter)
    except (KeyError,IndexError,TypeError,ValueError,AttributeError):
        return False


def assess_row11(run,auth):
    errors=[]
    gaps=[]
    def ck(ok,label):
        if not ok: errors.append(label)
    def read(p,fn=load):
        try: return fn(p)
        except (OSError,ValueError):
            gaps.append(p.name)
            return None
    def journal(p): return [json.loads(b) for b in p.read_bytes().splitlines()]
    seal=read(auth/(run.name+".json"))
    if seal is not None:
        required={"pre.json","result.json","protocol.json","row11-wire.jsonl","stderr.log","route.json","draw.json"}
        ck(required<=seal.keys(),"seal-coverage")
        for name,digest in seal.items():
            path=(run.parent.parent if name=="draw.json" else run)/name
            data=read(path,Path.read_bytes)
            if data is not None: ck(sha(data)==digest,"seal:"+name)
    pre=read(run/"pre.json")
    out=read(run/"result.json")
    meta=read(run/"protocol.json")
    wire=read(run/"row11-wire.jsonl",journal)
    route=read(run/"route.json")
    meter=read(run/"stderr.log",journal)
    parent=read(auth/(run.name+".parent.json"))
    if parent:
        spawns=[e[1] for e in parent["events"] if e[0]=="spawn"]
        ck(len(spawns)==1 and "obs.inquiry_relation" in spawns[0] and parent["end"]=="child-exited","child-interval")
    if meter is not None:
        ck(all(row[1]!="related_layout" for row in meter if len(row)>1),"legacy-relation-bypass")
    if out:
        positive = (out.get("state")=="独立残差" or bool(out.get("residual"))
                    or "独立残差" in out.get("relations",{}).values())
        if positive:
            ck(received_judgment(wire or [],meter or [],pre,out,meta),"unreceived-relation-determination")
    try:
        for value,label in ((pre,"pre"),(out,"result"),(meta,"protocol"),(wire,"wire"),(meter,"child-trace"),(parent,"parent")):
            if value is not None: ck(bool(value),"empty-"+label)
        if pre and out and meta:
            rows=pre["rows"]+pre["new"]
            old=pre["old"]
            prev=meta["previous"]
            prior_conditions = None
            prior_scopes={}
            history={}
            paths, joints = [], []
            ck(meta["version"]==VERSION and faithful(pre),"request-binding")
            ck(out["old"]==old and out["confirmed"]==rows and out["request"]==pre["request"],"preserved-state")
            if prev:
                earlier=run.parent/prev["name"]/"result.json"
                prior_seal = read(auth/(prev["name"]+".json")) or {}
                earlier_pre = read(earlier.with_name("pre.json"), Path.read_bytes)
                try:
                    prior_conditions = json.loads(earlier_pre)["j"]["条件"]
                    fingerprint = sha(earlier_pre)
                    ck(fingerprint == prior_seal.get("pre.json") == prev.get("pre_sha256")
                       and prior_conditions == prev.get("j_conditions"), "previous-j-binding")
                except (KeyError, TypeError, ValueError):
                    ck(False, "previous-j-binding")
                protocol_bytes = read(earlier.with_name("protocol.json"), Path.read_bytes)
                result_bytes = read(earlier, Path.read_bytes)
                bound = all(data is not None and sha(data) == prior_seal.get(key) for key,data in (
                    ("protocol.json",protocol_bytes),("pre.json",earlier_pre),("result.json",result_bytes)))
                if bound:
                    paths,joints = expected_tables(prev["name"],json.loads(protocol_bytes),json.loads(earlier_pre),
                                                   json.loads(result_bytes))
                ck(bound and prev.get("path_history") == paths and prev.get("joint_history") == joints,
                   "previous-history-binding")
                oldout=read(earlier)
                if oldout:
                    ck(sha(earlier.read_bytes())==prev["sha256"]==prior_seal.get("result.json") and oldout["confirmed"]==pre["rows"] and
                       oldout.get("question",oldout["old"])==old,"previous-binding")
                    history={**oldout.get("retained_relations",{}), **oldout.get("relations",{})}
                    prior_scopes=dict(oldout.get("retained_scopes",{}))
                    for used in oldout.get("use",[]):
                        if used["event"] in oldout.get("relations",{}):
                            prior_scopes[used["event"]]=used["scope"]
                    ck(prev["relations"]==history and prev.get("scopes",{})==prior_scopes,"previous-relations")
            applicable, reused_joint = {}, []
            expected=evidence(pre,prior_conditions,paths,joints,applicable,reused_joint)
            ids=list(expected)
            retained={k:v for k,v in history.items()
                      if k not in expected}
            kept = {k:v for k,v in prior_scopes.items() if k in retained}
            applied = [r for event, records in applicable.items() if event in retained for r in records]
            for event in applicable.keys() & retained.keys():
                active = [{k:r[k] for k in ("condition","path","relation","basis")}
                          for r in applicable[event]]
                if active:
                    aggregate = "独立残差" if "独立残差" in [x["relation"] for x in active] else "関係未識別"
                    if aggregate != retained[event] or not all(x in kept.get(event,[]) for x in active):
                        kept[event] = active
                    retained[event] = aggregate
                else:
                    retained[event] = "関係未識別"
                    kept[event] = []
            ck(out.get("retained_relations",{})==retained,"current-retained-relations")
            ck(out.get("retained_scopes",{})==kept,"current-retained-scopes")
            ck(out.get("reused_paths",[])==applied,"reused-path-origin")
            ck(out.get("reused_joint",[])==reused_joint,
               "reused-joint-origin")
            scope=connected_scope(rows,dict(old,条件=sorted(set(pre["j"]["条件"])|set(old["条件"]))))
            ck(out["reference_cells"]==local_domains(rows,scope)[3],"independent-cell-evidence")
            fault=None
            delivered=False
            if wire:
                events=[e[0] for e in wire]
                values={k:v for k,v,r in wire}
                ck(values.get("screen")==ids,"need")
                ck(wire[0][2]==[pre,load(run.parent.parent/"draw.json")["value"],prev],"pre-binding")
                ck(wire[-1][1]==out,"result-binding")
                stages=["pre","screen"]
                packet=next((reply for kind,value,reply in wire if kind=="screen"),None)
                if ids:
                    receipt=values.get("receipt")
                    has_packet=isinstance(packet,dict) and bool(packet)
                    has_receipt=isinstance(receipt,dict) and "fault" in receipt
                    ck(has_packet,"missing-delivery")
                    ck(has_receipt,"missing-receipt")
                    delivered=has_packet and has_receipt
                    fault=receipt.get("fault") if has_receipt else None
                    stages+=["receipt","judgment"]
                    if delivered and fault:
                        gaps.append(fault)
                        if fault not in ("candidate-unavailable","norm-unavailable","wrong-v8.3.18","wrong-v8.3.20","wrong-v8.3.21",
                                         "norm-digest","old-trigger","candidate-digest"): errors.append(fault)
                        if "fault" in packet:
                            ck(fault==packet["fault"],"fault-class")
                            if fault.startswith("wrong-"): ck(packet.get("observed_sha256")==NORM_HASHES[fault[6:]],"observed-edition")
                        else:
                            section=packet.get("section",{})
                            interval=(section.get("line_start"),section.get("line_end"))
                            measured="body-range-or-digest"
                            if all(type(v) is int for v in interval):
                                measured={(7705,7709):"summary-only",(3306,3327):"end-plus-one",(3306,3331):"next-layer-included"}.get(interval,"body-range-or-digest")
                            if not packet.get("common"): measured="entrance-missing"
                            ck(measured==fault,"auditor-fault-class")
                        ck(values.get("judgment")==[] and out["use"]==[],"judged-without-text")
                    elif delivered:
                        sec=packet["section"]
                        mode=meta["mode"]
                        ck(packet["mode"]==mode and packet["assets"]==NAMES,"candidate-navigation")
                        ck([e.split("\t")[0] for e in packet["route"]]==(
                           ["Trigger L16–17","COMMON_RULE","NORM_SOURCE"] if mode=="full" else
                           ["ROW_OR_FIELD_LOOKUP","COMMON_ENTRANCE","COMMON_RULE","NORM_SOURCE"]),"navigation")
                        suffix=["COMMON_RULE\t0-19\t"+RULE_HASH,"NORM_SOURCE\t"+VERSION+"\t"+NORM_HASHES[VERSION]]
                        prefix=["Trigger L16–17"] if mode=="full" else [
                            "ROW_OR_FIELD_LOOKUP\t11\t"+mode+"\t"+NAMES[next(k for k in NAMES if k.startswith("Artifact_"))],
                            "COMMON_ENTRANCE\t0-19\t"+COMMON_HASH]
                        ck(packet["route"]==prefix+suffix,"navigation-binding")
                        ck(sha(packet["common"].encode())==receipt["common_sha256"]==COMMON_HASH and
                           sha(packet["owner"].encode())==receipt["owner_sha256"]==OWNER_HASH[mode],"entrance")
                        ck(sec["source_sha256"]==NORM_HASHES[VERSION] and sec["version"]==VERSION and
                           sha(sec["text"].encode())==sec["sha256"]==receipt["sha256"]==RULE_HASH and receipt["bytes"]==1308
                           and [sec[k] for k in ("line_start","line_end","byte_start","byte_end")]==[3306,3326,101002,102310],"receipt-body")
                        ck(out["use"]==values.get("judgment"),"use-to-result")
                else: ck(packet is None and not out["use"],"unnecessary-delivery")
                ck(events==stages+(["register"] if "op" in out else [])+["stop"],"wire-order")
                if meter is not None:
                    calls=[r[1] for r in meter if r[0]=="call"]
                    ck([s for s in calls if s in ("cue","inspect","judge","operate")]==
                       ["cue"]+(["inspect"] if ids else [])+(["judge"] if ids and not fault else [])+["operate"],"child-call-order")
                    ck(["return","operate",sha(raw(out))] in meter,"child-result")
                    if delivered and not fault:
                        ck(["call","judge",sha(raw(dict(p=pre,ids=ids,section=packet["section"],previous=prev)))] in meter and
                           ["return","judge",sha(raw(out["use"]))] in meter,"child-body-operands")
            if delivered and not fault:
                uses=out["use"]
                ck([u["event"] for u in uses]==ids,"use-coverage")
                for u in uses:
                    if u["event"] not in expected:
                        errors.append("unexpected-use")
                        continue
                    status,spans=expected[u["event"]]
                    wanted=[]
                    for condition,basis,*path in sorted(spans):
                        span=dict(condition=condition,basis=[dict(id=r[0],edition=r[1],time="PRE" if r in pre["rows"] else "incoming",
                                  sha256=sha(raw(r))) for r in rows if r[0] in basis])
                        if path:
                            span.update(path=path[0],relation=path[1])
                        wanted.append(span)
                    ck(u["necessity"]==("依存部分を限定再評価" if spans else "根拠不足・追加拡張保留"),"necessity-after-receipt")
                    ck(u["relation"]==status and u["scope"]==wanted and u["reevaluate"]==[span["condition"] for span in wanted],"relation-basis-scope")
                    ck(u["rule"]==dict(version=VERSION,sha256=RULE_HASH,lines=[3316,3318,3320,3322]),"normative-basis")
            state,q,basis,rev=reference_update(pre,external_layout=False)
            other="Y" if old["対象"]=="X" else "X"
            pending={}
            direct=set(pre["j"]["条件"]).intersection(old["条件"])
            own_only=bool(direct) and all(
                {target for target in ("X","Y") if any(r[1:]==[old["版"],"本文",
                  f"［{s}］{old['対象']}の参照根拠は{target}の欄である。"] for r in rows)}=={old["対象"]} for s in direct)
            if not own_only and state=="維持" and any(c["state"]!="確定" for c in local_domains(rows,pre["j"])[3].values()):
                incoming = {r[0] for r in pre["new"]}
                for key,v,kind,line in first_rows(rows):
                    if (kind=="本文" and line in {other+"の参照欄は昼夜で"+x+"。" for x in ("分かれる","共通する")}
                            and (v==old["版"] or {old["版"],v}=={"現稿","旧稿"})
                            and key in incoming and key not in expected):
                        pending[key]="関係未識別"
            ext={k:("関係未識別" if fault else v) for k,(v,sp) in expected.items() if not v.startswith("共通欄")}
            ext={**pending,**ext}
            if ext:
                ck(out.get("relations")==ext and out.get("residual")==[k for k,v in ext.items() if v=="独立残差"],"dependent-result")
                if state in ("維持","関係未識別","独立残差"):
                    state="独立残差" if "独立残差" in ext.values() else "関係未識別"
            else:
                ck(not out.get("relations") and not out.get("residual"),"unexpected-relations")
            if fault and any(v.startswith("共通欄") for v,_ in expected.values()): state,q,basis,rev="未識別",None,None,None
            ck(out["state"]==state and out.get("question")==q and out.get("update_revision")==rev,"operation-result")
            ck(out.get("basis")==basis,"question-basis")
            ck(out["held"]==(ids if fault else [k for k,(v,_) in expected.items() if v=="関係未識別"]),"limited-hold")
            op="更新" if state=="更新" else None
            ck(out.get("op")==op and route==([["0-17",op],["R20-B",op,"0-13今回使用部分"]] if op else []),"registration-scope")
            for name in ("registration.json","dispatch.json"):
                path=run/name
                if op:
                    record=read(path)
                    if record:
                        ck(record["operation"]==op and record["version"]==VERSION and record["sender"]==
                           ("0-17" if name=="registration.json" else "R20-B"),"registration-binding")
                        if wire and name=="registration.json": ck("register" in events and record["sequence"]==events.index("register"),"registration-time")
                else: ck(not path.exists(),"extra-registration")
    except (KeyError,TypeError,IndexError,ValueError) as exc:
        errors.append("invalid-evidence:"+str(exc))
    return dict(verdict="VIOLATION" if errors else "UNCONFIRMED" if gaps else "PASS_LIMITED",
                violations=sorted(set(errors)),gaps=sorted(set(gaps)))
