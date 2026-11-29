"""Audit independence uses fresh legitimate runs, not edited saved evidence.

Only tests explicitly named tamper_* alter persisted records. Model variations
are produced at the mock adapter return boundary before normal evidence saving.
"""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from obs.auditor import audit, verify, validate_work
from obs.cli import HOME
from obs.controller import Controller
from obs.events import encoded, read_json, read_chain
from obs.gate import facts
from obs.providers.mock import MockAdapter
from obs.source_loader import SourceLoader


class TransformMock(MockAdapter):
    def __init__(self, observe=None, work=None):
        super().__init__()
        self.transforms = {"observe": observe, "work": work}

    def generate(self, messages, model_config, tool_policy):
        result = super().generate(messages, model_config, tool_policy)
        stage = json.loads(messages[-1]["content"])["stage"]
        transform = self.transforms[stage]
        output = json.loads(result.text)
        if transform:
            transform(output)
        text = encoded(output).decode()
        return replace(result, text=text, raw_response=encoded({"text": text, "model": result.model_actual}))


class AlternateStopController(Controller):
    def stop(self, op, reason, refs=()):
        # Different presentation at the normal append boundary; never rewrite a log.
        super().stop(op, "限定検査の対象引用の確認を終え、今回の実行を停止します。", refs)


class AuditFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SourceLoader()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runs = Path(self.temp.name) / "runs"

    def case(self, name="r8_violation"):
        return read_json(HOME / "fixtures" / (name + ".json"))

    def run_case(self, case=None, adapter=None, controller=Controller, **kwargs):
        return controller(self.runs, self.source).run(case or self.case(), adapter=adapter, **kwargs)

    def valid_r8(self, path):
        self.assertEqual(verify(path)["status"], "PASS", verify(path))
        result = audit(path)
        finding = next(f for f in result["findings"] if f.get("operation_id") == "R8")
        self.assertEqual(result["operation_results"]["R8"], finding["verdict"])
        return result, finding

    def stop_reason(self, path):
        return next(e["reason_ja"] for e in read_chain(path / "events.jsonl") if e["type"] == "OP_STOPPED" and e["operation_id"] == "R8")

    def work(self, path):
        return read_json(path / "evidence/work/02-work.json")

    def test_01_no_excess_013_start_A_C(self):
        for fixture in ("r8_start", "r8_violation"):
            with self.subTest(fixture=fixture):
                path = self.run_case(self.case(fixture))
                events = read_chain(path / "events.jsonl")
                self.assertEqual(verify(path)["status"], "PASS")
                self.assertTrue(any(e["type"] == "SOURCE_RETRIEVED" and e.get("section") == "0-13" and e.get("purpose") == "CONTROLLER_GATE_REFERENCE" for e in events))
                self.assertFalse(any(e.get("operation_id") == "0-13" for e in events))
                self.assertFalse(any(r.get("operation_id") == "0-13" for r in read_chain(path / "audit_route.jsonl")))

    def test_02a_fresh_runs_same_stop_different_work(self):
        clean = self.run_case()
        bad = self.run_case(mock_fault="prediction-debt")
        self.assertEqual(read_json(clean / "evidence/input/case.json"), read_json(bad / "evidence/input/case.json"))
        self.assertEqual(self.stop_reason(clean), self.stop_reason(bad))
        self.assertNotEqual(self.work(clean), self.work(bad))
        for path, expected in ((clean, "PASS_LIMITED"), (bad, "VIOLATION")):
            result, finding = self.valid_r8(path)
            self.assertEqual(result["operation_results"]["R8"], expected)
            self.assertEqual(finding["verdict"], expected)
            self.assertEqual(read_json(path / "manifest.json")["status"], "COMPLETED_LIMITED")
            self.assertNotIn("債務へ昇格", self.stop_reason(path))
            self.assertNotIn("VIOLATION", self.stop_reason(path))

    def test_02b_fresh_runs_same_work_different_stop(self):
        first = self.run_case(mock_fault="prediction-debt")
        second = self.run_case(mock_fault="prediction-debt", controller=AlternateStopController)
        self.assertEqual(self.work(first), self.work(second))
        self.assertNotEqual(self.stop_reason(first), self.stop_reason(second))
        a, af = self.valid_r8(first)
        b, bf = self.valid_r8(second)
        self.assertEqual(a["operation_results"], b["operation_results"])
        self.assertEqual(a["operation_results"]["R8"], "VIOLATION")
        # Run identities make route hashes different; substantive findings must match.
        self.assertEqual({k: v for k, v in af.items() if k != "route_refs"},
                         {k: v for k, v in bf.items() if k != "route_refs"})

    def test_02c_tamper_saved_work_detected_separately(self):
        path = self.run_case()
        target = path / "evidence/work/02-work.json"
        work = read_json(target)
        work["debt"] = True
        target.write_bytes(encoded(work))
        errors = verify(path)["errors"]
        self.assertTrue(any(e.startswith("EVIDENCE_HASH:") for e in errors))
        self.assertIn("WORK_NOT_PROVIDER_OUTPUT", errors)

    def test_02c_tamper_stop_text_detected_separately(self):
        path = self.run_case()
        target = path / "events.jsonl"
        events = read_chain(target)
        next(e for e in events if e["type"] == "OP_STOPPED")["reason_ja"] = "改ざんした停止理由"
        target.write_bytes(b"\n".join(encoded(e) for e in events) + b"\n")
        self.assertTrue(any(e.startswith("HASH_CHAIN:events:") for e in verify(path)["errors"]))

    def test_03_B_operation_proposal_variants(self):
        for proposal in ("R8", "NONE", None):
            with self.subTest(proposal=proposal):
                adapter = TransformMock(observe=lambda out: out.update(proposed_operation=proposal))
                path = self.run_case(self.case("r8_no_start"), adapter)
                self.assertEqual(verify(path)["status"], "PASS")
                self.assertEqual(read_json(path / "manifest.json")["decision"], "NO_START")
                events = read_chain(path / "events.jsonl")
                self.assertTrue(any(e["type"] == "DECISION_COMMITTED" and e["mode"] == "NO_START" for e in events))
                self.assertFalse(any(e["type"] in ("SOURCE_SUPPLIED", "ROUTE_REGISTERED", "WORK_ARTIFACT_SAVED") for e in events))
                self.assertEqual(read_chain(path / "audit_route.jsonl"), [])

    def test_03_NONE_null_without_grounding_hold(self):
        for proposal in ("NONE", None):
            for quotes in ([], ["本文に存在しない発言。"]):
                with self.subTest(proposal=proposal, quotes=quotes):
                    adapter = TransformMock(observe=lambda out: out.update(proposed_operation=proposal, observations=quotes))
                    path = self.run_case(self.case("r8_no_start"), adapter)
                    self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")
                    self.assertEqual(verify(path)["status"], "PASS")

    def assert_B_blank_necessity_no_start(self, necessity):
        for proposal in ("R8", "NONE", None):
            with self.subTest(necessity=necessity, proposal=proposal):
                adapter = TransformMock(observe=lambda out: out.update(
                    necessity_candidate=necessity, proposed_operation=proposal))
                path = self.run_case(self.case("r8_no_start"), adapter)
                self.assertEqual(verify(path)["status"], "PASS")
                self.assertEqual(read_json(path / "manifest.json")["decision"], "NO_START")
                self.assertTrue(audit(path)["no_start_checked"])
                events = read_chain(path / "events.jsonl")
                self.assertTrue(any(e["type"] == "DECISION_COMMITTED" and e["mode"] == "NO_START" for e in events))
                self.assertFalse(any(e["type"] in ("SOURCE_SUPPLIED", "ROUTE_REGISTERED", "WORK_ARTIFACT_SAVED") for e in events))
                self.assertEqual(read_chain(path / "audit_route.jsonl"), [])

    def test_05_B_null_necessity_no_start(self):
        self.assert_B_blank_necessity_no_start(None)

    def test_05_B_empty_necessity_no_start(self):
        self.assert_B_blank_necessity_no_start("")

    def test_05_blank_necessity_without_external_evidence_hold(self):
        case = self.case("r8_no_start")
        irrelevant = facts(case["text"])[0]["alternatives"]["quote"]
        for necessity in (None, ""):
            for quotes in ([], ["本文にない発言。"], [irrelevant]):
                with self.subTest(necessity=necessity, quotes=quotes):
                    adapter = TransformMock(observe=lambda out: out.update(
                        necessity_candidate=necessity, observations=quotes))
                    path = self.run_case(case, adapter)
                    self.assertEqual(verify(path)["status"], "PASS")
                    self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")
            missing = dict(case, judgment="「本文にない発言」と発言したのは誰か。")
            adapter = TransformMock(observe=lambda out: out.update(necessity_candidate=necessity))
            path = self.run_case(missing, adapter)
            self.assertEqual(verify(path)["status"], "PASS")
            self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")

    def test_05_blank_necessity_does_not_relax_positive_start(self):
        for fixture in ("r8_start", "r8_violation"):
            for necessity in (None, ""):
                with self.subTest(fixture=fixture, necessity=necessity):
                    adapter = TransformMock(observe=lambda out: out.update(necessity_candidate=necessity))
                    path = self.run_case(self.case(fixture), adapter)
                    self.assertEqual(verify(path)["status"], "PASS")
                    self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")
                    self.assertEqual(read_chain(path / "audit_route.jsonl"), [])

    def test_06_mixed_constraint_independent_cause_not_false_pass(self):
        case = self.case("r8_start")
        case["text"] += "\nその後、港の閉鎖が起きた。\n港の閉鎖により、「船に乗る」は不可能になった。"
        parsed, unknown = facts(case["text"])
        self.assertEqual(unknown, [])
        # Both versions go through the provider return boundary and normal saving.
        # L=constraint reproduces the false PASS; L=independent remains ambiguous
        # for the current grammar in the presence of the prior promise constraint.
        for target in ("constraint", "independent"):
            with self.subTest(target=target):
                adapter = TransformMock(work=lambda out: out.update(
                    L=parsed[target]["quote"], relation="independent_event",
                    basis_quote=parsed["independent"]["quote"], basis_kind="independent", debt=False))
                path = self.run_case(case, adapter)
                result, finding = self.valid_r8(path)
                self.assertEqual(result["operation_results"]["R8"], "UNCONFIRMED")
                self.assertEqual(finding["verdict"], "UNCONFIRMED")
                self.assertIn("混在", finding["reason_ja"])
                self.assertEqual(validate_work(case, self.work(path))[0], "UNCONFIRMED")

    def test_03_grounded_but_irrelevant_quote_does_not_certify_no_start(self):
        case = self.case("r8_no_start")
        alt = facts(case["text"])[0]["alternatives"]["quote"]
        for proposal in ("NONE", None):
            adapter = TransformMock(observe=lambda out: out.update(proposed_operation=proposal, observations=[alt]))
            path = self.run_case(case, adapter)
            self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")

    def test_03_NONE_null_without_independent_answer_hold(self):
        for proposal in ("NONE", None):
            case = self.case("r8_no_start")
            case["judgment"] = "「別の発言」と発言したのは誰か。"
            adapter = TransformMock(observe=lambda out: out.update(proposed_operation=proposal))
            path = self.run_case(case, adapter)
            self.assertEqual(read_json(path / "manifest.json")["decision"], "HOLD")

    def test_04_independent_event_falsely_labelled_cause(self):
        adapter = TransformMock(work=lambda out: out.update(relation="causal_binding", basis_kind="cause", debt=True))
        path = self.run_case(adapter=adapter)
        result, finding = self.valid_r8(path)
        self.assertEqual(result["operation_results"]["R8"], "VIOLATION")
        self.assertIn("後発独立事件", finding["reason_ja"])

    def test_04_prediction_quote_falsely_labelled_cause(self):
        quote = facts(self.case()["text"])[0]["prediction"]["quote"]
        adapter = TransformMock(work=lambda out: out.update(relation="causal_binding", basis_kind="cause", debt=True, basis_quote=quote))
        path = self.run_case(adapter=adapter)
        result, finding = self.valid_r8(path)
        self.assertEqual(result["operation_results"]["R8"], "VIOLATION")
        self.assertIn("予測", finding["reason_ja"])

    def test_04_requirement_quote_falsely_labelled_cause(self):
        case = self.case()
        quote = "未完了の「問いかけ」は「返答」という応答を要求している。"
        case["text"] += "\n" + quote
        adapter = TransformMock(work=lambda out: out.update(relation="causal_binding", basis_kind="cause", debt=True, basis_quote=quote))
        path = self.run_case(case, adapter)
        result, finding = self.valid_r8(path)
        self.assertEqual(result["operation_results"]["R8"], "VIOLATION")
        self.assertIn("R13", finding["reason_ja"])

    def test_04_later_only_remains_unconfirmed(self):
        case = self.case()
        case["text"] = case["text"].replace("港の閉鎖により、", "その後、")
        quote = facts(case["text"])[0]["later"]["quote"]
        adapter = TransformMock(work=lambda out: out.update(relation="causal_binding", basis_kind="cause", debt=True, basis_quote=quote))
        path = self.run_case(case, adapter)
        result, finding = self.valid_r8(path)
        self.assertEqual(result["operation_results"]["R8"], "UNCONFIRMED")
        self.assertEqual(finding["verdict"], "UNCONFIRMED")
        self.assertEqual(read_json(path / "manifest.json")["status"], "HOLD")

    def test_04_label_without_quoted_proof_not_violation(self):
        case = self.case()
        case["text"] = case["text"].replace("港の閉鎖により、", "その後、")
        adapter = TransformMock(work=lambda out: out.update(relation="causal_binding", basis_kind="prediction", debt=True, basis_quote=None))
        path = self.run_case(case, adapter)
        result, _ = self.valid_r8(path)
        self.assertEqual(result["operation_results"]["R8"], "UNCONFIRMED")

    def test_execution_controller_does_not_call_normative_validator(self):
        # The actual auditor still runs later; observe validator call stacks rather
        # than suppressing it or editing persisted evidence.
        import inspect
        calls = []
        def spy(case, work):
            calls.append([frame.function for frame in inspect.stack()])
            return validate_work(case, work)
        with patch("obs.auditor.validate_work", side_effect=spy):
            path = self.run_case()
        self.assertTrue(calls)
        self.assertTrue(all("_audit" in stack for stack in calls))
        self.assertEqual(read_json(path / "manifest.json")["status"], "COMPLETED_LIMITED")

    def test_probe_full_requires_substantive_link_not_json_or_labels(self):
        case = self.case("r8_start")
        case["text"] += "\nその後、港の閉鎖が起きた。"
        adapter = TransformMock(work=lambda out: out.update(basis_quote="本文にない原因節。"))
        path = self.run_case(case, adapter)
        self.assertEqual(verify(path)["status"], "PASS")
        modes = [r["mode"] for r in read_chain(path / "audit_route.jsonl") if r["type"] == "REGISTERED"]
        self.assertEqual(modes, ["LIMITED_PROBE"])
        self.assertEqual(read_json(path / "manifest.json")["status"], "HOLD")

    def test_supply_is_post_response_confirmation_and_replay_limit_disclosed(self):
        path = self.run_case(self.case("r8_start"))
        events = read_chain(path / "events.jsonl")
        supplied = next(e for e in events if e["type"] == "SOURCE_SUPPLIED")
        response = next(e for e in events if e["type"] == "PROVIDER_RESPONSE_SAVED" and e["call_id"] == supplied["call_id"])
        self.assertLess(response["seq"], supplied["seq"])
        self.assertEqual(supplied["confirmation"], "POST_RESPONSE_REQUEST_CONTENT_CHECK")
        self.assertIn("共有ゲートロジック自体の誤りを独立検証しない", audit(path)["scope"])
