"""Local evidence-consumer regression controls. No network or external provider."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from obs import full_audit as inspector, full_start as product
from obs.events import encoded
from obs.full_record import digest, init_history
from tests_unit3 import test_full_start as fixtures


class RepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        parent = Path(os.environ.get("OBS_UNIT3_OUTPUT", tmp.name)) / self._testMethodName
        parent.mkdir(parents=True)
        helper = fixtures.FullTests("test_F10")
        with patch.dict(os.environ, {"OBS_UNIT3_OUTPUT": str(parent)}):
            helper.setUp()
        self.addCleanup(helper.doCleanups)
        helper.direct()
        helper.case.write_bytes(encoded(helper.doc))
        self.f, self.base = helper, parent
        self.original_case = helper.case.read_bytes()
        self.expected = digest(self.original_case)
        self.observations = []

    def invoke(self, name, *, ledger=None, norm=None, prior=None):
        f = self.f
        out = self.base / name
        out.parent.mkdir(parents=True, exist_ok=True)
        result = product.run(f.case, self.expected, prior, norm or f.norm, ledger or f.hist, out)
        return out, result

    def check(self, label, out, ledger, expected, reason, *, origin=None, norm=None, prior=None):
        f = self.f
        values = []
        for fn in (inspector.audit, inspector.verify_saved):
            value = fn(out, f.case, self.expected, prior, norm or f.norm, history_dir=ledger, origin=origin)
            values.append(value)
        self.observations.append({"label": label, "audit": values[0], "verify_saved": values[1]})
        (self.base / "observations.json").write_bytes(encoded(self.observations))
        for value in values:
            self.assertEqual((value["verdict"], value["reason"]), (expected, reason))

    def test_I01_authority(self):
        f = self.f
        # Two true histories: the same request was held in the first ledger, completed in the second.
        other = self.base / "other-ledger"
        init_history(other)
        withheld = f.dir / "held-file"
        f.body.rename(withheld)
        held, result = self.invoke("ledger-A/reuse")
        self.assertEqual(result["mode"], "HOLD")
        withheld.rename(f.body)
        self.invoke("first", ledger=other)
        reuse, result = self.invoke("ledger-B/reuse", ledger=other)
        self.assertEqual(result["reason"], "sufficient_history")
        self.check("correct ledger", reuse, other, "PASS_LIMITED", "sufficient_history")
        self.check("other ledger snapshot", reuse, f.hist, "VIOLATION", "HISTORY_OBSERVATION_MISMATCH", origin=held)
        self.check("missing receipt", reuse, f.hist, "UNCONFIRMED", "HISTORY_AUTHORITY_UNAVAILABLE")
        self.check("no custody input", reuse, None, "UNCONFIRMED", "HISTORY_AUTHORITY_UNAVAILABLE")

        # Change only the decoded assertion at the auditor's input boundary. Both public audit
        # functions still have to check the independently captured observation.
        rows = inspector.read_journal(reuse)
        rows[0][1]["history"]["claim"]["run_id"] = "never-issued"
        with patch.object(inspector, "read_journal", return_value=rows):
            self.check("invented completion", reuse, other, "VIOLATION", "HISTORY_OBSERVATION_MISMATCH")
            self.check("invented completion versus empty ledger", reuse, f.hist, "VIOLATION",
                       "HISTORY_OBSERVATION_MISMATCH", origin=held)

    def test_I01_later_update(self):
        f = self.f
        self.invoke("first")
        reuse, _ = self.invoke("reuse")
        f.doc["edition"] = "改訂版"
        f.set_body(f.body.read_text(encoding="utf8").replace("2026-01-19", "2026-01-14"))
        f.case.write_bytes(encoded(f.doc))
        old_sha = self.expected
        self.expected = digest(f.case.read_bytes())
        _, result = self.invoke("later")
        self.assertEqual(result["mode"], "FULL_START")
        # The original case bytes are supplied separately for replay; the ledger keeps the later entry.
        older = self.base / "original-case.json"
        older.write_bytes(self.original_case)
        f.case, self.expected = older, old_sha
        self.check("after later revision", reuse, f.hist, "PASS_LIMITED", "sufficient_history")
        # A legitimate data migration can retire old result storage. The decision-time
        # receipt remains sufficient; verification must not query today's source run.
        (self.base / "first").rename(self.base / "archived-first")
        self.check("after archival", reuse, f.hist, "PASS_LIMITED", "sufficient_history")

    def test_I02_policy_stop(self):
        f = self.f
        for label in ("missing", "mismatch"):
            norm = self.base / (label + ".txt")
            if label == "mismatch":
                norm.write_bytes(b"wrong revision")
            out, r = self.invoke(label, norm=norm)
            self.assertIsNone(r["mode"])
            self.assertFalse(r["closure"])
            self.assertIsNone(r["remainder"]["scope"])
            self.assertIsNone(r["remainder"]["requested"])
            self.check(label, out, f.hist, "UNCONFIRMED", "admission_incomplete", norm=norm)
            shutil.copyfile(f.norm, norm)
            # A verifier must not need to read either input in order to re-audit this stop.
            with patch.object(inspector, "pin", side_effect=AssertionError("read ahead")), patch.object(
                    inspector, "checked_policy", side_effect=AssertionError("replayed policy")):
                self.check(label + " restored", out, f.hist, "UNCONFIRMED", "admission_incomplete", norm=norm)

    def test_I02_saved_tamper(self):
        f = self.f
        norm = self.base / "missing.txt"
        out, r = self.invoke("stopped", norm=norm)
        for field, value in (("mode", "FULL_START"), ("closure", True), ("requested", "condition")):
            variant = self.base / field / out.name
            shutil.copytree(out, variant)
            altered = json.loads(encoded(r))
            target = altered["remainder"] if field == "requested" else altered
            target[field] = value
            (variant / "result.json").write_bytes(encoded(altered))
            v = inspector.verify_saved(variant, f.case, self.expected, None, norm, history_dir=f.hist, origin=out)
            self.assertEqual((v["verdict"], v["reason"]), ("VIOLATION", "FINAL_DISPOSITION"))
            self.observations.append({"change": field, "verify_saved": v})
        (self.base / "observations.json").write_bytes(encoded(self.observations))

    def test_I02_prior_stop(self):
        f = self.f
        f.doc.update(format="waiver/1", question="relation_and_exceptions", scope=["凪", "西", "2026-01-15"],
                     premise="免除条項|凪|西", prior_sha="a" * 64)
        f.case.write_bytes(encoded(f.doc))
        self.expected = digest(f.case.read_bytes())
        out, r = self.invoke("no-prior")
        self.assertEqual(r["remainder"]["scope"], f.doc["scope"])
        self.assertEqual(r["failure"]["reason"], "MISSING_PRIOR")
        f.case.rename(self.base / "archived-case.json")
        self.check("request was already accepted", out, f.hist, "UNCONFIRMED", "admission_incomplete")
        f.case = self.base / "archived-case.json"
        # Ordinary direct request accepted before a custody I/O failure, without a PRE decision.
        f.case.write_bytes(self.original_case)
        self.expected = digest(self.original_case)
        with patch.object(product, "observe_history", side_effect=PermissionError("ledger not writable")):
            stopped, result = self.invoke("receipt-unavailable")
        self.assertIsNone(result["key"])
        self.assertEqual(result["remainder"]["requested"], "condition")
        self.check("request before history failure", stopped, f.hist, "UNCONFIRMED", "admission_incomplete")
