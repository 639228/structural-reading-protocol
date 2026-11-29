"""Negative protection trials modify temporary copies only, never saved evidence."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from check import run_check
from obs.events import read_json
from protection import ProtectedFiles


class ProtectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference = ProtectedFiles()
        cls.blobs = {p: cls.reference.blob(p) for p in cls.reference.paths}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.guard = copy.copy(self.reference)
        self.guard.worktree = self.root / "isolated"
        for name, raw in self.blobs.items():
            target = self.guard.worktree / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        self.name = "runtime/構造的読解プロトコル v8.3.18.txt"
        self.target = self.guard.worktree / self.name

    def assert_bad_baseline(self):
        snapshot = self.guard.snapshot()
        result = self.guard.evaluate(snapshot, snapshot)
        self.assertEqual(result["baseline_match"]["status"], "FAIL")
        self.assertIn(self.name, result["baseline_match"]["before_mismatches"])
        return result

    def test_fixed_39_LF_files_pass_both_checks(self):
        self.assertEqual(len(self.guard.paths), 39)
        self.assertNotIn(".gitattributes", self.guard.paths)
        before = self.guard.snapshot()
        result = self.guard.evaluate(before, self.guard.snapshot())
        self.assertEqual(result["baseline_match"]["status"], "PASS")
        self.assertEqual(result["runtime_immutability"]["status"], "PASS")

    def test_CRLF_change_is_not_normalized_into_pass(self):
        self.target.write_bytes(self.target.read_bytes().replace(b"\n", b"\r\n"))
        result = self.assert_bad_baseline()
        # A fixed but wrong input is unchanged during the run: A fails, B passes.
        self.assertEqual(result["runtime_immutability"]["status"], "PASS")

    def test_single_byte_body_change_fails(self):
        raw = bytearray(self.target.read_bytes())
        raw[0] ^= 1
        self.target.write_bytes(raw)
        self.assert_bad_baseline()

    def test_BOM_addition_fails(self):
        self.target.write_bytes(b"\xef\xbb\xbf" + self.target.read_bytes())
        self.assert_bad_baseline()

    def test_missing_protected_file_fails(self):
        before = self.guard.snapshot()
        self.target.unlink()
        result = self.guard.evaluate(before, self.guard.snapshot())
        self.assertEqual(result["baseline_match"]["status"], "FAIL")
        self.assertEqual(result["runtime_immutability"]["status"], "FAIL")
        self.assertEqual(result["after"][self.name]["error"], "FileNotFoundError")

    def test_missing_at_both_snapshots_never_passes_immutability(self):
        self.target.unlink()
        result = self.assert_bad_baseline()
        self.assertEqual(result["runtime_immutability"]["status"], "FAIL")

    def test_during_test_mutation_detected_and_smoke_skipped(self):
        suite = unittest.TestSuite([unittest.FunctionTestCase(
            lambda: self.target.write_bytes(self.target.read_bytes() + b"x"))])
        with patch("check.smoke") as unused:
            result = run_check(self.root / "result", suite, self.guard, smoke_runner=unused)
        self.assertTrue(result["tests"]["successful"])
        self.assertEqual(result["protection"]["runtime_immutability"]["status"], "FAIL")
        self.assertEqual(result["status"], "FAIL")
        unused.assert_not_called()

    def test_failed_suite_still_saves_after_snapshot(self):
        def failure():
            raise AssertionError("Intentional isolated failure")
        suite = unittest.TestSuite([unittest.FunctionTestCase(failure)])
        result = run_check(self.root / "failed", suite, self.guard)
        saved = read_json(self.root / "failed/protection-lf.json")
        self.assertEqual(result["tests"]["failures"], 1)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(saved["runtime_immutability"]["status"], "PASS")
        self.assertEqual(saved["baseline_match"]["status"], "PASS")

    def test_runner_exception_still_measures_and_records_change(self):
        def interrupted(*args, **kwargs):
            self.target.write_bytes(b"\xef\xbb\xbf" + self.target.read_bytes())
            raise RuntimeError("Intentional isolated interruption")
        with patch("check.unittest.TextTestRunner.run", side_effect=interrupted):
            result = run_check(self.root / "exception", unittest.TestSuite(), self.guard)
        saved = read_json(self.root / "exception/protection-lf.json")
        self.assertEqual(result["exception_type"], "RuntimeError")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(saved["baseline_match"]["status"], "FAIL")
        self.assertEqual(saved["runtime_immutability"]["status"], "FAIL")
