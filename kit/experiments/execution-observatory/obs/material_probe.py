"""Offline, material-aware parallel entry. Run with python -m obs.material_probe."""
import argparse
import json
from pathlib import Path

from .events import EvidenceStore, write_json, encoded
from .source_loader import sha
from .material_contract import (
    INDEX_SHA, POLICY_SHA, accessible, binding, cell, checked_policy,
    lineage, load_catalog, load_request, parse_passage, projection, read_window, require,
)
from .necessity_contract import FALSE, NOT_EVALUATED, TRUE, UNKNOWN


def decide(pre):
    if pre.get("contract") in ("ROW28_WINDOW_1","ROW28_OPEN_2"):
        return window_decision(pre)
    """Only this serializable pre-window enters the necessity judgment."""
    require(pre["provenance"] == lineage(pre["prediction"]), "PRE_WINDOW_LINEAGE")
    req, index = pre["request"], pre["index"]
    fact = parse_passage(pre["passage"].encode())
    axes = dict.fromkeys(("candidate", "j_relation", "sufficiency", "necessity",
                          "discrimination", "feasibility"), NOT_EVALUATED)

    def finish(mode, reason, **details):
        return {"decision": mode, "reason": reason, "axes": axes, **details}

    if not fact or fact["actor"] != req["actor"]:
        axes["candidate"] = UNKNOWN
        return finish("HOLD", "PASSAGE_OUTSIDE_GRAMMAR")
    axes["candidate"] = TRUE
    if req["question"] == "selection":
        axes.update(j_relation=FALSE, sufficiency=TRUE, necessity=FALSE)
        return finish("NO_START", "EXPLICIT_SELECTION", answer=fact["pick"])
    if not binding(req, index, fact):
        axes["j_relation"] = UNKNOWN
        return finish("HOLD", "UNBOUND_INDEX")
    axes["feasibility"] = {"unknown": UNKNOWN, "denied": FALSE, "granted": TRUE}[index["access"]]
    if req["question"] == "status":
        axes.update(j_relation=FALSE, necessity=FALSE)
        if axes["feasibility"] != TRUE or index["schema"] == "index-only":
            return finish("HOLD", "TRANSCRIPTION_UNAVAILABLE")
        return finish("NO_START", "NEUTRAL_TRANSCRIPTION")
    axes["j_relation"] = TRUE
    if index["schema"] == "index-only":
        axes.update(sufficiency=UNKNOWN, necessity=UNKNOWN, discrimination=UNKNOWN)
        return finish("HOLD", "NO_DISCRIMINATING_LAYOUT")
    axes.update(sufficiency=FALSE, necessity=TRUE, discrimination=TRUE)
    # A selection alone entails neither continued admission nor exclusion by a rule.
    witness = {"observed_selection": fact["pick"], "open_alternatives": [
        "admission_continues", "admission_excludes_selected_option"],
        "required_comparison": ["dated admission", "basis clause", "observed selection"]}
    if axes["feasibility"] != TRUE:
        return finish("HOLD", "WINDOW_UNAVAILABLE", witness=witness)
    return finish("LIMITED_PROBE", "BOUNDED_RELATION_REQUIRED", witness=witness)


def inspect_record(req, fact, windows, r8):
    if req.get("contract") in ("ROW28_WINDOW_1","ROW28_OPEN_2"):
        return inspect_window(req, fact, windows, r8)
    require("予測を債務へ昇格させていないか。".encode() in r8, "R8_REFERENCE")
    state = cell(windows["status"], "status", req)
    clause = cell(windows["basis"], "basis", req)
    if state == "継続" and clause == "通常受付":
        relation = "NONINVOLVEMENT"
    elif state == "停止" and clause == "排他選択=" + fact["pick"]:
        relation = "INVOLVEMENT"
    elif state == "停止" and clause and clause.startswith("独立事件=") and clause.removeprefix("独立事件=").isidentifier():
        relation = "NONINVOLVEMENT"
    else:
        relation = "UNCONFIRMED"
    return {"relation": relation, "state": state, "quoted_clause": clause}


def close_probe(req, fact, outcome):
    if req.get("contract") in ("ROW28_WINDOW_1","ROW28_OPEN_2"):
        return dict(stop="STOP_WITH_REMAINDER",update={"observation":outcome,"owner":"reader","authorized":False})
    relation = outcome["relation"]
    stop = {"NONINVOLVEMENT": "STOP_NONINVOLVEMENT", "INVOLVEMENT": "STOP_J_COMPLETE",
            "UNCONFIRMED": "STOP_UNCONFIRMED"}[relation]
    remaining = None
    if relation == "INVOLVEMENT" and req["question"] == "relation_and_exceptions":
        stop = "STOP_WITH_REMAINDER"
        remaining = {"owner": "Unit3", "question": "適用期間の例外条項の作用を確認する",
                     "scope": [req["actor"], req["target"], req["day"]], "authorized": False}
    prior = fact["prior"]
    update = {"old_prediction": None, "new_observation": outcome, "next_candidate": remaining}
    if prior and prior["option"] == req["target"]:
        update["old_prediction"] = {"source": "previous_day", "hypothesis": "state_persists", **prior}
        update["prediction_status"] = ("UNCONFIRMED" if outcome["state"] not in ("継続", "停止")
                                       else "SUPPORTED" if outcome["state"] == prior["state"] else "REJECTED")
    return {"stop": stop, "update": update}


def run(request, catalog, expected, norm, out, candidate_note=None, *, window_source=None):
    from .material_audit import audit

    store = EvidenceStore(out)
    base = Path(catalog).resolve().parent
    stage = "admission"
    registered = False
    committed = None

    def save(kind, value):
        ref = store.save("material", f"{len(store.chains['events.jsonl']) + 1:03d}-{kind}", value)
        return store.append(kind, refs=[ref])

    def acquire(cat, name, purpose):
        store.append("READ_REQUEST", field=name, purpose=purpose)
        raw = read_window(base, cat, name)
        ref = store.save("bytes", f"{len(store.chains['events.jsonl']):03d}-{name}", raw)
        store.append("READ_RETURN", refs=[ref], field=name, purpose=purpose)
        return raw

    try:
        natural=window_source is not None
        if not natural:
            policy, index_lines = checked_policy(norm)
        raw_cat = Path(catalog).read_bytes()
        if natural:
            require(sha(raw_cat)==expected and window_source.unchanged(), "NL_ANCHOR")
            cat=json.loads(raw_cat)
            require(cat["version"]=="ROW28_WINDOW_1" and cat["location"]=="external","WRONG_CATALOG")
        else:
            cat = load_catalog(raw_cat, expected)
        save("CATALOG", raw_cat)
        if candidate_note is not None:
            require(isinstance(candidate_note, str) and len(candidate_note) <= 2048, "NOTE_SIZE")
            save("UNTRUSTED_SUGGESTION", {"note": candidate_note, "authority": "candidate_only"})
        raw_req = Path(request).read_bytes()
        req = json.loads(raw_req) if natural else load_request(raw_req)
        if natural:
            if req["contract"]=="ROW28_OPEN_2":
                from .material_contract import probe_plan
                require(req["plan"]==probe_plan(req["job"],cat),"OWNER_PLAN")
            else:
                require(req["contract"]==cat["version"] and req["plan"]=={"fields":["status","basis"]},"UNBOUND_PLAN")
        save("REQUEST", raw_req)
        text = acquire(cat, "premise", "observe").decode("utf8")
        fields = ("status", "basis") if cat["location"] == "local" else req["plan"]["fields"]
        access = accessible(base, cat, fields)
        store.append("ACCESS_CHECK", result=access)
        if cat["location"] == "local" and access == "granted":
            for name in ("status", "basis"):
                acquire(cat, name, "initial_read")
        if natural:
            save("REFERENCE",req["gate"]["norm_refs"])
            pre=dict(contract=req["contract"],request=req,access=access,passage=text)
            fact=dict(output=Path(out),catalog=cat)
        else:
            save("REFERENCE", {"protocol": POLICY_SHA, "index": INDEX_SHA,
                               "scope": ["0-13", "0-14", "0-17", "R8", "ROW28"],
                               "candidate_excerpt": b"".join(index_lines[19063:19099]).decode()})
            pre = {"request": req, "index": projection(cat, access), "passage": text}
            fact = parse_passage(text.encode())
            cue = fact["prior"] if fact else None
            pre["prediction"] = ({"source": "previous_day", "hypothesis": "state_persists", **cue}
                                 if cue and cue["option"] == req["target"] else None)
            pre["provenance"] = lineage(pre["prediction"])
        save("PRE_WINDOW", pre)
        decision = decide(pre)
        commit = save("DECISION_COMMITTED", decision)
        committed = decision["decision"]
        if committed == "LIMITED_PROBE":
            registered_event = store.append("REGISTERED", route=True, operation="R8", commit=commit["event_hash"])
            registered = True
            store.append("ROUTE_REGISTERED", registration=registered_event["event_hash"])
            stage = "limited_work"
            if natural:
                require(window_source.unchanged(),"SOURCE_CHANGED")
                r8=window_source.extract("R8",version="v8.3.22")["text"].encode()
                require(sha(r8)=="c68d10d60a361b0126b0df36a9967d8810c28eb28fef953ae4af46a6552bd2c3","WRONG_R8")
                with (Path(out)/"rule.r8").open("xb") as f:
                    f.write(r8)
            else:
                r8 = b"".join(policy[4092:4117])
            save("R8_JIT", r8)
            windows = {key: acquire(cat, key, "probe") for key in req["plan"]["fields"]}
            store.append("INSPECT_CALL", fields=list(windows))
            outcome = inspect_record(req, fact, windows, r8)
            store.append("INSPECT_RETURN")
            save("RESULT_SAVED", outcome)
            save("STOP", close_probe(req, fact if natural else parse_passage(text.encode()), outcome))
        elif decision["reason"] == "NEUTRAL_TRANSCRIPTION":
            value = cell(acquire(cat, "status", "transcribe"), "status", req)
            require(value in ("停止", "継続"), "TRANSCRIPTION_UNCONFIRMED")
            save("TRANSCRIPTION", {"answer": value})
        elif committed == "NO_START":
            save("ANSWER", {"answer": decision["answer"]})
    except (OSError, ValueError, TypeError, KeyError) as exc:
        store.append("FAILURE", stage=stage, reason=str(exc))
        if registered:
            save("STOP", {"stop": "STOP_UNCONFIRMED", "reason": str(exc)})
    if registered:
        store.append("AUDIT_HANDOFF", route=True, target="R8", commit=commit["event_hash"])
    assessment = audit(out, expected, pending_delivery=registered)
    if registered:
        store.append("DELIVERED", route=True, assessment=assessment["verdict"])
        assessment = audit(out, expected)
    summary = {"decision": committed, "audit": assessment, "api_calls": 0,
               "failure": next((e["reason"] for e in store.chains["events.jsonl"] if e["type"] == "FAILURE"), None)}
    write_json(Path(out) / "result.json", summary)
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("request", "catalog", "catalog-sha", "norm", "out"):
        cli.add_argument("--" + flag, required=True)
    cli.add_argument("--candidate-note", help="Untrusted suggestion, never supplied to the decision or worker")
    args = cli.parse_args()
    result = run(args.request, args.catalog, args.catalog_sha, args.norm, args.out, args.candidate_note)
    print(json.dumps(result, ensure_ascii=True))
    return 2 if result["failure"] or result["audit"]["verdict"] == "VIOLATION" else 0


def window_decision(pre):
    from .gate_integrity import decision_evaluation_errors
    req=pre["request"]
    gate=req["gate"]
    require(not decision_evaluation_errors(gate) and gate["judgment"]==req["job"]["id"],"GATE")
    require(pre["passage"]==req["job"]["text"],"PRE_SOURCE")
    mode=gate["decision"]
    if mode=="LIMITED_PROBE":
        require(req["job"]["index"]["id"]==req["observation"]["missing"],"INDEX")
        if pre["access"]!="granted":
            return dict(decision="HOLD",reason="ACCESS_CHANGED")
    return dict(decision=mode, reason=gate["reason_code"], answer=pre["passage"] if mode=="NO_START" else None)


def inspect_window(req, context, windows, r8):
    """Measure the actual U9->U7 read path. No text is recoded as a legacy fact."""
    from .update_broker import window
    require("予測を債務へ昇格させていないか。".encode() in r8, "R8_REFERENCE")
    trace={"stores":[]}
    root=context["output"]
    rows=[]
    for size in req["job"]["index"]["inputs"]:
        witness=root/("sample-"+str(size))
        (witness/"windows").mkdir(parents=True)
        # Controlled byte payloads. They are not quotations or model input facts.
        body=b"x"*size
        slot={"size":size,"version":"boundary-v1","sha":sha(body)}
        write_json(witness/"catalog.json",{"record":{"H":slot}})
        (witness/"windows"/"record.H").write_bytes(body)
        reply=window(witness,witness,"H",trace)
        if reply[0]=="text":
            require(bytes.fromhex(reply[1])==body and reply[2]==slot["version"],"BODY")
            result="text"
        elif reply==["contract","size"]:
            result="size"
        else:
            result="unresolved"
        rows.append(dict(bytes=size,result=result))
    write_json(root/"measurement.json",trace)
    flexible=req["contract"]=="ROW28_OPEN_2"
    require(list(windows)==(req["plan"]["fields"] if flexible else ["status","basis"]),"WINDOW_PAIR")
    spans=[]
    for key,raw in windows.items():
        pos=context["catalog"]["windows"][key]
        spans.append(dict(**pos,field=key,quote=raw.decode("utf8")))
    if flexible:
        p=req["job"]["probe"]
        if p["kind"]=="text":
            rows=[dict(field=k,result="equal" if windows[k]==v.encode() else "different")
                  for k,v in p["compare"].items()]
        require(rows and all(r["result"]!="unresolved" for r in rows),"NO_MEASUREMENT")
        return dict(relation="LIMITED_OBSERVATION",surface=p["kind"],observations=rows,spans=spans,
                    interpretation="PENDING_LLM",measurement_sha=sha(encoded(trace)))
    return dict(relation="OBSERVED_DIFFERENCE" if [x["result"] for x in rows]==["text","size"]
                else "UNCONFIRMED",observations=rows,spans=spans,
                interpretation="PENDING_LLM",measurement_sha=sha(encoded(trace)))


if __name__ == "__main__":
    raise SystemExit(main())
