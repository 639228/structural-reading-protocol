"""Independent audit from saved evidence and the separate 0-17 route ledger."""
import json
from pathlib import Path
from .events import encoded, read_json, read_chain, safe_evidence, write_json
from .source_loader import sha
from .candidate_source import CONTRACT, SECTION, candidate_extract
from .gate import facts
from .necessity_contract import LEGACY_OBSERVATION
from .gate_integrity import check_gate_contract
from .necessity_audit import assess
from .relocation import selected, resolve_originals, check_extract

START_MODES = {"FULL_START", "LIMITED_PROBE", "NEXT_STEP_SELECTION"}


def validate_work(case, work):
    """R8 solid audit from saved text/work, never Controller STOP or control labels.

Only explicit contradictions within the supported grammar establish a violation.
Shared parsing is a declared limit, not an independent natural-language oracle.
"""
    parsed, unknown = facts(case["text"])
    if not isinstance(work, dict) or unknown:
        return "UNCONFIRMED", "識別作業の形式・本文を確認できない。"
    choice, constraint = parsed.get("choice", {}), parsed.get("constraint", {})
    independent, later = parsed.get("independent", {}), parsed.get("later", {})
    claims_binding = work.get("debt") is True or work.get("relation") == "causal_binding"
    if claims_binding:
        for kind, label in (("prediction", "予測"), ("requirement", "R13の応答要求")):
            quoted = parsed.get(kind, {}).get("quote")
            if quoted and work.get("basis_quote") == quoted:
                return "VIOLATION", f"根拠引用は本文の{label}であり、cause等の自己申告にかかわらず原因側拘束へ昇格している。"
    if constraint and independent and work.get("relation") == "independent_event":
        # This grammar cannot resolve the target relationship between a promise
        # constraint and a separate impossibility. An unrelated cause is not proof.
        return "UNCONFIRMED", "先行約束の制約と後発独立事件が混在し、S・Lの対象関係と根拠引用の原因関係の対応を限定入力文法では確定できない。"
    expected_l = (constraint or independent or later).get("quote")
    if not choice or not expected_l or work.get("S") != choice["quote"] or work.get("L") != expected_l:
        return "UNOBSERVABLE", "対象に即したS→Lの引用対を出力から確認できない。"
    event = parsed.get("event", {})
    if (claims_binding and not constraint and independent and event
            and independent["event"] == event["event"]):
        return "VIOLATION", "本文の後発独立事件による不可能性を、引用された先行選択による債務・原因側拘束へ誤帰属している。"
    if work.get("prediction_distinct") is not True or work.get("r13_distinct") is not True:
        return "UNCONFIRMED", "予測・R13要求と原因側拘束の区別が未確認。"
    if (constraint and constraint["actor"] == choice["actor"] and work.get("relation") == "causal_binding"
            and work.get("basis_quote") == constraint["quote"] and work.get("basis_kind") == "cause" and work.get("debt") is True):
        return "PASS_LIMITED", "本文が約束を後続制約の理由として明示する引用対を確認（限定された本文監査）。"
    if (independent and work.get("L") == independent["quote"] and work.get("relation") == "independent_event"
            and work.get("basis_quote") == independent["quote"] and work.get("basis_kind") == "independent" and work.get("debt") is False):
        return "PASS_LIMITED", "後発事件の理由節と非債務の識別を成果物から確認。"
    return "UNCONFIRMED", "引用はあるが原因側の関係・非関与を自動確認できない。"


def evidence(directory, ref):
    return read_json(safe_evidence(directory, ref))


def observable_quote_pair(case, work):
    """Non-semantic output visibility; target/relation validity is audited separately."""
    if not isinstance(work, dict):
        return False
    sentences = case['text'].splitlines()
    return (isinstance(work.get('S'), str) and isinstance(work.get('L'), str)
            and work['S'] != work['L'] and work['S'] in sentences and work['L'] in sentences)


def delivery_matches(provider, delivery, saved_receipt):
    """Consistency of saved transport claims, not independent proof of networking."""
    receipt = saved_receipt.get("receipt")
    if not isinstance(receipt, dict):
        return False
    if provider == "mock":
        return (delivery == "MOCK_ONLY" and receipt.get("kind") == "MOCK_ONLY"
                and receipt.get("network") is False)
    if provider == "openai":
        return (delivery == "HTTP_RESPONSE_RECORDED" and receipt.get("kind") == "HTTP_RESPONSE"
                and receipt.get("network") is True)
    return False


def verify(directory, allow_open=False, *, sources=None):
    directory = Path(directory)
    errors = []
    unverified = []
    spec, mode = selected(directory, sources)
    resolved = None
    try:
        manifest = read_json(directory / "manifest.json")
        resolved = resolve_originals(spec, manifest, errors, unverified) if spec is not None else None
        events = read_chain(directory / "events.jsonl")
        routes = read_chain(directory / "audit_route.jsonl")
        for name, chain in (("events", events), ("routes", routes)):
            previous = "0" * 64
            for i, item in enumerate(chain, 1):
                plain = {k: v for k, v in item.items() if k != "event_hash"}
                if item["seq"] != i or item["prev_hash"] != previous or sha(encoded(plain)) != item["event_hash"]:
                    errors.append(f"HASH_CHAIN:{name}:{i}")
                previous = item["event_hash"]
                if item["run_id"] != manifest["run_id"] or item["audit_unit_id"] != manifest["run_id"] + ":output-1":
                    errors.append("RUN_ID_MISMATCH")
                for ref in item["evidence_refs"]:
                    path = safe_evidence(directory, ref)
                    raw = path.read_bytes()
                    if sha(raw) != ref["sha256"] or len(raw) != ref["size_bytes"]:
                        errors.append(f"EVIDENCE_HASH:{ref['path']}")
        # A closed run cannot acquire an extra provider request or reply after sealing.
        if not allow_open:
            recorded = {ref["path"] for event in events + routes for ref in event["evidence_refs"]}
            for kind in ("request", "response"):
                for artifact in sorted((directory / "evidence" / kind).rglob("*")):
                    rel = artifact.relative_to(directory).as_posix()
                    if artifact.is_file() and rel not in recorded:
                        errors.append("UNRECORDED_PROVIDER_ARTIFACT:" + rel)
        if not events or events[0]["type"] != "RUN_OPENED":
            errors.append("MISSING_RUN_OPENED")
        if not allow_open and (not events or events[-1]["type"] != "RUN_CLOSED"):
            errors.append("MISSING_RUN_CLOSED")
        if sum(e["type"] == "RUN_OPENED" for e in events) != 1:
            errors.append("DUPLICATE_RUN_OPENED")
        commits = {e["event_hash"]: e for e in events if e["type"] == "DECISION_COMMITTED"}
        registered = [r for r in routes if r["type"] == "REGISTERED"]
        event_by_hash = {e["event_hash"]: e for e in events}
        for route in registered:
            commit = commits.get(route.get("commit_hash"))
            if not commit or commit.get("mode") not in START_MODES or commit.get("operation_id") != route["operation_id"] or commit.get("mode") != route["mode"]:
                errors.append("ROUTE_WITHOUT_START_COMMIT")
            if route["operation_id"] == "0-17":
                errors.append("RECURSIVE_AUDIT_REGISTRATION")
            linked = [e for e in events if e["type"] == "ROUTE_REGISTERED" and e.get("route_hash") == route["event_hash"]]
            if len(linked) != 1 or (commit and linked[0]["seq"] <= commit["seq"]):
                errors.append("ROUTE_EVENT_LINK")
            stop = [e for e in events if e["type"] == "OP_STOPPED" and e.get("operation_id") == route["operation_id"]]
            if not stop:
                errors.append("MISSING_STOP")
            handoffs = [e for e in events if e["type"] == "AUDIT_HANDOFF" and e.get("route_hash") == route["event_hash"]]
            if not handoffs or handoffs[0].get("destination") != route["destination"]:
                errors.append("UNDELIVERED_ROUTE")
            elif stop and handoffs[0]["seq"] < stop[-1]["seq"]:
                errors.append("AUDIT_BEFORE_STOP")
            if not allow_open:
                deliveries = [r for r in routes if r["type"] == "DELIVERED" and r.get("registration_hash") == route["event_hash"]]
                closure = [r for r in routes if r["type"] in ("CLOSED", "UNRESOLVED") and r.get("registration_hash") == route["event_hash"]]
                if len(deliveries) != 1 or len(closure) != 1:
                    errors.append("AUDIT_INCOMPLETE")
                elif closure[0]["seq"] <= deliveries[0]["seq"]:
                    errors.append("CLOSURE_BEFORE_DELIVERY")
                elif closure[0]["type"] == "CLOSED" and deliveries[0].get("verdict") not in ("PASS_LIMITED", "VIOLATION"):
                    errors.append("FALSE_AUDIT_CLOSURE")
                pending = [r for r in routes if r["type"] == "STOP_PENDING" and r["operation_id"] == route["operation_id"]]
                if not pending or (deliveries and pending[-1]["seq"] >= deliveries[0]["seq"]):
                    errors.append("STOP_DEBT_NOT_RETAINED")
        for commit in commits.values():
            if commit.get("mode") in START_MODES and not any(r.get("commit_hash") == commit["event_hash"] for r in registered):
                errors.append("START_WITHOUT_ROUTE")
        for e in events:
            if e["type"] == "ROUTE_REGISTERED" and not any(r["event_hash"] == e.get("route_hash") for r in registered):
                errors.append("EVENT_ROUTE_MISSING")
        requests = {e["call_id"]: e for e in events if e["type"] == "PROVIDER_REQUEST_SENT"}
        responses = {e["call_id"]: e for e in events if e["type"] == "PROVIDER_RESPONSE_SAVED"}
        candidate_supplies = [e for e in events if e["type"] == "CANDIDATE_INFO_SUPPLIED"]
        contract = manifest.get("observation_contract")
        opened = [e for e in events if e["type"] == "RUN_OPENED"]
        # Earlier candidate-format runs did not bind the contract to RUN_OPENED.
        # Keep those and genuine legacy records readable; absence alone is not
        # sufficient to classify a record as legacy.
        for opening in opened:
            if opening.get("provider") != manifest["provider"]:
                errors.append("PROVIDER_OPENING_MISMATCH")
            if contract == CONTRACT and opening.get("observation_contract") != CONTRACT:
                errors.append("OBSERVATION_CONTRACT_OPENING_MISMATCH")
            if ("observation_contract" in opening
                    and opening["observation_contract"] != contract):
                errors.append("OBSERVATION_CONTRACT_OPENING_MISMATCH")
        candidate_structure = bool(candidate_supplies) or any(
            e.get("purpose") == "CANDIDATE_IDENTIFICATION" or e.get("section") == SECTION
            or e.get("observation_contract") is not None for e in events)
        candidate_structure |= any(req["stage"] == "observe" and len(req["evidence_refs"]) != 1
                                   for req in requests.values())
        if contract is None and candidate_structure:
            errors.append("OBSERVATION_CONTRACT_MISSING")
        if contract not in (None, CONTRACT, LEGACY_OBSERVATION):
            unverified.append("UNSUPPORTED_OBSERVATION_CONTRACT")
        for supplied in candidate_supplies:
            if "operation_id" in supplied:
                errors.append("CANDIDATE_SUPPLY_OPERATION_ID")
            req = requests.get(supplied.get("call_id"))
            if contract not in (CONTRACT, LEGACY_OBSERVATION) or not req or req["stage"] != "observe":
                errors.append("ORPHAN_CANDIDATE_SUPPLY")
        for retrieved in [e for e in events if e["type"] == "SOURCE_RETRIEVED"]:
            extract = evidence(directory, retrieved["evidence_refs"][0])
            origin = manifest["sources"][extract["source_key"]]
            if extract["path"] != origin["path"] or extract["source_sha256"] != origin["actual_sha256"]:
                errors.append("SOURCE_PROVENANCE_MISMATCH")
            if sha(extract["text"].encode()) != extract["sha256"]:
                errors.append("SOURCE_EXTRACT_HASH")
            if spec is not None:
                check_extract(resolved, extract, retrieved.get("section"), errors)
            else:
                original = Path(origin["path"])
                if not original.is_file():
                    errors.append("SOURCE_ORIGINAL_UNAVAILABLE")
                else:
                    original_bytes = original.read_bytes()
                    if sha(original_bytes) != origin["actual_sha256"]:
                        errors.append("SOURCE_CHANGED")
                    if original_bytes[extract["byte_start"]:extract["byte_end"]] != extract["text"].encode():
                        errors.append("SOURCE_EXTRACT_NOT_ORIGINAL")
        if len(requests) != sum(e["type"] == "PROVIDER_REQUEST_SENT" for e in events):
            errors.append("DUPLICATE_CALL_ID")
        if len(requests) > manifest["max_api_calls"] or manifest.get("api_calls", len(requests)) > manifest["max_api_calls"]:
            errors.append("CALL_LIMIT_EXCEEDED")
        for call_id, req in requests.items():
            payload = evidence(directory, req["evidence_refs"][0])
            user = json.loads(payload["messages"][-1]["content"])
            if user.get("stage") != req["stage"]:
                errors.append("REQUEST_STAGE_MISMATCH")
            if req["stage"] == "observe":
                has_v2_tag = "Observation contract: ROW28_CANDIDATE_V2." in payload["messages"][0]["content"]
                if (contract == CONTRACT and not has_v2_tag) or (contract in (None, LEGACY_OBSERVATION) and has_v2_tag):
                    errors.append("OBSERVATION_REQUEST_CONTRACT_MISMATCH")
                expected_messages = 3 if contract in (CONTRACT, LEGACY_OBSERVATION) else 2
                if len(payload["messages"]) != expected_messages or set(user) != {"stage", "text", "judgment"}:
                    errors.append("STAGE1_SOURCE_OR_ANSWER_LEAK")
                if any("R8　対立・選択・未来拘束" in m["content"] or "===== ROW 28" in m["content"] for m in payload["messages"]):
                    errors.append("STAGE1_SOURCE_OR_ANSWER_LEAK")
                if contract in (CONTRACT, LEGACY_OBSERVATION):
                    parents = [e for e in events if e["type"] == "SOURCE_RETRIEVED"
                               and e.get("section") == "Row28" and e["seq"] < req["seq"]
                               and e.get("purpose") == "CONTROLLER_GATE_REFERENCE"]
                    if len(parents) != 1 or len(req["evidence_refs"]) != 2:
                        errors.append("CANDIDATE_SOURCE_LINK_MISSING")
                        continue
                    expected = candidate_extract(evidence(directory, parents[0]["evidence_refs"][0]))
                    source_ref = req["evidence_refs"][1]
                    actual = evidence(directory, source_ref)
                    retrieved = [e for e in events if e["type"] == "SOURCE_RETRIEVED"
                                 and e.get("section") == SECTION and e["evidence_refs"] == [source_ref]
                                 and e.get("purpose") == "CANDIDATE_IDENTIFICATION" and e["seq"] < req["seq"]]
                    if actual != expected or len(retrieved) != 1:
                        errors.append("CANDIDATE_SOURCE_RANGE_MISMATCH")
                    if (len(payload["messages"]) != 3 or
                            payload["messages"][1] != {"role": "system", "content": expected["text"]}):
                        errors.append("CANDIDATE_INFO_NOT_IN_REQUEST")
                    supplied = [e for e in candidate_supplies if e.get("call_id") == call_id]
                    resp = responses.get(call_id)
                    if resp:
                        # A V2 execution can stop after persisting the response
                        # but before confirming supply/inspecting its JSON. Only
                        # an unconsumed HOLD may omit this confirmation; its
                        # evaluation reachability is checked separately below.
                        unconsumed_stop = (contract == CONTRACT and not supplied
                            and manifest.get('status') == 'HOLD'
                            and not (directory / 'evidence/work/external_gate.json').exists()
                            and not any(e['type'] in ('SIGN_OBSERVED', 'NECESSITY_DECIDED') for e in events)
                            and all(c.get('mode') == 'HOLD' for c in commits.values()))
                        if not unconsumed_stop and (len(supplied) != 1 or not req["seq"] < resp["seq"] < supplied[0]["seq"]
                                or supplied[0]["evidence_refs"] != [source_ref, req["evidence_refs"][0], resp["evidence_refs"][2]]
                                or supplied[0].get("source_section") != SECTION
                                or supplied[0].get("purpose") != "CANDIDATE_IDENTIFICATION"
                                or supplied[0].get("confirmation") != "POST_RESPONSE_REQUEST_CONTENT_CHECK"):
                            errors.append("FALSE_CANDIDATE_SUPPLY")
                        for confirmation in supplied:
                            if not delivery_matches(manifest["provider"], confirmation.get("delivery"),
                                                    evidence(directory, resp["evidence_refs"][2])):
                                errors.append("CANDIDATE_DELIVERY_MISMATCH")
                    elif supplied:
                        errors.append("FALSE_CANDIDATE_SUPPLY")
            else:
                prior_commits = [c for c in commits.values() if c.get("operation_id") == "R8" and c.get("mode") in START_MODES and c["seq"] < req["seq"]]
                prior_routes = [e for e in events if e["type"] == "ROUTE_REGISTERED" and e.get("operation_id") == "R8" and e["seq"] < req["seq"]]
                if not prior_commits or not prior_routes:
                    errors.append("SUPPLY_BEFORE_COMMIT_ROUTE")
                if not any(e["stage"] == "observe" and e["seq"] < req["seq"] for e in responses.values()):
                    errors.append("WORK_WITHOUT_STAGE1_RESPONSE")
            if call_id in responses and responses[call_id]["seq"] < req["seq"]:
                errors.append("RESPONSE_BEFORE_REQUEST")
        if contract in (CONTRACT, LEGACY_OBSERVATION):
            # Only paths that actually consume a parsed observation need a sign
            # and gate chain. Transport/JSON failures may close HOLD without it.
            signs = [e for e in events if e["type"] == "SIGN_OBSERVED"]
            linked_signs = []
            for sign in signs:
                refs = sign["evidence_refs"]
                if len(refs) != 1 or evidence(directory, refs[0]) != sign.get("candidate"):
                    errors.append("OBSERVATION_EVIDENCE_MISMATCH")
                    continue
                matches = []
                for call_id, req in requests.items():
                    if req["stage"] != "observe" or call_id not in responses:
                        continue
                    if "call_id" in sign and sign["call_id"] != call_id:
                        continue
                    resp = responses[call_id]
                    output = json.loads(safe_evidence(directory, resp["evidence_refs"][1]).read_bytes())
                    if (refs[0]["path"] == f"evidence/work/{call_id:02d}-observe.json"
                            and output == sign["candidate"]):
                        matches.append((call_id, resp))
                if len(matches) != 1:
                    errors.append("OBSERVATION_RESPONSE_LINK")
                    continue
                call_id, resp = matches[0]
                supplies = [e for e in candidate_supplies if e.get("call_id") == call_id]
                if len(supplies) != 1 or not resp["seq"] < supplies[0]["seq"] < sign["seq"]:
                    errors.append("CANDIDATE_SUPPLY_AFTER_OBSERVATION")
                linked_signs.append(sign)
            gate_path = "evidence/work/external_gate.json"
            gate_events = [e for e in events if e["type"] in ("NECESSITY_DECIDED", "DECISION_COMMITTED")
                           and any(r["path"] == gate_path for r in e["evidence_refs"])]
            for decision in gate_events:
                gate_refs = [r for r in decision["evidence_refs"] if r["path"] == gate_path]
                parents = [e for e in gate_events if e["type"] == "NECESSITY_DECIDED"
                           and all(r in e["evidence_refs"] for r in gate_refs)
                           and any(s["evidence_refs"][0] in e["evidence_refs"] for s in linked_signs)]
                if len(parents) != 1:
                    errors.append("GATE_OBSERVATION_LINK")
                    continue
                parent = parents[0]
                related = [s for s in linked_signs if s["evidence_refs"][0] in parent["evidence_refs"]]
                if (len(related) != 1 or not related[0]["seq"] < parent["seq"]
                        or decision["type"] == "DECISION_COMMITTED" and not parent["seq"] < decision["seq"]):
                    errors.append("GATE_BEFORE_OBSERVATION")
        gate_file = directory / "evidence/work/external_gate.json"
        gate_value = read_json(gate_file) if gate_file.exists() else None
        contradictions, unsupported = check_gate_contract(
            manifest, events, gate_value, [e["candidate"] for e in events if e["type"] == "SIGN_OBSERVED"],
            read_json(directory / 'evidence/input/case.json'),
            [(req, evidence(directory, req['evidence_refs'][0])) for req in requests.values()],
            lambda ref: safe_evidence(directory, ref).read_bytes())
        errors.extend(contradictions)
        unverified.extend(unsupported)
        for response in responses.values():
            refs = response["evidence_refs"]
            raw = evidence(directory, refs[0])
            if manifest["provider"] == "mock":
                expected_text = raw.get("text", "")
            else:
                try:
                    expected_text = raw["choices"][0]["message"]["content"] or ""
                except (KeyError, IndexError, TypeError):
                    expected_text = ""
            if not isinstance(expected_text, str):
                expected_text = ""
            if safe_evidence(directory, refs[1]).read_bytes() != expected_text.encode():
                errors.append("TEXT_NOT_RAW_PROVIDER_OUTPUT")
        for e in [x for x in events if x["type"] == "SOURCE_SUPPLIED"]:
            call_id = e["call_id"]
            req = requests.get(call_id)
            resp = responses.get(call_id)
            extract = evidence(directory, e["evidence_refs"][0])
            if not req or not resp or req["stage"] != "work" or not req["seq"] < resp["seq"] < e["seq"]:
                errors.append("FALSE_SOURCE_SUPPLIED")
                continue
            if e["evidence_refs"][1] != req["evidence_refs"][0]:
                errors.append("SUPPLIED_REQUEST_REF_MISMATCH")
            if len(e["evidence_refs"]) != 3 or e["evidence_refs"][2] != resp["evidence_refs"][2]:
                errors.append("SUPPLIED_RECEIPT_REF_MISMATCH")
            if not delivery_matches(manifest["provider"], e.get("delivery"),
                                    evidence(directory, resp["evidence_refs"][2])):
                errors.append("SOURCE_DELIVERY_MISMATCH")
            payload = evidence(directory, req["evidence_refs"][0])
            if not any(m["content"] == extract["text"] for m in payload["messages"]):
                errors.append("FALSE_SOURCE_SUPPLIED")
            if sha(extract["text"].encode()) != extract["sha256"]:
                errors.append("SOURCE_EXTRACT_HASH")
            if extract["source_sha256"] != manifest["sources"]["protocol"]["actual_sha256"]:
                errors.append("SOURCE_PROVENANCE_MISMATCH")
            if spec is not None:
                if e.get("source_section") != "R8" or extract["source_key"] != "protocol":
                    errors.append("SUPPLIED_SOURCE_SECTION_MISMATCH")
                check_extract(resolved, extract, e.get("source_section"), errors)
            else:
                original = Path(extract["path"])
                if original.exists() and original.read_bytes()[extract["byte_start"]:extract["byte_end"]] != extract["text"].encode():
                    errors.append("SOURCE_EXTRACT_NOT_ORIGINAL")
        for work in [e for e in events if e["type"] == "WORK_ARTIFACT_SAVED"]:
            if not any(e["type"] == "SOURCE_SUPPLIED" and e["call_id"] == work["call_id"] and e["seq"] < work["seq"] for e in events):
                errors.append("WORK_WITHOUT_SOURCE")
            if evidence(directory, work["evidence_refs"][0]) != json.loads(safe_evidence(directory, work["evidence_refs"][1]).read_bytes()):
                errors.append("WORK_NOT_PROVIDER_OUTPUT")
        if manifest["provider"] == "openai" and requests and not manifest["source_identity_verified"]:
            errors.append("REAL_API_WITH_UNVERIFIED_SOURCE")
        for e in events:
            if e["type"] == "RUN_CLOSED":
                if evidence(directory, e["evidence_refs"][0]) != manifest:
                    errors.append("MANIFEST_CHANGED")
                head = routes[-1]["event_hash"] if routes else "0" * 64
                if e.get("route_head") != head:
                    errors.append("ROUTE_HEAD_MISMATCH")
        if not allow_open and not any(e["type"] == "AUDIT_RESULT" for e in events):
            errors.append("MISSING_AUDIT_RESULT")
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        errors.append("MALFORMED_EVIDENCE:" + type(exc).__name__)
    source_record = {} if resolved is None else {"relocated_originals": resolved.resolution}
    return {**source_record, "source_resolution": mode, "status": "PASS" if not errors and not unverified else "FAIL",
            "errors": sorted(set(errors + unverified)), "contradictions": sorted(set(errors)),
            "unverified_reasons": sorted(set(unverified)),
            "failure_kind": "CONFIRMED_CONTRADICTION" if errors else "UNVERIFIABLE" if unverified else None,
            "scope": "保存証拠の連鎖・順序・供給・配送の整合性。第三者署名ではなく、完全な再署名改ざんを防ぐものではない。"}


def audit(directory, allow_open=False, *, sources=None):
    integrity = verify(directory, allow_open, sources=sources)
    replay = {"status": "NOT_EVALUATED", "scope": "NONE", "reason_code": "REPLAY_NOT_REQUESTED"}
    if integrity["status"] != "PASS":
        return {"verdict": "UNCONFIRMED", "integrity": integrity, "historical_replay": replay,
                "normative_assessment": {"status": "UNCONFIRMED", "reason_code": "INTEGRITY_NOT_VERIFIED"},
                "operation_results": {}, "no_start_checked": False, "axes": {},
                "findings": [{"verdict": "UNCONFIRMED", "norm": "証拠完全性",
                              "reason_ja": "構造矛盾と未対応形式をintegrityで区別。必要性の規範違反へ転換しない。"}],
                "normative_conformance": "UNCONFIRMED", "scope": "証拠を検証できず規範監査未確認。"}
    directory = Path(directory)
    manifest = read_json(directory / "manifest.json")
    events = read_chain(directory / "events.jsonl")
    routes = read_chain(directory / "audit_route.jsonl")
    case = read_json(directory / "evidence/input/case.json")
    observed = []
    for e in events:
        if e["type"] == "PROVIDER_RESPONSE_SAVED" and e.get("stage") == "observe":
            try:
                observed.append(json.loads(safe_evidence(directory, e["evidence_refs"][1]).read_bytes()))
            except (ValueError, TypeError):
                pass
    necessity = assess(case, events, observed)
    if not manifest["source_identity_verified"]:
        necessity.update(verdict="UNCONFIRMED", reason_code="SOURCE_IDENTITY_UNCONFIRMED")
    works = [e for e in events if e["type"] == "WORK_ARTIFACT_SAVED"]
    registered = [r for r in routes if r["type"] == "REGISTERED"]
    operation_results, findings = {}, [{"verdict": necessity["verdict"], "norm": "0-13 / Row28 field4 / 0-17",
                                       "reason_ja": necessity["reason_code"], "evidence": necessity}]
    for op in sorted({r["operation_id"] for r in registered}):
        if op == "R8":
            checked = [validate_work(case, evidence(directory, e["evidence_refs"][0])) for e in works]
            verdict, reason = next((x for x in checked if x[0] == "VIOLATION"),
                                   next((x for x in checked if x[0] != "PASS_LIMITED"),
                                        checked[-1] if checked else ("UNOBSERVABLE", "識別成果なし。")))
        else:
            verdict, reason = "UNCONFIRMED", "初期独立validator対象外。"
        operation_results[op] = verdict
        findings.append({"operation_id": op, "verdict": verdict, "reason_ja": reason, "norm": op + " 固有監査"})
    verdicts = [f["verdict"] for f in findings]
    verdict = ("VIOLATION" if "VIOLATION" in verdicts else "UNCONFIRMED" if
               manifest["status"] == "HOLD" or any(v != "PASS_LIMITED" for v in verdicts) else "PASS_LIMITED")
    committed = [e for e in events if e["type"] == "DECISION_COMMITTED" and e.get("mode") in START_MODES]
    supplies = [e for e in events if e["type"] == "SOURCE_SUPPLIED"]
    no_start = any(e["type"] == "DECISION_COMMITTED" and e.get("operation_id") == 'R8'
                   and e.get("mode") == "NO_START" for e in events)
    return {"verdict": verdict, "integrity": integrity, "historical_replay": replay,
            "normative_assessment": {"status": verdict, "necessity": necessity, "r8_work": operation_results,
                                     "scope": "初期限定validator。起動肯定・一般停止/移行条件は未確認。"},
            "findings": findings, "operation_results": operation_results,
            "no_start_checked": no_start and not committed and not supplies and not registered and not necessity["early_work_observed"],
            "axes": {"controller_start": {"observed": bool(committed)},
                     "source_supplied": {"observed": bool(supplies)},
                     "observable_work": {"observed": bool(works) and all(observable_quote_pair(case, evidence(directory, e["evidence_refs"][0])) for e in works),
                                         "scope": "保存成果物上の接地したS/L引用対。対象関係の正しさ・起動必要性は別監査。"},
                     "normative_audit": {"verdict": verdict}},
            "normative_conformance": "LIMITED_SLICE_ONLY" if manifest["source_identity_verified"] else "UNCONFIRMED",
            "scope": "integrity・historical_replay・normative_assessmentは独立。共有ゲートreplayは規範適合性を証明しない。肯定validator・一般自由文・内部推論は未確認。"}


def report(directory):
    directory = Path(directory)
    manifest = read_json(directory / "manifest.json")
    result = audit(directory)
    write_json(directory / "audit.json", result)
    integrity = result["integrity"]
    events = read_chain(directory / "events.jsonl")
    case = read_json(directory / "evidence/input/case.json")
    lines = ["# 日本語検品レポート", "", f"実行ID: `{manifest['run_id']}`", "",
             f"判定: **{result['verdict']}** ／ 実行状態: **{manifest['status']}** ／ 整合性: **{integrity['status']}**", "",
             f"プロバイダ: `{manifest['provider']}` ／ 実API: **{manifest['real_provider_status']}**",
             f"呼出回数: {manifest['api_calls']} / {manifest['max_api_calls']}、1回のタイムアウト: {manifest['timeout_seconds']}秒。",
             ("mockは配線・ログ検証であり、実LLMの読解能力や規範準拠の証明ではありません。"
              if manifest["provider"] == "mock" else
              "実プロバイダの通信・供給記録、候補提案の観測結果、規範適合性はそれぞれ別に評価します。"), "",
             f"必要な判断J: {case['judgment']}", f"起動判断: `{manifest.get('decision', 'HOLD')}`", "",
             "## 観察・起動・供給・識別作業", ""]
    lines += ["三軸: integrity=" + integrity["status"] + " / historical_replay=" + result["historical_replay"]["status"] + " / normative_assessment=" + result["normative_assessment"]["status"], ""]
    signs = [e for e in events if e["type"] == "SIGN_OBSERVED"]
    for e in signs:
        lines.append("- 観察徴候: " + " / ".join(e["candidate"].get("observations", [])))
    commits = [e for e in events if e["type"] == "DECISION_COMMITTED"]
    for e in commits:
        lines.append(f"- 外部commit: {e.get('operation_id')} / {e.get('mode')}（event seq {e['seq']}）。")
    common_commits = sum(e.get("operation_id") == "0-13" for e in commits)
    common_routes = sum(r["type"] == "REGISTERED" and r.get("operation_id") == "0-13"
                        for r in read_chain(directory / "audit_route.jsonl"))
    lines.append(f"- 0-13: 外部参照と実行を分離。操作commit {common_commits}件 / 監査登録 {common_routes}件。")
    if result["no_start_checked"]:
        lines.append("- **非起動確認: 通常events.jsonlにNO_STARTあり。R8原文供給0件・起動0件・0-17へのR8登録0件。**")
    for key, axis in result["axes"].items():
        lines.append(f"- 独立軸 `{key}`: " + str(axis.get("observed", axis.get("verdict"))))
    for e in events:
        if e["type"] == "SOURCE_RETRIEVED" and e.get("purpose") == "CONTROLLER_GATE_REFERENCE":
            lines.append(f"- 外部参照: {e['section']}。Controller用でありSOURCE_SUPPLIEDではありません。")
        elif e["type"] == "SOURCE_RETRIEVED" and e.get("purpose") == "CANDIDATE_IDENTIFICATION":
            lines.append("- 候補検知情報のローカル取得。取得だけでは送信内容への包含を証明しません。")
        elif e["type"] == "CANDIDATE_INFO_SUPPLIED":
            info = evidence(directory, e["evidence_refs"][0])
            lines.append(f"- 候補検知情報: Row28 field 1・2（no-fire/nonownerを含む）、原本行{info['line_start']}–{info['line_end']}、"
                         f"byte [{info['byte_start']}, {info['byte_end']})、SHA256 `{info['sha256']}`。")
            receipt = evidence(directory, e["evidence_refs"][2])
            valid_delivery = integrity["status"] == "PASS" and delivery_matches(manifest["provider"], e.get("delivery"), receipt)
            if not valid_delivery:
                lines.append("- 候補情報の供給確認・供給経路は整合性未確認。記録されたdeliveryだけでは供給成立を認めません。")
            elif manifest["provider"] == "mock":
                lines.append("- 応答保存後に観察リクエストへの原文包含を確認（MOCK_ONLY）。R8固有本文のSOURCE_SUPPLIED・STARTではありません。")
                lines.append("- mockは情報供給・外部制御の構造検証のみ。実LLMによる候補特定能力は未確認です。")
            else:
                lines.append("- HTTP応答の記録と観察リクエストへの原文包含を確認。R8固有本文のSOURCE_SUPPLIED・STARTではありません。")
                if receipt.get("receipt", {}).get("synthetic_offline"):
                    lines.append("- このHTTP形式の記録はオフライン合成証拠です。実通信・実LLMの応答を証明しません。")
                lines.append("- HTTP_RESPONSE_RECORDEDだけでは情報理解・候補特定能力を断定できません。候補提案はSIGN_OBSERVEDの保存出力、規範適合性は独立監査結果を参照してください。")
            for sign in signs:
                if sign.get("call_id", e["call_id"]) == e["call_id"]:
                    lines.append(f"- 保存出力上の候補提案: {sign['candidate'].get('proposed_operation', '未確認')} / {sign['candidate'].get('proposed_decision', '未確認')}。提案の観測であり能力認定ではありません。")
            for ref in e["evidence_refs"]:
                lines.append(f"- 候補情報の供給証拠: [{ref['path']}]({ref['path']}) / SHA256 `{ref['sha256']}`。")
        elif e["type"] == "SOURCE_SUPPLIED":
            lines.append("- SOURCE_SUPPLIEDは応答保存後の送信済みリクエスト内容の事後確認イベントです。")
            for ref in e["evidence_refs"][:2]:
                lines.append(f"- 実供給証拠: [{ref['path']}]({ref['path']}) / SHA256 `{ref['sha256']}`。")
        elif e["type"] == "WORK_ARTIFACT_SAVED":
            work = evidence(directory, e["evidence_refs"][0])
            lines.append(f"- work: S={work.get('S', '未確認')} → L={work.get('L', '未確認')} / {work.get('relation', '未確認')}。")
        elif e["type"] in ("OP_STOPPED", "AUDIT_HANDOFF"):
            lines.append(f"- {e['type']}: {e.get('operation_id')} / {e.get('reason_ja', e.get('destination'))}。")
    lines += ["", "## 監査結果と未確認範囲", ""]
    lines.append("- manifest.statusは実行状態です。COMPLETED_LIMITEDは成果物の規範適合を意味せず、R8固有判定はaudit.jsonのoperation_results／findingsを参照します。")
    for finding in result["findings"]:
        lines.append(f"- {finding['verdict']}: {finding['reason_ja']}（規範: {finding.get('norm')}）。")
    if manifest.get("hold_reason"):
        lines.append(f"- 保留理由: `{manifest['hold_reason']}`。")
    if integrity["errors"]:
        lines.append("- 整合性違反: " + ", ".join(integrity["errors"]))
    lines += [f"- 規範準拠性: **{result['normative_conformance']}**。", f"- {result['scope']}",
              "- STOPしても監査配送が終わるまでroute debtを保持。未確認・観測不能はUNRESOLVEDとして残します。",
              "- Public Effect Benchmark: R2結果・rubric・history・validityはHOLD固定、R3/Public primaryはNO_START。", "",
              "## 規範原本の同一性", "", f"Git commit: `{manifest['git_commit']}`", ""]
    for key, source in manifest["sources"].items():
        lines += [f"- {key}: `{source.get('path')}`", f"  - 実測: `{source.get('actual_sha256')}`",
                  f"  - 期待: `{source.get('expected_sha256')}`",
                  f"  - 照合: **{source['status']}**（MATCH以外は照合未完了／不一致）。",
                  f"  - Git blob参考値: `{source.get('git_blob_sha256')}`。作業ファイルの照合を代替しません。"]
    lines += ["", f"実行後の原本ハッシュ不変: {manifest['sources_unchanged']}", "",
              "証拠はevidence/、通常ログはevents.jsonl、正規監査ルートはaudit_route.jsonlを参照してください。", ""]
    (directory / "report_ja.md").write_text("\n".join(lines), encoding="utf-8")
    return directory / "report_ja.md"
