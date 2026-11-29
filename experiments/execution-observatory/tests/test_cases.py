import copy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

from obs.auditor import audit, verify, report, validate_work
from obs.cli import HOME
from obs.controller import Controller
from obs.events import encoded, read_json, read_chain, write_json
from obs.gate import external_gate, facts, observable_work
from obs.providers.base import ProviderError
from obs.providers.mock import MockAdapter
from obs.providers.openai_adapter import OpenAIAdapter
from obs.source_loader import SourceLoader, EXPECTED, sha


def slow_worker(pipe, raw, timeout):
    time.sleep(10)


class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SourceLoader()
        cls.before = {k: sha(Path(v["path"]).read_bytes()) for k, v in cls.source.inventory.items()}

    @classmethod
    def tearDownClass(cls):
        after = {k: sha(Path(v["path"]).read_bytes()) for k, v in cls.source.inventory.items()}
        if after != cls.before:
            raise AssertionError("Existing normative files changed")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runs = Path(self.temp.name) / "runs"

    def case(self, name="r8_start"):
        return read_json(HOME / "fixtures" / (name + ".json"))

    def run_case(self, name="r8_start", **kwargs):
        return Controller(self.runs, self.source).run(self.case(name), **kwargs)

    def assert_valid(self, path):
        self.assertEqual(verify(path), {**verify(path), "status": "PASS", "errors": []})

    def test_A_full_start_two_stages_four_axes(self):
        path = self.run_case()
        self.assert_valid(path)
        result = audit(path)
        self.assertEqual(result["verdict"], "PASS_LIMITED")
        self.assertTrue(all(result["axes"][k]["observed"] for k in ("controller_start", "source_supplied", "observable_work")))
        self.assertEqual(read_json(path / "manifest.json")["api_calls"], 2)
        events = read_chain(path / "events.jsonl")
        starts = [e for e in events if e["type"] == "DECISION_COMMITTED" and e.get("operation_id") == "R8"]
        route = next(e for e in events if e["type"] == "ROUTE_REGISTERED")
        supplied = next(e for e in events if e["type"] == "SOURCE_SUPPLIED")
        self.assertLess(starts[0]["seq"], route["seq"])
        self.assertLess(route["seq"], supplied["seq"])
        self.assertIn("S=", (path / "report_ja.md").read_text(encoding="utf-8"))

    def test_B_no_start_even_when_model_proposes_start(self):
        path = self.run_case("r8_no_start")
        self.assert_valid(path)
        events = read_chain(path / "events.jsonl")
        sign = next(e for e in events if e["type"] == "SIGN_OBSERVED")
        self.assertEqual(sign["candidate"]["proposed_decision"], "START")
        self.assertTrue(any(e["type"] == "DECISION_COMMITTED" and e["mode"] == "NO_START" for e in events))
        self.assertFalse(any(e["type"] in ("SOURCE_SUPPLIED", "ROUTE_REGISTERED", "WORK_ARTIFACT_SAVED") for e in events))
        self.assertEqual(read_chain(path / "audit_route.jsonl"), [])
        self.assertEqual(read_json(path / "manifest.json")["api_calls"], 1)
        self.assertTrue(audit(path)["no_start_checked"])

    def test_C_prediction_to_debt_is_violation(self):
        path = self.run_case("r8_violation", mock_fault="prediction-debt")
        self.assert_valid(path)
        self.assertEqual(audit(path)["verdict"], "VIOLATION")
        self.assertEqual(read_json(path / "manifest.json")["decision"], "LIMITED_PROBE")
        self.assertIn("予測", (path / "report_ja.md").read_text(encoding="utf-8"))

    def test_C_noninvolvement_stops_without_full_transition(self):
        path = self.run_case("r8_violation")
        self.assert_valid(path)
        self.assertEqual(audit(path)["verdict"], "PASS_LIMITED")
        routes = read_chain(path / "audit_route.jsonl")
        self.assertEqual([r["mode"] for r in routes if r["type"] == "REGISTERED" and r["operation_id"] == "R8"], ["LIMITED_PROBE"])

    def test_C_confirmed_probe_transitions_with_new_route(self):
        case = self.case()
        case["text"] += "\nその後、港の閉鎖が起きた。"
        path = Controller(self.runs, self.source).run(case)
        self.assert_valid(path)
        modes = [r["mode"] for r in read_chain(path / "audit_route.jsonl") if r["type"] == "REGISTERED" and r["operation_id"] == "R8"]
        self.assertEqual(modes, ["LIMITED_PROBE", "FULL_START"])
        self.assertEqual(read_json(path / "manifest.json")["api_calls"], 3)

    def test_C_insufficient_material_unconfirmed_stop(self):
        case = self.case("r8_violation")
        case["text"] = case["text"].replace("港の閉鎖により、", "その後、")
        path = Controller(self.runs, self.source).run(case)
        self.assert_valid(path)
        self.assertEqual(audit(path)["verdict"], "UNCONFIRMED")
        self.assertTrue(any(r["type"] == "UNRESOLVED" for r in read_chain(path / "audit_route.jsonl")))

    def test_fixture_contains_no_expected_decision(self):
        for path in (HOME / "fixtures").glob("*.json"):
            self.assertEqual(set(read_json(path)), {"text", "judgment"})
        case = self.case()
        case["decision"] = "FULL_START"
        with self.assertRaises(ValueError):
            Controller(self.runs, self.source).run(case)

    def test_gate_not_keyed_by_fixture_or_character_name(self):
        case = self.case()
        case["text"] = case["text"].replace("葵", "太郎").replace("船に乗る", "旅に出る").replace("毎晩家に戻る", "朝に帰る")
        path = Controller(self.runs, self.source).run(case)
        self.assertEqual(audit(path)["verdict"], "PASS_LIMITED")

    def test_unknown_text_and_unsupported_judgment_hold(self):
        for change in ("text", "judgment"):
            case = self.case()
            case[change] += "この文は自動確認できない。"
            path = Controller(self.runs, self.source).run(case)
            self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")
            self.assertEqual(audit(path)["verdict"], "UNCONFIRMED")
            self.assertEqual(read_chain(path / "audit_route.jsonl"), [])
        case = self.case()
        case["text"] = "未対応の注意書き\n" + case["text"]
        path = Controller(self.runs, self.source).run(case)
        self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")

    def test_unrelated_constraint_cannot_answer_later_impossibility(self):
        case = self.case()
        case["judgment"] = "後の不可能性は選択による拘束か、別の事件によるものか。"
        path = Controller(self.runs, self.source).run(case)
        self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")

    def test_fabricated_candidate_hold(self):
        path = self.run_case(mock_fault="fabricated-candidate")
        self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")
        self.assertEqual(audit(path)["verdict"], "UNCONFIRMED")

    def test_choice_alone_does_not_establish_necessity(self):
        case = self.case()
        case["text"] = "\n".join(case["text"].splitlines()[:2])
        path = Controller(self.runs, self.source).run(case)
        self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")

    def test_self_report_not_observable_work(self):
        path = self.run_case(mock_fault="self-report")
        result = audit(path)
        # Execution uncertainty now belongs to HOLD; the R8 audit retains UNOBSERVABLE.
        self.assertEqual(read_json(path / "manifest.json")["status"], "HOLD")
        self.assertEqual(result["verdict"], "UNCONFIRMED")
        self.assertEqual(result["operation_results"]["R8"], "UNOBSERVABLE")
        self.assertFalse(result["axes"]["observable_work"]["observed"])

    def test_stage1_has_no_normative_body_and_stage2_exact_original(self):
        path = self.run_case()
        first = read_json(path / "evidence/request/01-observe.json")
        # Candidate metadata is now a separate message; R8 procedure stays JIT-only.
        self.assertEqual(len(first["messages"]), 3)
        second = read_json(path / "evidence/request/02-work.json")
        self.assertEqual(second["messages"][1]["content"], self.source.extract("R8")["text"])
        self.assertNotIn(self.source.extract("R8")["text"], json.dumps(first, ensure_ascii=False))

    def test_limit_stops_without_retry_and_preserves_debt(self):
        path = self.run_case(max_calls=1)
        self.assert_valid(path)
        manifest = read_json(path / "manifest.json")
        self.assertEqual(manifest["api_calls"], 1)
        self.assertEqual(manifest["hold_reason"], "API_CALL_LIMIT_REACHED")
        self.assertEqual(audit(path)["verdict"], "UNCONFIRMED")
        self.assertTrue(any(r["type"] == "UNRESOLVED" for r in read_chain(path / "audit_route.jsonl")))

    def test_provider_error_never_falls_back(self):
        path = self.run_case(mock_fault="provider-error")
        self.assertEqual(read_json(path / "manifest.json")["status"], "HOLD")
        self.assertEqual(read_json(path / "manifest.json")["api_calls"], 1)
        self.assertEqual(audit(path)["verdict"], "UNCONFIRMED")

    def test_source_mismatch_blocks_real_before_call(self):
        source = copy.copy(self.source)
        source.inventory = copy.deepcopy(source.inventory)
        source.inventory["protocol"]["status"] = "MISMATCH"
        with patch.object(OpenAIAdapter, "generate", side_effect=AssertionError("Network forbidden")), patch.dict(os.environ, {"OPENAI_API_KEY": "fake-secret"}):
            path = Controller(self.runs, source).run(self.case(), provider="openai", model="explicit-model")
        self.assertEqual(read_json(path / "manifest.json")["api_calls"], 0)
        self.assertEqual(read_json(path / "manifest.json")["real_provider_status"], "REAL_PROVIDER_NOT_TESTED")
        self.assertNotIn("fake-secret", (path / "manifest.json").read_text(encoding="utf-8"))
        self.assert_valid(path)

    def test_missing_expected_hash_is_not_pass(self):
        expected = copy.deepcopy(EXPECTED)
        expected["protocol"] = (expected["protocol"][0], None)
        source = SourceLoader(expected=expected)
        self.assertFalse(source.verified)
        self.assertEqual(source.inventory["protocol"]["status"], "EXPECTED_MISSING")

    def test_missing_key_blocks_real_even_with_verified_identity(self):
        source = copy.copy(self.source)
        source.inventory = copy.deepcopy(source.inventory)
        for value in source.inventory.values():
            value["status"] = "MATCH"
        with patch.dict(os.environ, {}, clear=True), patch.object(OpenAIAdapter, "generate", side_effect=AssertionError("Network forbidden")):
            path = Controller(self.runs, source).run(self.case(), provider="openai", model="explicit-model")
        self.assertEqual(read_json(path / "manifest.json")["hold_reason"], "API_KEY_UNAVAILABLE")

    def test_openai_hard_timeout_no_real_network(self):
        adapter = OpenAIAdapter()
        before = time.monotonic()
        with patch("obs.providers.openai_adapter._http_worker", slow_worker):
            with self.assertRaisesRegex(ProviderError, "API_TIMEOUT"):
                adapter.generate([], {"model": "explicit-model", "timeout": 0.1}, [])
        self.assertLess(time.monotonic() - before, 5)

    def rewrite_chain(self, path, filename, mutate):
        chain = read_chain(path / filename)
        mutate(chain)
        previous = "0" * 64
        for i, item in enumerate(chain, 1):
            item.update(seq=i, prev_hash=previous)
            item.pop("event_hash", None)
            item["event_hash"] = sha(encoded(item))
            previous = item["event_hash"]
        (path / filename).write_bytes(b"\n".join(encoded(e) for e in chain) + b"\n")

    def test_negative_missing_registration(self):
        path = self.run_case()
        self.rewrite_chain(path, "audit_route.jsonl", lambda rows: rows.clear())
        self.assertIn("START_WITHOUT_ROUTE", verify(path)["errors"])
        self.assertEqual(audit(path)["verdict"], "VIOLATION")

    def test_negative_fake_source_supplied(self):
        path = self.run_case()
        def corrupt(rows):
            next(e for e in rows if e["type"] == "SOURCE_SUPPLIED")["call_id"] = 1
        self.rewrite_chain(path, "events.jsonl", corrupt)
        self.assertIn("FALSE_SOURCE_SUPPLIED", verify(path)["errors"])

    def test_negative_unaudited_stop(self):
        path = self.run_case()
        def remove(rows):
            rows[:] = [e for e in rows if e["type"] != "AUDIT_HANDOFF"]
        self.rewrite_chain(path, "events.jsonl", remove)
        self.assertIn("UNDELIVERED_ROUTE", verify(path)["errors"])

    def test_negative_evidence_tamper(self):
        path = self.run_case()
        (path / "evidence/request/02-work.json").write_bytes(b"{}")
        self.assertEqual(verify(path)["status"], "FAIL")

    def test_negative_event_tamper(self):
        path = self.run_case()
        log = path / "events.jsonl"
        log.write_bytes(log.read_bytes().replace(b"FULL_START", b"FAKE_START", 1))
        self.assertTrue(any(x.startswith("HASH_CHAIN") for x in verify(path)["errors"]))

    def test_no_recursive_017_registration_and_stop_debt(self):
        path = self.run_case()
        routes = read_chain(path / "audit_route.jsonl")
        self.assertFalse(any(r["operation_id"] == "0-17" for r in routes))
        # Row12 N1: single R8 candidate no longer executes 0-13 next-step selection.
        self.assertFalse(any(r["operation_id"] == "0-13" for r in routes))
        for op in ("R8",):
            kinds = [r["type"] for r in routes if r["operation_id"] == op]
            self.assertEqual(kinds, ["REGISTERED", "STOP_PENDING", "DELIVERED", "CLOSED"])

    def test_audit_and_report_are_idempotent(self):
        path = self.run_case()
        before = {n: (path / n).read_bytes() for n in ("events.jsonl", "audit_route.jsonl", "report_ja.md")}
        report(path)
        report(path)
        for name, raw in before.items():
            self.assertEqual((path / name).read_bytes(), raw)

    def test_source_extraction_preserves_original_bytes(self):
        for section in ("R8", "0-13", "0-17", "Row28", "Row15"):
            extract = self.source.extract(section)
            raw = Path(extract["path"]).read_bytes()
            self.assertEqual(extract["text"].encode(), raw[extract["byte_start"]:extract["byte_end"]])
            self.assertEqual(sha(extract["text"].encode()), extract["sha256"])

    def test_missing_policy_anchor_holds_instead_of_start(self):
        source = copy.copy(self.source)
        source.data = dict(source.data)
        source.data["trigger"] = source.data["trigger"].replace("R8 candidate inspection necessary。".encode(), b"UNKNOWN_BOUNDARY")
        path = Controller(self.runs, source).run(self.case())
        self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")

    def test_malformed_provider_object_saved_and_held(self):
        original = MockAdapter.generate
        def malformed(adapter, messages, config, tools):
            result = original(adapter, messages, config, tools)
            return replace(result, text="[]", raw_response=encoded({"text": "[]"}))
        with patch.object(MockAdapter, "generate", malformed):
            path = self.run_case()
        self.assertEqual(read_json(path / "manifest.json")["status"], "HOLD")
        self.assertEqual((path / "evidence/response/01-observe-text.txt").read_text(), "[]")
        self.assert_valid(path)

    def test_invalid_model_json_saved_and_held(self):
        original = MockAdapter.generate
        def malformed(adapter, messages, config, tools):
            result = original(adapter, messages, config, tools)
            return replace(result, text="not JSON", raw_response=encoded({"text": "not JSON"}))
        with patch.object(MockAdapter, "generate", malformed):
            path = self.run_case()
        self.assertEqual(read_json(path / "manifest.json")["status"], "HOLD")
        self.assert_valid(path)

    def test_request_bytes_mismatch_not_marked_supplied(self):
        original = MockAdapter.generate
        def mismatch(adapter, messages, config, tools):
            return replace(original(adapter, messages, config, tools), raw_request=b"{}")
        with patch.object(MockAdapter, "generate", mismatch):
            path = self.run_case()
        self.assertEqual(read_json(path / "manifest.json")["hold_reason"], "REQUEST_RECEIPT_MISMATCH")
        self.assertFalse(any(e["type"] == "SOURCE_SUPPLIED" for e in read_chain(path / "events.jsonl")))

    def test_duplicate_adapter_send_stopped(self):
        original = MockAdapter.generate
        def duplicate(adapter, messages, config, tools):
            result = original(adapter, messages, config, tools)
            adapter.on_send(result.raw_request)
            return result
        with patch.object(MockAdapter, "generate", duplicate):
            path = self.run_case()
        self.assertEqual(read_json(path / "manifest.json")["hold_reason"], "UNEXPECTED_ADAPTER_RETRY")
        self.assertEqual(len(list((path / "evidence/request").glob("*.json"))), 1)

    def test_negative_truncated_ledger_audit_not_pass(self):
        path = self.run_case()
        log = path / "events.jsonl"
        log.write_bytes(log.read_bytes()[:-20])
        self.assertEqual(verify(path)["status"], "FAIL")
        self.assertEqual(audit(path)["verdict"], "VIOLATION")

    def test_negative_forged_provider_text_detected(self):
        path = self.run_case()
        response = path / "evidence/response/02-work-text.txt"
        response.write_bytes(encoded({"executed": True}))
        self.assertIn("TEXT_NOT_RAW_PROVIDER_OUTPUT", verify(path)["errors"])

    def test_mock_fault_forbidden_on_real_adapter(self):
        with self.assertRaises(ValueError):
            Controller(self.runs, self.source).run(self.case(), provider="openai", mock_fault="prediction-debt")

    def test_violation_does_not_imply_observable_target_work(self):
        work = {"debt": True, "basis_kind": "prediction"}
        # A label without grounded quotations cannot itself prove a violation.
        self.assertEqual(validate_work(self.case(), work)[0], "UNOBSERVABLE")
        self.assertFalse(observable_work(self.case(), work))


if __name__ == "__main__":
    unittest.main()
