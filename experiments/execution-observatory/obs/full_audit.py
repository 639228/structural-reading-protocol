"""Independent replay of the finite R8 contract. No import from the controller."""
from datetime import date
from pathlib import Path

from .events import encoded
from .full_record import digest, exact, family_key, history_key, history_receipt_path, history_status, iso, pin, prior_facts, record
from .material_contract import checked_policy, keys, parse, require


def read_journal(out):
    result, prev = [], "0" * 64
    for seq, line in enumerate((out / "journal.jsonl").read_bytes().splitlines(), 1):
        event = parse(line)
        keys(event, ("unit", "seq", "prev", "kind", "value", "hash"))
        measured = event.pop("hash")
        require(event["unit"] == out.name and type(event["seq"]) is int and event["seq"] == seq and event["prev"] == prev
                and digest(encoded(event)) == measured, "JOURNAL_CHAIN")
        prev = measured
        result.append((event["kind"], event["value"], measured))
    return result


def expected_decision(d, prev, access, hist):
    q, fmt = d["question"], d["format"]
    who, target, day = d["scope"]
    if d["continuation"] in ("carry", "reentry"):
        return ["HOLD", d["continuation"]]
    if hist in ("unknown", "abnormal", "processing"):
        return ["HOLD", hist]
    if hist == "complete":
        return ["NO_START", "sufficient_history"]
    require(hist == "empty", "HISTORY")
    lines = [s.split("|") for s in d["premise"].splitlines()]
    if fmt == "waiver/1":
        if prev["scope"] != [who, target, day] or lines != [["免除条項", who, target]]:
            return ["HOLD", "unbound"]
        if q == "relation":
            if prev["stop"]["stop"] == "STOP_UNCONFIRMED":
                return ["HOLD", "prior_relation_unknown"]
            return ["NO_START", "prior_relation"]
        if (prev["question"], q, prev["stop"]["stop"], prev["observation"]["relation"]) != (
                "relation_and_exceptions", "relation_and_exceptions", "STOP_WITH_REMAINDER", "INVOLVEMENT"):
            return ["HOLD", "no_bound_remainder"]
    elif fmt == "custody/1":
        choice, rule, condition = lines
        if choice[1] == who and q == "item":
            return ["NO_START", "explicit_item"]
        if not (q == "condition" and choice[1] == who and
                rule[1:] == [choice[3], choice[2]] and condition[1:] == [target, choice[3]]):
            return ["HOLD", "unbound"]
    elif lines == [["受付索引", who, target]] and access and q == "relation":
        return ["LIMITED_CANDIDATE", "limited_window"]
    else:
        return ["HOLD", "no_ground"]
    if not access:
        return ["HOLD", "inaccessible"]
    return ["FULL_START", "unperformed_condition_relation"]


def expected_outcome(doc, prior, body):
    actor, target, day = doc["scope"]
    observed = body.splitlines()
    clauses = [line.split("|") for line in observed]
    windows = set()
    if doc["format"] == "custody/1":
        choice = doc["premise"].splitlines()[0].split("|")
        require(clauses[-1] == ["提示", target, choice[3], day, "原本のみ"], "AUDIT_PRESENTATION")
        applicable = clauses[:-1]
        kind = "custody_and_presentation"
    else:
        applicable = clauses
        kind = "exclusion_and_waiver"
    require(applicable, "AUDIT_NO_CLAUSE")
    for clause in applicable:
        require(len(clause) == 5, "AUDIT_CLAUSE")
        if doc["format"] == "custody/1":
            require(clause[:4] == ["保管", choice[2], choice[3], choice[4]], "AUDIT_QUOTE")
        else:
            require(clause[:3] == ["排他免除", actor, target], "AUDIT_QUOTE")
        starts, ends = map(iso, clause[-2:])
        require(starts <= ends, "AUDIT_RANGE")
        windows.add((starts, ends))
    condition = "UNCONFIRMED"
    if len(windows) == 1:
        start, end = windows.pop()
        inside = start <= day <= end
        if kind == "custody_and_presentation":
            condition = "return_path_constrained" if inside else "no_period_constraint"
        else:
            condition = "waiver_applies" if inside else "waiver_outside_period"
    f = doc["prediction"]
    status = None
    if f:
        status = "UNCONFIRMED" if condition == "UNCONFIRMED" else ("SUPPORTED" if condition == "waiver_applies" else "REJECTED")
    return {"scope": [actor, target, day], "operation": kind, "old_prediction": f, "prediction_status": status,
            "old_observation": prior["observation"] if prior else None, "premise": doc["premise"],
            "quotes": observed, "condition": condition, "actual_future": "NOT_EVALUATED"}


def verdict(v, strength="NOT_EVALUATED", reason="bounded", integrity="PASS"):
    return {"integrity": integrity, "verdict": v, "strength": strength, "reason": reason}


def admission_request(failure, expected):
    """Read only evidence acquired before the recorded stop, never today's input."""
    point = failure.get("acquisition")
    if point is None:
        return None  # Legacy failures have no trustworthy acquired request bytes.
    keys(failure, ("stage", "type", "reason", "acquisition"))
    keys(point, ("attempt", "accepted_request_hex"))
    require(failure["stage"] == "admission" and all(isinstance(failure[k], str) for k in ("type", "reason")),
            "ADMISSION_DIAGNOSIS")
    if point["attempt"] in ("policy", "request"):
        require(point["accepted_request_hex"] is None, "ADMISSION_READ_AHEAD")
        return None
    require(point["attempt"] in ("prior", "history") and type(point["accepted_request_hex"]) is str,
            "ADMISSION_CHECKPOINT")
    raw = bytes.fromhex(point["accepted_request_hex"])
    require(digest(raw) == expected, "ADMISSION_REQUEST_BINDING")
    return record(raw)


def replay(out, case, expected, prior_dir, norm, pending, rows, history_dir, origin):
    require(Path(origin).name == out.name, "AUTHORITY_UNIT_MISMATCH")
    kinds = [k for k, v, h in rows]
    if kinds == ["FAILURE"]:
        require(rows[0][1]["stage"] == "admission" and not (out / "outcome.json").exists(), "ADMISSION_FAILURE")
        failure = rows[0][1]
        admission_request(failure, expected)
        if history_dir is not None:
            try:
                receipt = history_receipt_path(history_dir, origin).read_bytes()
            except OSError:
                receipt = None
            if receipt is not None:
                binding = {"case": expected, "admission_failure": failure}
                require(receipt == digest(encoded(binding)).encode("ascii"), "ADMISSION_OBSERVATION_MISMATCH")
        return verdict("UNCONFIRMED", reason="admission_incomplete")
    doc = record(pin(case, expected))
    prior = prior_facts(prior_dir, doc["prior_sha"], norm) if doc["prior_sha"] else None
    require(kinds[:2] == ["PRE", "DECISION"], "PRE_ORDER")
    snap = rows[0][1]
    keys(snap, ("history", "earlier_operations", "access_receipt", "pre", "case_sha", "key"))
    checked_policy(norm)
    seen = set()
    for link in snap["earlier_operations"]:
        keys(link, ("key", "material", "family", "status", "terminal"))
        require(link["key"] not in seen and link["key"] != snap["key"] and link["family"] == family_key(doc)
                and link["status"] in ("complete", "processing", "abnormal", "unknown"), "EARLIER_OPERATION")
        seen.add(link["key"])
    available = snap["pre"]["available"]
    require(type(available) is bool and snap["case_sha"] == expected and snap["key"] == history_key(doc), "PRE_BINDING")
    access = snap["access_receipt"]
    keys(access, ("kind", "bytes"))
    require(access["kind"] in ("file", "unavailable", "indirect") and
            (type(access["bytes"]) is int if access["kind"] == "file" else access["bytes"] is None), "ACCESS_RECEIPT")
    require(available is (access["kind"] == "file" and 0 < access["bytes"] <= 8192), "ACCESS_PROJECTION")
    projected = {k: doc[k] for k in ("scope", "question", "premise", "format", "continuation", "prediction")}
    require(exact(snap["pre"], dict(projected, available=available, prior=prior)), "PRE_LINEAGE")
    require(snap["history"]["key"] == snap["key"], "HISTORY_KEY")
    if history_dir is None:
        return verdict("UNCONFIRMED", reason="HISTORY_AUTHORITY_UNAVAILABLE")
    try:
        receipt = history_receipt_path(history_dir, origin).read_bytes()
    except OSError:
        return verdict("UNCONFIRMED", reason="HISTORY_AUTHORITY_UNAVAILABLE")
    import re
    if not re.fullmatch(b"[0-9a-f]{64}", receipt):
        return verdict("UNCONFIRMED", reason="HISTORY_AUTHORITY_UNREADABLE")
    binding = {"case": expected, "key": history_key(doc), "history": snap["history"], "earlier": snap["earlier_operations"]}
    require(receipt == digest(encoded(binding)).encode("ascii"), "HISTORY_OBSERVATION_MISMATCH")
    decision = expected_decision(doc, prior, available, history_status(snap["history"]))
    states = {"candidate": "NOT_EVALUATED", "sufficiency": "NOT_EVALUATED", "full_necessity": "NOT_EVALUATED",
              "full_feasibility": "NOT_EVALUATED"}
    if decision[1] in ("unperformed_condition_relation", "inaccessible"):
        states.update(candidate="CONFIRMED_TRUE", sufficiency="CONFIRMED_FALSE", full_necessity="CONFIRMED_TRUE",
                      full_feasibility="CONFIRMED_TRUE" if available else "CONFIRMED_FALSE")
    elif decision[0] == "NO_START":
        states.update(candidate="CONFIRMED_TRUE", sufficiency="CONFIRMED_TRUE", full_necessity="CONFIRMED_FALSE")
    elif decision[1] in ("unbound", "no_ground", "limited_window", "no_bound_remainder", "prior_relation_unknown"):
        states.update(candidate="CONFIRMED_TRUE" if decision[0] == "LIMITED_CANDIDATE" else "UNCONFIRMED",
                      sufficiency="UNCONFIRMED", full_necessity="UNCONFIRMED")
    require(exact(rows[1][1], decision + [states]), "INDEPENDENT_NECESSITY")
    if decision[0] != "FULL_START":
        require(len(rows) == 2 and not (out / "outcome.json").exists(), "UNAUTHORIZED_WORK")
        return verdict("PASS_LIMITED" if decision[0] == "NO_START" else "UNCONFIRMED",
                       "CONFIRMED_TRUE" if decision[0] == "NO_START" else "NOT_EVALUATED", decision[1])
    normal = ["REGISTERED", "ROUTE_BOUND", "PROCEDURE", "READ_REQUEST", "READ_RETURN", "CALL", "RETURN", "SAVED"]
    pos = kinds.index("FAILURE") if "FAILURE" in kinds else kinds.index("STOP")
    steps = kinds[2:pos]
    require(steps == normal[:len(steps)], "OPERATION_ORDER")
    vals = {k: v for k, v, h in rows}
    registered = "ROUTE_BOUND" in steps
    if steps:
        require(exact(vals["REGISTERED"], {"operation": "R8", "decision": rows[1][2]}), "REGISTRATION")
    if registered:
        require(vals["ROUTE_BOUND"] == rows[2][2], "ROUTE_LINK")
    if "PROCEDURE" in steps:
        require(digest(vals["PROCEDURE"].encode()) == "0a8cad8dc4eb2f2751ce559d6d3b14948ce80b4b6960f3b3f6c114b9255c64f0", "JIT")
    if "READ_REQUEST" in steps:
        require(vals["READ_REQUEST"] == "material.txt", "READ_SCOPE")
    if "READ_RETURN" in steps:
        require(digest(vals["READ_RETURN"].encode()) == doc["payload_sha"], "READ_SOURCE")
    if "CALL" in steps:
        require(vals["CALL"] == "R8", "CALL_SCOPE")
    value = None
    if "RETURN" in steps:
        value = expected_outcome(doc, prior, vals["READ_RETURN"])
        require(exact(vals["RETURN"], value), "OUTCOME")
    if "SAVED" in steps:
        require(exact(parse(pin(out / "outcome.json", vals["SAVED"])), value), "SAVED_VALUE")
    else:
        require(not (out / "outcome.json").exists(), "UNBOUND_SAVED_FILE")
    tail = kinds[pos:]
    if "FAILURE" in kinds:
        failure = vals["FAILURE"]
        keys(failure, ("stage", "type", "reason"))
        allowed = {0: ("claim", "registration"), 1: ("registration",), 2: ("supply",), 3: ("supply",),
                   4: ("supply",), 5: ("execute",), 6: ("execute",), 7: ("save",)}
        require(failure["stage"] in allowed.get(len(steps), ()) and type(failure["reason"]) is str, "FAILURE_STAGE")
        tail = tail[1:]
        stage, reason = failure["stage"], "unconfirmed"
        answer = verdict("UNCONFIRMED", "UNCONFIRMED", stage + "_incomplete")
    else:
        require(steps == normal, "INCOMPLETE_OPERATION")
        stage = "save"
        reason = "unconfirmed" if value["condition"] == "UNCONFIRMED" else "identified"
        answer = verdict("PASS_LIMITED", "UNCONFIRMED" if reason == "unconfirmed" else "CONFIRMED_TRUE")
    if registered:
        require(tail == (["STOP", "HANDOFF"] if pending else ["STOP", "HANDOFF", "DELIVERED"]), "DELIVERY_SEQUENCE")
        require(exact(vals["STOP"], {"operation": "R8", "target": "R20-B/R8", "reason": reason, "stage": stage}), "STOP")
        require(exact(vals["HANDOFF"], ["R20-B", "R8"]), "SOLID_AUDIT_TARGET")
        if not pending:
            require(exact(vals["DELIVERED"], answer), "FAKE_DELIVERY")
    else:
        require(not tail, "UNREGISTERED_EXECUTION")
    return answer


def audit(out, case, expected, prior_dir, norm, *, pending=False, history_dir=None, origin=None):
    try:
        rows = read_journal(out)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return verdict("VIOLATION", reason=str(exc), integrity="FAIL")
    try:
        return replay(out, case, expected, prior_dir, norm, pending, rows, history_dir, origin or out)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        return verdict("VIOLATION", reason=str(exc))


def verify_saved(out, case, expected, prior_dir, norm, *, history_dir=None, origin=None):
    """Check final persisted disposition as well as delivery and gate replay."""
    assessment = audit(out, case, expected, prior_dir, norm, history_dir=history_dir, origin=origin)
    if assessment["verdict"] == "VIOLATION" or assessment["reason"].startswith("HISTORY_AUTHORITY_"):
        return assessment
    try:
        rows = read_journal(out)
        vals = {k: v for k, v, h in rows}
        doc = record(pin(case, expected)) if "PRE" in vals else None
        mode, why = vals.get("DECISION", [None, None])[:2]
        failure = vals.get("FAILURE")
        pre = vals.get("PRE", {}).get("pre")
        old = pre["prior"] if pre else None
        accepted = assessment["verdict"] == "PASS_LIMITED"
        settled = accepted and (assessment["strength"] == "CONFIRMED_TRUE" or mode == "NO_START")
        state = "satisfied" if settled else "held"
        result = parse((out / "result.json").read_bytes())
        if doc is None and failure:
            doc = admission_request(failure, expected)
        target = {"scope": doc["scope"] if doc else None, "requested": doc["question"] if doc else None,
                  "unit2_stop": old["stop"] if old else None, "disposition": state,
                  "original_j": "still_pending" if why == "prior_relation" and old["stop"]["update"]["next_candidate"] else state,
                  "basis": failure or why}
        expected_result = {"explicit_answer": doc["premise"].splitlines()[0].split("|")[3] if why == "explicit_item" else None,
                           "key": vals.get("PRE", {}).get("key"), "mode": mode, "reason": why, "failure": failure,
                           "audit": assessment, "j": state, "remainder": target, "api_calls": 0,
                           "closure": accepted and ("DELIVERED" in vals or mode == "NO_START")}
        # Old admission stops did not say whether the request had been accepted.
        # Check all determinable fields, including the non-start and non-closure.
        unknown_reach = (failure and failure.get("stage") == "admission" and "acquisition" not in failure
                         and failure.get("reason") not in ("NORM_ANCHOR", "INDEX_ANCHOR"))
        if unknown_reach:
            rest = result["remainder"]
            if rest.get("scope") is not None or rest.get("requested") is not None:
                require(type(rest["scope"]) is list and len(rest["scope"]) == 3
                        and all(type(part) is str for part in rest["scope"])
                        and type(rest["requested"]) is str, "FINAL_DISPOSITION")
                # No later copy of the case can prove those two historical values.
                rest = dict(rest, scope=None, requested=None)
                result = dict(result, remainder=rest)
                require(exact(result, expected_result), "FINAL_DISPOSITION")
                return verdict("UNCONFIRMED", reason="LEGACY_ADMISSION_REACH_UNRECORDED")
        require(exact(result, expected_result), "FINAL_DISPOSITION")
        return assessment
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        return verdict("VIOLATION", reason=str(exc))
