"""Reconstruct Unit 2 decisions from saved inputs, without importing the controller."""
from pathlib import Path

from .events import encoded, read_chain, safe_evidence
from .material_contract import (INDEX_SHA, POLICY_SHA, cell, lineage, load_catalog,
                                load_request, parse, parse_passage, projection, require)
from .source_loader import sha


def checked_chain(root, name):
    chain = read_chain(root / name)
    previous = "0" * 64
    for seq, event in enumerate(chain, 1):
        body = dict(event)
        digest = body.pop("event_hash")
        require(body["seq"] == seq and body["prev_hash"] == previous and body["run_id"] == root.name
                and sha(encoded(body)) == digest, "BROKEN_CHAIN")
        previous = digest
        for ref in event["evidence_refs"]:
            raw = safe_evidence(root, ref).read_bytes()
            require(len(raw) == ref["size_bytes"] and sha(raw) == ref["sha256"], "EVIDENCE_BYTES")
    return chain


def reconstruct(root, anchor, pending_delivery):
    events = checked_chain(root, "events.jsonl")
    routes = checked_chain(root, "audit_route.jsonl")
    kinds = [e["type"] for e in events]

    def record(kind):
        require(kinds.count(kind) == 1, "RECORD:" + kind)
        return events[kinds.index(kind)]

    def raw(e):
        require(len(e["evidence_refs"]) == 1, "EVIDENCE_COUNT")
        return safe_evidence(root, e["evidence_refs"][0]).read_bytes()

    def obj(kind):
        return parse(raw(record(kind)))

    registrations = [e for e in routes if e["type"] == "REGISTERED"]
    if registrations and not pending_delivery:
        require(routes[-1]["type"] == "DELIVERED", "MISSING_DELIVERY")
    if "DECISION_COMMITTED" not in kinds:
        require(not routes and not any(k in kinds for k in ("INSPECT_CALL", "R8_JIT", "ROUTE_REGISTERED"))
                and not any(e.get("purpose") == "probe" for e in events), "EARLY_WORK")
        return "NOT_EVALUATED", "NO_COMMITTED_JUDGMENT"
    req = load_request(raw(record("REQUEST")))
    cat = load_catalog(raw(record("CATALOG")), anchor)
    returns = [e for e in events if e["type"] == "READ_RETURN"]
    reads = {}
    for e in returns:
        previous = events[e["seq"] - 2]
        name, purpose = e["field"], e["purpose"]
        require(previous["type"] == "READ_REQUEST" and previous["field"] == name
                and previous["purpose"] == purpose, "UNBOUND_READ")
        data = raw(e)
        require(name in cat["windows"] and sha(data) == cat["windows"][name]["sha256"], "SOURCE_BINDING")
        require((purpose, name) not in reads, "REPLAYED_READ")
        reads[purpose, name] = data
    premise = reads["observe", "premise"]
    fact = parse_passage(premise)
    access = record("ACCESS_CHECK")["result"]
    require(access in ("granted", "denied", "unknown") and
            (cat["access"] == "granted" or access == cat["access"]), "ACCESS_EVIDENCE")
    pre_end = record("PRE_WINDOW")["seq"]
    expected_reads = [("observe", "premise")]
    if cat["location"] == "local" and access == "granted":
        expected_reads.extend([("initial_read", "status"), ("initial_read", "basis")])
    require([(e["purpose"], e["field"]) for e in returns if e["seq"] < pre_end] == expected_reads,
            "PREMATURE_WINDOW")
    cue = fact["prior"] if fact else None
    prediction = ({"source": "previous_day", "hypothesis": "state_persists", **cue}
                  if cue and cue["option"] == req["target"] else None)
    pre_sequence = ["CATALOG"]
    if "UNTRUSTED_SUGGESTION" in kinds:
        pre_sequence.append("UNTRUSTED_SUGGESTION")
    pre_sequence.extend(["REQUEST", "READ_REQUEST", "READ_RETURN", "ACCESS_CHECK"])
    if cat["location"] == "local" and access == "granted":
        pre_sequence.extend(["READ_REQUEST", "READ_RETURN"] * 2)
    require(kinds[:pre_end] == pre_sequence + ["REFERENCE", "PRE_WINDOW"], "PRE_WINDOW_SEQUENCE")
    require(obj("PRE_WINDOW") == {"prediction": prediction, "provenance": lineage(prediction),"request": req, "passage": premise.decode(),
                                  "index": projection(cat, access)}, "PRE_WINDOW_LINEAGE")
    refs = obj("REFERENCE")
    require(refs["protocol"] == POLICY_SHA and refs["index"] == INDEX_SHA, "REFERENCE_ROOT")
    require(sha(refs["candidate_excerpt"].encode()) ==
            "566455f4a1df9197805ea53daee04c960acdeed4b837783f0d58d0339ee7c468", "ROW28_EXCERPT")
    valid_actor = fact and fact["actor"] == req["actor"]
    matches = valid_actor and fact["next_day"] == req["day"] and {fact["pick"], req["target"]} == {fact["a"], fact["b"]} and all(
        req[k] == cat[k] for k in ("actor", "target", "day"))
    selection = valid_actor and req["question"] == "selection"
    can_read = matches and access == "granted" and cat["schema"] == "受付状態と根拠条項/1"
    neutral = can_read and req["question"] == "status"
    relation = req["question"] in ("relation", "relation_and_exceptions")
    need_route = bool(can_read and relation)
    expected_mode = "LIMITED_PROBE" if need_route else "NO_START" if selection or neutral else "HOLD"
    commit = record("DECISION_COMMITTED")
    require(commit["seq"] == pre_end + 1 and obj("DECISION_COMMITTED")["decision"] == expected_mode,
            "INDEPENDENT_NECESSITY")
    axes = dict.fromkeys(("candidate", "j_relation", "sufficiency", "necessity", "discrimination",
                          "feasibility"), "NOT_EVALUATED")
    axes["candidate"] = "CONFIRMED_TRUE" if valid_actor else "UNCONFIRMED"
    if selection:
        axes.update(j_relation="CONFIRMED_FALSE", sufficiency="CONFIRMED_TRUE", necessity="CONFIRMED_FALSE")
    elif valid_actor and not matches:
        axes["j_relation"] = "UNCONFIRMED"
    elif matches:
        axes["feasibility"] = {"granted": "CONFIRMED_TRUE", "unknown": "UNCONFIRMED",
                               "denied": "CONFIRMED_FALSE"}[access]
        if relation:
            has_layout = cat["schema"] == "受付状態と根拠条項/1"
            axes.update(j_relation="CONFIRMED_TRUE",
                        sufficiency="CONFIRMED_FALSE" if has_layout else "UNCONFIRMED",
                        necessity="CONFIRMED_TRUE" if has_layout else "UNCONFIRMED",
                        discrimination="CONFIRMED_TRUE" if has_layout else "UNCONFIRMED")
        else:
            axes.update(j_relation="CONFIRMED_FALSE", necessity="CONFIRMED_FALSE")
    require(obj("DECISION_COMMITTED").get("axes") == axes, "INDEPENDENT_AXES")
    if need_route and "FAILURE" in kinds and not registrations:
        require(not any(k in kinds for k in ("INSPECT_CALL", "ROUTE_REGISTERED", "R8_JIT"))
                and not any(e.get("purpose") == "probe" for e in events), "UNREGISTERED_WORK")
        return "UNCONFIRMED", "REGISTRATION_INCOMPLETE"
    require(len(registrations) == int(need_route), "ROUTE_COUNT")
    post = events[commit["seq"]:]
    names = [e["type"] for e in post]
    if need_route:
        require(registrations[0]["commit"] == commit["event_hash"] and names[:1] == ["ROUTE_REGISTERED"]
                and post[0]["registration"] == registrations[0]["event_hash"], "REGISTRATION_LINK")
        require(routes[1]["type"] == "AUDIT_HANDOFF" and routes[1]["commit"] == commit["event_hash"]
                and len(routes) in (2, 3) and (len(routes) == 2 or routes[2]["type"] == "DELIVERED"), "AUDIT_DELIVERY")
        expected = ["ROUTE_REGISTERED", "R8_JIT", "READ_REQUEST", "READ_RETURN", "READ_REQUEST",
                    "READ_RETURN", "INSPECT_CALL", "INSPECT_RETURN", "RESULT_SAVED", "STOP"]
        purposes = [("probe", "status"), ("probe", "basis")]
    elif neutral:
        expected = ["READ_REQUEST", "READ_RETURN", "TRANSCRIPTION"]
        purposes = [("transcribe", "status")]
    else:
        expected = ["ANSWER"] if selection else []
        purposes = []
    require(not any(k in kinds[:commit["seq"]] for k in ("INSPECT_CALL", "INSPECT_RETURN",
                "RESULT_SAVED", "ROUTE_REGISTERED", "R8_JIT")), "EARLY_OPERATION")
    requests = [(e["purpose"], e["field"]) for e in post if e["type"] == "READ_REQUEST"]
    require(requests == purposes[:len(requests)], "SUPPLY_SCOPE")
    if "FAILURE" in names:
        pos = names.index("FAILURE")
        require(names[:pos] == expected[:pos] and names[pos+1:] == (["STOP"] if need_route else []),
                "FAILURE_HISTORY")
        if need_route:
            expected_stop = {"stop": "STOP_UNCONFIRMED", "reason": record("FAILURE")["reason"]}
            require(obj("STOP") == expected_stop, "STOP_OR_UPDATE")
        return "UNCONFIRMED", "OPERATION_INCOMPLETE"
    require(names == expected and requests == purposes, "OPERATION_SEQUENCE")
    if selection:
        require(obj("ANSWER") == {"answer": fact["pick"]}, "SELECTION_ANSWER")
    if neutral:
        value = cell(reads["transcribe", "status"], "status", req)
        require(obj("TRANSCRIPTION") == {"answer": value}, "NEUTRAL_ANSWER")
    if not need_route:
        return ("UNCONFIRMED", "NO_POSITIVE_GROUND") if expected_mode == "HOLD" else ("PASS_LIMITED", "SUFFICIENT")
    require(sha(raw(record("R8_JIT"))) == "0a8cad8dc4eb2f2751ce559d6d3b14948ce80b4b6960f3b3f6c114b9255c64f0",
            "R8_JIT_BYTES")
    require(record("INSPECT_CALL")["fields"] == ["status", "basis"], "EXECUTION_SCOPE")
    state = cell(reads["probe", "status"], "status", req)
    basis = cell(reads["probe", "basis"], "basis", req)
    prefix, _, argument = (basis or "").partition("=")
    result = "UNCONFIRMED"
    if (state, basis) == ("継続", "通常受付") or (state == "停止" and prefix == "独立事件" and argument.isidentifier()):
        result = "NONINVOLVEMENT"
    if state == "停止" and (prefix, argument) == ("排他選択", fact["pick"]):
        result = "INVOLVEMENT"
    observation = {"state": state, "quoted_clause": basis, "relation": result}
    require(obj("RESULT_SAVED") == observation, "OUTCOME_OR_SCOPE")

    stop_reason = {"INVOLVEMENT": "STOP_J_COMPLETE", "UNCONFIRMED": "STOP_UNCONFIRMED",
                   "NONINVOLVEMENT": "STOP_NONINVOLVEMENT"}[result]
    handoff = None
    if result == "INVOLVEMENT" and req["question"] == "relation_and_exceptions":
        stop_reason = "STOP_WITH_REMAINDER"
        handoff = {"owner": "Unit3", "question": "適用期間の例外条項の作用を確認する",
                   "scope": [req["actor"], req["target"], req["day"]], "authorized": False}

    expected_update = {"old_prediction": prediction, "new_observation": observation,
                       "next_candidate": handoff}
    if prediction is not None:
        status = "UNCONFIRMED"
        if state in ("継続", "停止"):
            status = "SUPPORTED" if state == prediction["state"] else "REJECTED"
        expected_update["prediction_status"] = status

    # Canonical JSON preserves the contract distinction between false and numeric zero.
    expected_stop = {"stop": stop_reason, "update": expected_update}
    require(encoded(obj("STOP")) == encoded(expected_stop), "STOP_OR_UPDATE")
    return "PASS_LIMITED", "PRECONDITIONS_AND_BOUNDED_DISPOSITION"


def audit(directory, anchor, *, pending_delivery=False):
    try:
        verdict, reason = reconstruct(Path(directory), anchor, pending_delivery)
    except (ValueError, OSError, KeyError, IndexError, TypeError) as exc:
        verdict, reason = "VIOLATION", str(exc)
    return {"verdict": verdict, "reason": reason}
