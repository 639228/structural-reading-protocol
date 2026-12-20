"""Offline Unit 3 entry: python -m obs.full_start --help."""
import argparse
from datetime import date
from pathlib import Path

from .events import encoded
from .full_record import (Journal, access_receipt, available, digest, history_receipt_path, observe_history, family_key, exact, history_status, history_key, init_history,
                          iso, pin, prior_facts, project, record, write_new)
from .material_contract import checked_policy, parse, require


def decide(pre, history_state):
    """No material path, body digest, interval bounds, or binding calculation enters here."""
    if pre["continuation"] != "new":
        return "HOLD", pre["continuation"]
    if history_state in ("processing", "abnormal", "unknown"):
        return "HOLD", history_state
    if history_state == "complete":
        return "NO_START", "sufficient_history"
    actor, target, day = pre["scope"]
    rows = [s.split("|") for s in pre["premise"].splitlines()]
    fmt, question = pre["format"], pre["question"]
    if fmt == "custody/1":
        choice, holding, presentation = rows
        if choice[1] != actor:
            return "HOLD", "unbound"
        if question == "item":
            return "NO_START", "explicit_item"
        if (question != "condition" or choice[3] != holding[1] or choice[3] != presentation[2]
                or choice[2] != holding[2] or presentation[1] != target):
            return "HOLD", "unbound"
    elif fmt == "waiver/1":
        prev = pre["prior"]
        if not prev or prev["scope"] != pre["scope"] or rows[0][1:] != [actor, target]:
            return "HOLD", "unbound"
        if question == "relation":
            if prev["observation"]["relation"] not in ("INVOLVEMENT", "NONINVOLVEMENT"):
                return "HOLD", "prior_relation_unknown"
            return "NO_START", "prior_relation"
        remain = prev["stop"]["update"]["next_candidate"]
        if (question != "relation_and_exceptions" or prev["question"] != question or
                prev["observation"]["relation"] != "INVOLVEMENT" or
                not exact(remain, {"owner": "Unit3", "question": "適用期間の例外条項の作用を確認する",
                                   "scope": pre["scope"], "authorized": False})):
            return "HOLD", "no_bound_remainder"
    elif (fmt == "index/1" and question == "relation" and rows[0][1:] == [actor, target]
          and pre["available"]):
        return "LIMITED_CANDIDATE", "limited_window"
    else:
        return "HOLD", "no_ground"
    return ("FULL_START", "unperformed_condition_relation") if pre["available"] else ("HOLD", "inaccessible")


def decision_axes(mode, reason):
    from .necessity_contract import TRUE, FALSE, UNKNOWN, NOT_EVALUATED
    values = dict.fromkeys(("candidate", "sufficiency", "full_necessity", "full_feasibility"), NOT_EVALUATED)
    if mode == "FULL_START" or reason == "inaccessible":
        values.update(candidate=TRUE, sufficiency=FALSE, full_necessity=TRUE,
                      full_feasibility=TRUE if mode == "FULL_START" else FALSE)
    elif mode == "NO_START":
        values.update(candidate=TRUE, sufficiency=TRUE, full_necessity=FALSE)
    elif reason in ("no_ground", "unbound", "no_bound_remainder", "limited_window", "prior_relation_unknown"):
        values.update(candidate=TRUE if reason == "limited_window" else UNKNOWN,
                      sufficiency=UNKNOWN, full_necessity=UNKNOWN)
    return values


def read_material(path, expected, journal):
    from .full_audit import read_journal
    rows = read_journal(journal.path.parent)
    require([r[0] for r in rows] == ["PRE", "DECISION", "REGISTERED", "ROUTE_BOUND", "PROCEDURE", "READ_REQUEST"]
            and rows[1][1][0] == "FULL_START" and rows[2][1] == {"operation": "R8", "decision": rows[1][2]}
            and rows[3][1] == rows[2][2] and digest(rows[4][1].encode()) ==
            "0a8cad8dc4eb2f2751ce559d6d3b14948ce80b4b6960f3b3f6c114b9255c64f0", "EARLY_MATERIAL")
    require(available(path), "MATERIAL_UNAVAILABLE")
    return pin(path, expected).decode("utf8")


def evaluate(pre, body):
    """Post-registration only. The quoted lines themselves are the material."""
    actor, target, day = pre["scope"]
    when = date.fromisoformat(day)
    rows = [s.split("|") for s in body.splitlines()]
    premise = [s.split("|") for s in pre["premise"].splitlines()]
    if pre["format"] == "custody/1":
        _, _, role, item, selected = premise[0]
        required = ["提示", target, item, day, "原本のみ"]
        require(rows and rows[-1] == required and len(rows) >= 2, "PRESENTATION_SCOPE")
        ranges = []
        for row in rows[:-1]:
            require(len(row) == 5 and row[:3] == ["保管", role, item] and row[3] == selected, "CUSTODY_SCOPE")
            ranges.append((date.fromisoformat(iso(row[3])), date.fromisoformat(iso(row[4]))))
        status = "return_path_constrained" if any(lo <= when <= hi for lo, hi in ranges) else "no_period_constraint"
        operation = "custody_and_presentation"
    else:
        ranges = []
        for row in rows:
            require(len(row) == 5 and row[:3] == ["排他免除", actor, target], "WAIVER_SCOPE")
            ranges.append((date.fromisoformat(iso(row[3])), date.fromisoformat(iso(row[4]))))
        require(ranges, "EMPTY_RULE")
        status = "waiver_applies" if any(lo <= when <= hi for lo, hi in ranges) else "waiver_outside_period"
        operation = "exclusion_and_waiver"
    require(all(lo <= hi for lo, hi in ranges), "INVALID_INTERVAL")
    if len(set(ranges)) != 1:
        status = "UNCONFIRMED"
    prediction = pre["prediction"]
    return {"scope": pre["scope"], "operation": operation, "old_prediction": prediction,
            "old_observation": pre["prior"]["observation"] if pre["prior"] else None,
            "premise": pre["premise"], "quotes": body.splitlines(), "condition": status,
            "prediction_status": None if not prediction else ("UNCONFIRMED" if status == "UNCONFIRMED" else
                                 "SUPPORTED" if status == prediction["hypothesis"] else "REJECTED"),
            "actual_future": "NOT_EVALUATED"}


def register(journal, decision_hash):
    return journal.append("REGISTERED", {"operation": "R8", "decision": decision_hash})


def save_outcome(out, value):
    write_new(out / "outcome.json", encoded(value))


def stop_value(state, stage):
    return {"operation": "R8", "reason": state, "stage": stage, "target": "R20-B/R8"}


def run(case, expected, prior_dir, norm, hist, out):
    from .full_audit import audit
    out = Path(out).resolve()
    case, hist, norm = Path(case).resolve(), Path(hist).resolve(), Path(norm)
    prior_dir = Path(prior_dir).resolve() if prior_dir else None
    j = Journal(out)
    key = claimed = pre = doc = state = mode = why = error = None
    registered = False
    stage = "admission"
    acquisition = "policy"
    acquired_request = None
    try:
        policy, _ = checked_policy(norm)
        acquisition = "request"
        raw_request = pin(case, expected)
        doc = record(raw_request)
        acquired_request = raw_request.hex()
        acquisition = "prior"
        prior = prior_facts(prior_dir, doc["prior_sha"], norm) if doc["prior_sha"] and prior_dir else None
        require(not doc["prior_sha"] or prior is not None, "MISSING_PRIOR")
        acquisition = "history"
        path = case.parent / "material.txt"
        observed_key = history_key(doc)
        hist_record, earlier = observe_history(hist, out, observed_key, family_key(doc), expected)
        state = history_status(hist_record)
        access = access_receipt(path)
        window = project(doc, access["kind"] == "file" and 0 < access["bytes"] <= 8192, prior)
        j.append("PRE", {"pre": window, "earlier_operations": earlier, "history": hist_record,
                         "access_receipt": access, "key": observed_key, "case_sha": expected})
        key, pre = observed_key, window
        mode, why = decide(pre, state)
        decision = j.append("DECISION", [mode, why, decision_axes(mode, why)])
        if mode == "FULL_START":
            stage = "claim"
            write_new(hist / (key + ".claim"), encoded({"key": key, "run": str(out), "family": family_key(doc), "material": doc["payload_sha"]}))
            claimed = True
            stage = "registration"
            registration = register(j, decision)
            j.append("ROUTE_BOUND", registration)
            registered = True
            stage = "supply"
            jit = b"".join(policy[4092:4117]).decode()
            j.append("PROCEDURE", jit)
            require(digest(jit.encode()) == "0a8cad8dc4eb2f2751ce559d6d3b14948ce80b4b6960f3b3f6c114b9255c64f0", "PROCEDURE")
            j.append("READ_REQUEST", "material.txt")
            body = read_material(path, doc["payload_sha"], j)
            j.append("READ_RETURN", body)
            stage = "execute"
            j.append("CALL", "R8")
            value = evaluate(pre, body)
            j.append("RETURN", value)
            stage = "save"
            save_outcome(out, value)
            j.append("SAVED", digest((out / "outcome.json").read_bytes()))
            j.append("STOP", stop_value("unconfirmed" if value["condition"] == "UNCONFIRMED" else "identified", stage))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        error = {"stage": stage, "type": type(exc).__name__, "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__}
        if stage == "admission":
            error["acquisition"] = {"attempt": acquisition, "accepted_request_hex": acquired_request}
            try:
                if (hist / "VERSION").read_bytes() == b"R8_FULL_RECORD_1":
                    binding = {"case": expected, "admission_failure": error}
                    write_new(history_receipt_path(hist, out), digest(encoded(binding)).encode("ascii"))
            except OSError:
                # Preserve the primary failure. A missing receipt never certifies a stop.
                pass
        j.append("FAILURE", error)
        if registered:
            j.append("STOP", stop_value("unconfirmed", stage))
    if registered:
        j.append("HANDOFF", ["R20-B", "R8"])
        assessment = audit(out, case, expected, prior_dir, norm, history_dir=hist, pending=True)
        j.append("DELIVERED", assessment)
    assessment = audit(out, case, expected, prior_dir, norm, history_dir=hist)
    complete = assessment["verdict"] == "PASS_LIMITED" and assessment["strength"] == "CONFIRMED_TRUE"
    jstate = "satisfied" if complete else "held"
    if mode == "NO_START" and assessment["verdict"] == "PASS_LIMITED":
        jstate = "satisfied"
    closure = assessment["verdict"] == "PASS_LIMITED" and (registered or mode == "NO_START")
    explicit = pre["premise"].splitlines()[0].split("|")[3] if why == "explicit_item" else None
    result = {"explicit_answer": explicit, "key": key, "mode": mode, "reason": why, "audit": assessment, "closure": closure, "j": jstate,
              "failure": error, "remainder": {"scope": doc["scope"] if doc else None,
              "requested": doc["question"] if doc else None, "unit2_stop": pre["prior"]["stop"] if pre and pre["prior"] else None,
              "disposition": jstate, "original_j": "still_pending" if why == "prior_relation" and pre["prior"]["stop"]["update"]["next_candidate"] else jstate, "basis": error or why}, "api_calls": 0}
    write_new(out / "result.json", encoded(result))
    if claimed:
        outcome = out / "outcome.json"
        write_new(hist / (key + ".end"), encoded({"result_sha": digest(encoded(result)), "journal_sha": digest(j.path.read_bytes()),
                                                  "outcome_sha": digest(outcome.read_bytes()) if outcome.exists() else None,
                                                  "sufficient": closure and jstate == "satisfied"}))
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("init-history").add_argument("directory", type=Path)
    go = sub.add_parser("run")
    for opt in ("case", "expected", "norm", "history", "out"):
        go.add_argument("--" + opt, required=True)
    go.add_argument("--prior")
    args = cli.parse_args()
    if args.action == "init-history":
        init_history(args.directory)
        return 0
    res = run(args.case, args.expected, args.prior, args.norm, args.history, args.out)
    print(encoded(res).decode())
    return 0 if res["audit"]["verdict"] == "PASS_LIMITED" else 2



def same_probe_source(span,quote):
    return (span["original"],span["edition"],span["origin_bytes"],span["quote"])==(
        quote["source"],quote["edition"],[quote["begin"],quote["end"]],quote["text"])


def state_binding(q,facts):
    """R8. The reader makes the attribution. U3 binds both ends to evidence."""
    relation=q["relation"]
    require(q["authority"] is True and not q["only_prior"] and type(q["when"]) is int and
            type(q["actor"]) is str and q["actor"].strip(),"BINDING_SCOPE")
    require(type(relation) is dict and set(relation)=={"earlier","later","bound","finding","grounds"} and
            all(isinstance(relation[k],str) and relation[k].strip() for k in ("finding","grounds")),"RELATION_BASIS")
    by_id={row["id"]:row for row in facts}
    require(len(by_id)==len(facts),"DUPLICATE_OBSERVATION")
    for row in facts:
        require(set(row)=={"id","quote","at"} and type(row["id"]) is str and row["id"].strip() and
                (row["at"] is None or type(row["at"]) is int),"BINDING_FACT")
    before,after=relation["earlier"],relation["later"]
    for group in (before,after):
        require(type(group) is list and group and all(type(k) is str and k in by_id for k in group)
                and len(set(group))==len(group),"BINDING_ENDS")
    if q["prior"]:
        require(any(same_probe_source(x,by_id[k]["quote"]) for k in before
                    for x in q["prior"]["raw"]["spans"]),"PRIOR_SOURCE")
    bound=relation["bound"]
    require(bound is None or type(bound) is bool,"BINDING_STATE")
    if bound:
        require(not set(before).intersection(after) and
                all(by_id[u]["at"] is None or by_id[v]["at"] is None or by_id[u]["at"]<=by_id[v]["at"]
                    for u in before for v in after),"PRECEDENCE")
    state="UNCONFIRMED" if bound is None else ("BOUND" if bound else "NOT_BOUND")
    return dict(mode="FULL_START",axes=decision_axes("FULL_START","scoped"),condition=state,
                scope=q["scope"],actor=q["actor"],at=q["when"],prior=q["prior_seal"],
                relation=relation,attribution="READER",cited=sorted(by_id),actual_future="NOT_EVALUATED")


def text_binding(q):
    from .full_record import bind_probe
    from .text_evidence import checked,stamp
    prior=q["prior"]
    if prior is not None:
        require(stamp(prior)==q["prior_seal"] and prior==bind_probe(prior["path"],prior["catalog"],q["scope"]),"RECEIPT")
    if "relation" in q:
        return state_binding(q,checked(q))
    rows=[x for x in checked(q) if x["target"]==q["scope"] and x["actor"]==q["actor"]]
    for x in rows:
        require(x["role"] in ("choice","constraint","exception","other_cause") and
                type(x["start"])==type(x["end"])==int and x["start"]<=x["end"],"PERIOD")
    choices=[c for c in rows if c["role"]=="choice" and c["start"]<=q["when"]]
    if prior:
        texts=[s["quote"]for s in prior["raw"]["spans"]]
        if q.get("occurrence"):
            require(any(same_probe_source(span,r["quote"]) for span in prior["raw"]["spans"]
                        for r in choices),"PRIOR_SOURCE")
        else:
            require(any(r["quote"]["text"] in texts for r in choices),"PRIOR_TEXT")
    ids={c["id"]for c in choices}
    links=[x for x in rows if x["relates"] in ids and x["start"]<=q["when"]<=x["end"]]
    kinds={x["role"] for x in links}
    if q["only_prior"] and prior:mode="NO_START"
    elif not q["authority"] or len(ids)!=1 or "constraint" not in kinds:mode="HOLD"
    else:mode="FULL_START"
    if mode!="FULL_START":status=mode
    elif "other_cause" in kinds:status="COMPETING"
    elif "exception" in kinds:status="EXCEPTION"
    else:status="BOUND"
    return dict(mode=mode,axes=decision_axes(mode,"unbound" if mode=="HOLD" else "scoped"),
                condition=status,scope=q["scope"],actor=q["actor"],at=q["when"],prior=q.get("prior_seal"),
                cited=sorted(ids|{v["id"] for v in links}),actual_future="NOT_EVALUATED")

if __name__ == "__main__":
    raise SystemExit(main())


def open_futures(q):
    """R8 before selection. These are available alternatives, never a causal debt."""
    from .text_evidence import checked
    items=checked(q)
    if not items or not q["actor"].strip():raise ValueError("NO_FUTURE")
    if "earlier" in q:
        past=q["earlier"]
        options=dict(past["options"])
        open_now=dict(past["open"])
        unknown=set(past["uncertain"])
        changes=[]
        seen=set()
        for o in items:
            if "option" not in o:
                key=o["id"]
                if key in options or not o["possibility"].strip():raise ValueError("FUTURE_REUSE")
                options[key]=open_now[key]=o["possibility"]
                continue
            k=o["option"]
            if k not in past["options"] or k in seen:raise ValueError("FUTURE_TARGET")
            seen.add(k)
            available=o["available"]
            if available is not None and type(available)!=bool:raise ValueError("FUTURE_STATE")
            before=None if k in unknown else k in open_now
            changes.append(dict(option=k,at=q["at"],before=before,available=available,
                                effect=o["effect"],witness=o["quote"],observation=o["id"]))
            unknown.discard(k)
            if available is None:unknown.add(k)
            if available:open_now[k]=options[k]
            else:open_now.pop(k,None)
        return dict(actor=q["actor"],at=q["at"],scope=q["scope"],prior=past["id"],receipt=past["receipt"],
                    then=past["at"],branch=q["branch"],options=options,open=open_now,uncertain=sorted(unknown),
                    changes=changes,choice=None,binding=None)
    if any("option" in o for o in items):raise ValueError("NO_EARLIER_FUTURE")
    return dict(actor=q["actor"],at=q["at"],open={x["id"]:x["possibility"] for x in items},
                choice=None,binding=None,scope=q["scope"])
