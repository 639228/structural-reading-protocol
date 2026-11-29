"""Information delivery/control tests, never claims of model comprehension."""
import copy
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from obs.auditor import audit, verify
from obs.candidate_source import CONTRACT, SECTION, candidate_extract
from obs.cli import HOME
from obs.controller import Controller
from obs.events import read_json, read_chain
from obs.providers.mock import MockAdapter
from obs.source_loader import SourceLoader, sha
from test_audit_fixes import TransformMock


class CandidateSupplyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SourceLoader()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.runs = Path(self.temp.name)

    def case(self, name="r8_start"):
        return read_json(HOME / "fixtures" / (name + ".json"))

    def run_case(self, case=None, **kwargs):
        return Controller(self.runs, self.source).run(case or self.case(), **kwargs)

    def assert_no_r8_execution(self, path, decision="HOLD"):
        self.assertEqual(read_json(path / "manifest.json")["decision"], decision)
        events = read_chain(path / "events.jsonl")
        self.assertFalse(any(e["type"] in ("SOURCE_SUPPLIED", "ROUTE_REGISTERED", "WORK_ARTIFACT_SAVED") for e in events))
        self.assertFalse(any(e["type"] == "DECISION_COMMITTED" and e.get("mode") in ("FULL_START", "LIMITED_PROBE") for e in events))
        self.assertEqual(read_chain(path / "audit_route.jsonl"), [])
        self.assertEqual(verify(path)["status"], "PASS", verify(path))

    def test_exact_original_fields_include_all_negative_examples(self):
        row = self.source.extract("Row28")
        info = candidate_extract(row)
        raw = Path(info["path"]).read_bytes()
        self.assertEqual(info["text"].encode(), raw[info["byte_start"]:info["byte_end"]])
        self.assertEqual(info["source_sha256"], sha(raw))
        original_lines = raw.splitlines(keepends=True)
        self.assertEqual(info["text"].encode(), b"".join(original_lines[info["line_start"] - 1:info["line_end"]]))
        self.assertTrue(info["text"].startswith("1. 観察可能な発火徴候\n"))
        self.assertTrue(raw[info["byte_end"]:].startswith("3. 識別対象".encode()))
        # Everything from the negative-example heading to field 2 must survive.
        negatives = row["text"].split("no-fire / nonowner examples：", 1)[1].split("2. 候補操作", 1)[0]
        self.assertIn("no-fire / nonowner examples：" + negatives, info["text"])
        self.assertIn("2. 候補操作\n\nR8\n", info["text"])
        self.assertNotIn("4. 未検査でも", info["text"])

    def test_actual_observation_request_contains_source_not_r8_procedure(self):
        path = self.run_case()
        request = read_json(path / "evidence/request/01-observe.json")
        info = read_json(path / "evidence/source/Row28.fields1-2.json")
        self.assertEqual(request["messages"][1], {"role": "system", "content": info["text"]})
        self.assertEqual([m["role"] for m in request["messages"]], ["system", "system", "user"])
        self.assertEqual(json.loads(request["messages"][-1]["content"]), dict(self.case(), stage="observe"))
        self.assertNotIn(self.source.extract("R8")["text"], json.dumps(request, ensure_ascii=False))
        self.assertEqual(read_json(path / "manifest.json")["observation_contract"], CONTRACT)
        self.assertEqual(verify(path)["status"], "PASS")

    def test_response_confirmation_links_actual_request_source_and_receipt(self):
        path = self.run_case()
        events = read_chain(path / "events.jsonl")
        req = next(e for e in events if e["type"] == "PROVIDER_REQUEST_SENT")
        resp = next(e for e in events if e["type"] == "PROVIDER_RESPONSE_SAVED")
        supplied = next(e for e in events if e["type"] == "CANDIDATE_INFO_SUPPLIED")
        self.assertEqual(supplied["evidence_refs"], [req["evidence_refs"][1], req["evidence_refs"][0], resp["evidence_refs"][2]])
        self.assertLess(req["seq"], resp["seq"])
        self.assertLess(resp["seq"], supplied["seq"])
        self.assertEqual(supplied["source_section"], SECTION)
        self.assertEqual(supplied["confirmation"], "POST_RESPONSE_REQUEST_CONTENT_CHECK")
        self.assertNotIn("operation_id", supplied)
        self.assertEqual(supplied["delivery"], "MOCK_ONLY")

    def test_unknown_none_out_of_scope_null_not_filled_in_as_r8(self):
        for operation in ("UNCONFIRMED", "NONE", "OUT_OF_SCOPE", None, "", "R99"):
            with self.subTest(operation=operation):
                adapter = TransformMock(observe=lambda out: out.update(proposed_operation=operation))
                path = self.run_case(adapter=adapter)
                self.assert_no_r8_execution(path)
                self.assertEqual(read_json(path / "evidence/work/01-observe.json")["proposed_operation"], operation)
                self.assertEqual(read_json(path / "manifest.json")["api_calls"], 1)

    def test_absent_operation_not_filled_in(self):
        path = self.run_case(adapter=TransformMock(observe=lambda out: out.pop("proposed_operation")))
        self.assert_no_r8_execution(path)

    def test_candidate_and_choice_only_do_not_start(self):
        case = self.case()
        case["text"] = "\n".join(case["text"].splitlines()[:2])
        path = self.run_case(case)
        self.assertEqual(read_json(path / "evidence/work/01-observe.json")["proposed_operation"], "R8")
        self.assert_no_r8_execution(path)

    def test_r8_proposal_insufficient_quotes_does_not_start(self):
        for quotes in ([], [self.case()["text"].splitlines()[0]], ["本文にない引用。"]):
            with self.subTest(quotes=quotes):
                path = self.run_case(adapter=TransformMock(observe=lambda out: out.update(observations=quotes)))
                self.assert_no_r8_execution(path)

    def test_r8_candidate_but_j_already_answered_no_start(self):
        path = self.run_case(self.case("r8_no_start"))
        self.assert_no_r8_execution(path, "NO_START")
        self.assertTrue(audit(path)["no_start_checked"])
        self.assertEqual(sum(e["type"] == "CANDIDATE_INFO_SUPPLIED" for e in read_chain(path / "events.jsonl")), 1)

    def test_four_branches_and_jit_order_remain(self):
        for fixture, expected in (("r8_start", "FULL_START"), ("r8_no_start", "NO_START"), ("r8_violation", "LIMITED_PROBE")):
            with self.subTest(fixture=fixture):
                path = self.run_case(self.case(fixture))
                self.assertEqual(read_json(path / "manifest.json")["decision"], expected)
                self.assertEqual(verify(path)["status"], "PASS")
                if expected == "NO_START":
                    continue
                events = read_chain(path / "events.jsonl")
                def first(kind): return next(e["seq"] for e in events if e["type"] == kind)
                self.assertLess(first("CANDIDATE_INFO_SUPPLIED"), first("DECISION_COMMITTED"))
                self.assertLess(first("DECISION_COMMITTED"), first("ROUTE_REGISTERED"))
                self.assertLess(first("ROUTE_REGISTERED"), first("SOURCE_SUPPLIED"))
        self.assert_no_r8_execution(self.run_case(adapter=TransformMock(observe=lambda out: out.update(proposed_operation="UNCONFIRMED"))))

    def test_retrieval_and_attempt_without_response_are_not_supply(self):
        path = self.run_case(mock_fault="provider-error")
        events = read_chain(path / "events.jsonl")
        self.assertTrue(any(e.get("section") == SECTION for e in events))
        self.assertTrue(any(e["type"] == "PROVIDER_REQUEST_SENT" for e in events))
        self.assertFalse(any(e["type"] == "CANDIDATE_INFO_SUPPLIED" for e in events))
        self.assert_no_r8_execution(path)

    def test_incomplete_sent_candidate_text_cannot_be_certified(self):
        class IncompleteTransport(MockAdapter):
            def generate(self, messages, config, tools):
                sent = copy.deepcopy(messages)
                sent[1]["content"] = sent[1]["content"].split("no-fire / nonowner examples：")[0]
                return super().generate(sent, config, tools)
        path = self.run_case(adapter=IncompleteTransport())
        self.assertEqual(read_json(path / "manifest.json")["hold_reason"], "CANDIDATE_INFO_NOT_IN_REQUEST")
        self.assertIn("CANDIDATE_INFO_NOT_IN_REQUEST", verify(path)["errors"])
        self.assertFalse(any(e["type"] == "CANDIDATE_INFO_SUPPLIED" for e in read_chain(path / "events.jsonl")))
        self.assertEqual(read_chain(path / "audit_route.jsonl"), [])

    def test_missing_or_duplicate_field_boundaries_fail_closed(self):
        row = self.source.extract("Row28")
        for text in (row["text"].replace("2. 候補操作", "2. UNKNOWN"), row["text"] + "\n3. 識別対象\n"):
            altered = dict(row, text=text, sha256=sha(text.encode()), byte_end=row["byte_start"] + len(text.encode()))
            with self.assertRaises(ValueError):
                candidate_extract(altered)

    def test_unavailable_candidate_source_stops_before_provider(self):
        with patch("obs.controller.candidate_extract", side_effect=ValueError("Missing field")), patch.object(MockAdapter, "generate") as provider:
            path = self.run_case()
        provider.assert_not_called()
        self.assert_no_r8_execution(path)

    def test_tampered_candidate_evidence_detected(self):
        path = self.run_case()
        target = path / "evidence/source/Row28.fields1-2.json"
        data = read_json(target)
        data["text"] = data["text"].replace("no-fire / nonowner examples：", "REMOVED")
        target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        result = verify(path)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any(e.startswith("EVIDENCE_HASH:") for e in result["errors"]))
        self.assertIn("CANDIDATE_SOURCE_RANGE_MISMATCH", result["errors"])

    def test_report_distinguishes_candidate_from_execution_supply(self):
        path = self.run_case(self.case("r8_no_start"))
        report = (path / "report_ja.md").read_text(encoding="utf-8")
        self.assertIn("no-fire/nonownerを含む", report)
        self.assertIn("R8固有本文のSOURCE_SUPPLIED・STARTではありません", report)
        self.assertIn("実LLMによる候補特定能力は未確認", report)
