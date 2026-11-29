"""Offline review regressions for the explicitly anchored proof reader."""
import unittest

import test_phase1b as prior
from obs.source_loader import EXPECTED, sha


class ReviewFixes(unittest.TestCase):
    # Use the same independent CLI, original-pair check and guard as the 14 accepted cases.
    setUpClass = classmethod(prior.Acceptance.setUpClass.__func__)
    setUp = prior.Acceptance.setUp
    mapped = prior.Acceptance.mapped
    log = prior.Acceptance.log
    cli = prior.Acceptance.cli

    def comparison_fault(self, label, injection, *, unchanged, storage, key=None):
        key = key or self.orig
        expected_comparison = "PASS" if key == self.orig else "FAIL"
        verdict = "VIOLATION" if key == self.orig else "UNCONFIRMED"
        control = self.cli(label + "-control", 0 if key == self.orig else 5, 1, key=key, norm=verdict)
        output = self.work / ("result-" + label)
        script = ("import sys\nfrom pathlib import Path\nfrom unittest.mock import patch\n"
                  "from obs import persisted\nfrom obs.cli import main\n"
                  "output = Path(sys.argv[sys.argv.index('--output') + 1])\n" + injection +
                  "\nsys.exit(main(sys.argv[1:]))")
        response = self.cli(label, 6, 1, script=script, key=key, norm=verdict,
                            expected_detail="INPUT_CHANGED" if not unchanged else "PermissionError")
        trace = prior.read_json(self.work / ("trace-" + label + ".json"))
        state = response["execution_state"]
        self.assertEqual((len(trace["calls"]), len(trace["normal_returns"])), (1, 1))
        replay = response["historical_replay"]
        self.assertEqual(trace["normal_returns"][0], sha(prior.encoded(replay["actual_output"])))
        self.assertEqual(replay["actual_output"], control["historical_replay"]["actual_output"])
        self.assertEqual(response["integrity"], control["integrity"])
        self.assertEqual(response["normative_assessment"], control["normative_assessment"])
        self.assertEqual(response["reason_code"], "PROOF_EXECUTION_ERROR")
        self.assertEqual(state["gate_observation"], "RETURNED")
        self.assertEqual(state["observed_comparison"], expected_comparison)
        self.assertEqual(state["input_check"], "PASSED" if unchanged else "FAILED")
        self.assertEqual(state["assessment_validity"], "INPUTS_VERIFIED" if unchanged else "UNCONFIRMED")
        self.assertEqual(state["result_storage"], storage)
        self.assertEqual(state["storage_operation"], {"mkdir":"CREATE_DIRECTORY",
                         "write":"WRITE_ASSESSMENT", "changed":None}[label])
        self.assertEqual(replay["status"], expected_comparison if unchanged else "UNCONFIRMED")
        self.assertFalse((output / "assessment.json").exists())

    def test_F1_output_directory(self):
        self.comparison_fault("mkdir", '''
mkdir = Path.mkdir
def fail_directory(path, *args, **kwargs):
    if path == output:
        raise PermissionError("review mkdir")
    return mkdir(path, *args, **kwargs)
patch.object(Path, "mkdir", fail_directory).start()
''', unchanged=True, storage="FAILED")

    def test_F1_write_after_synthetic_comparison(self):
        self.comparison_fault("write", '''
patch.object(persisted, "write_json", side_effect=PermissionError("review write_json")).start()
''', unchanged=True, storage="FAILED", key=self.synth["AU04"])

    def test_F1_input_changed_after_comparison(self):
        self.comparison_fault("changed", '''
original = persisted.Inputs.unchanged
mapping = Path(sys.argv[sys.argv.index("--proof-map") + 1])
def change_test_copy(inputs):
    data = mapping.read_bytes()
    try:
        mapping.write_bytes(data + b" ")
        return original(inputs)
    finally:
        mapping.write_bytes(data)
patch.object(persisted.Inputs, "unchanged", change_test_copy).start()
''', unchanged=False, storage="NOT_ATTEMPTED")

    def test_F2_regulatory_originals(self):
        self.cli("positive", 0, 1)
        self.cli("reject", 4, 0, options={"--expected-proof-sha256": "0"*64})
        self.cli("exception", 6, 0, script=(
            "import sys;from unittest.mock import patch;from obs.cli import main;"
            "patch('obs.evaluation._compare',side_effect=RuntimeError('before gate')).start();"
            "sys.exit(main(sys.argv[1:]))"))
        records = list((self.logs / "cases" / self._testMethodName).glob("*.json"))
        self.assertEqual(len(records), 3)
        for p in records:
            case = prior.read_json(p)
            record = case["regulatory_originals"]
            self.assertEqual(record["directory"], record["supplied_root"])
            self.assertEqual(record["before"], dict(EXPECTED.values()))
            self.assertEqual(record["after"], record["before"])
            self.assertEqual(len(case["observation"]["normal_returns"]), case["expected_calls"])

    def test_F3_resolved_proof(self):
        for key in (self.orig, self.synth["AU03"]):
            original = key == self.orig
            label = "original" if original else "synthetic"
            result = self.cli(label, 0 if original else 5, 1, key=key)
            self.assertEqual(result, prior.read_json(self.work / ("result-"+label) / "assessment.json"))
            proof = result["proof_verification"]
            self.assertEqual(proof["method"], "EXTERNALLY_ANCHORED_FINAL_MANIFEST")
            self.assertEqual(proof["expected_manifest_sha256"], self.expected)
            self.assertEqual(proof["measured_manifest_sha256"], sha(self.manifest.read_bytes()))
            self.assertEqual(proof["execution_id"], self.receipt["execution_id"])
            self.assertEqual((proof["target_id"], proof["source_id"]), (key, self.orig))
            self.assertEqual(proof["supplied"], dict(manifest=str(self.manifest), map=str(self.mapping),
                target=str(self.mapped(key)), source_root=str(self.base/"relocated-runtime"), source_map=None))
            self.assertEqual(proof["resolved_locations"], {r["id"]: str(self.mapped(r["id"]))
                                                        for r in self.locations["locations"]})
            self.assertEqual(proof["generation_locations"], {
                k:self.final["members"][k]["at_generation"] for k in {key, self.orig}})
            self.assertTrue(result["compared"])
            self.assertEqual(result["execution_state"]["result_storage"], "SAVED")

    def test_F3_rejected_anchor(self):
        response = self.cli("mismatch", 4, 0, options={"--expected-proof-sha256":"0"*64})
        proof = response["proof_verification"]
        self.assertEqual(proof["expected_manifest_sha256"], "0"*64)
        self.assertEqual(proof["measured_manifest_sha256"], self.expected)
        self.assertEqual(proof["target_id"], self.orig)
        self.assertIsNone(proof["source_id"])
        self.assertEqual(proof["generation_locations"], {})
        self.assertEqual(proof["resolved_locations"], {})
        response = self.cli("missing", 4, 0, options={"--proof-manifest":str(self.work/"absent")})
        self.assertIsNone(response["proof_verification"]["measured_manifest_sha256"])
        self.assertEqual(response["execution_state"]["gate_observation"], "NOT_CALLED")
