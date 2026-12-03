"""I02 controls for mandatory source records and complete sealed channels."""
import os
import shutil
import unittest
from pathlib import Path
from obs.r13_audit import assess
from obs.r13_data import digest, encode, load, write


class SourceSealTests(unittest.TestCase):
    def verify(self, name, source):
        case = Path(os.environ["R13_TEST_OUTPUT"]) / self._testMethodName
        run = case / "run"
        shutil.copytree(Path(os.environ["R13_REPAIR_SEEDS"]) / "test_beat_wait/run", run)
        manifest = load(run/"seal.json")
        if source:
            (run/name).write_bytes(b"null")
            manifest[name] = digest(b"null")
        else:
            manifest[name] = "0"*64
        (run/"seal.json").write_bytes(encode(manifest))
        report = assess(run)
        write(case/"audit.json", report)
        self.assertEqual(report["verdict"], "VIOLATION", report)

    def test_request_null(self):
        self.verify("source/request.json", True)

    def test_catalog_null(self):
        self.verify("source/catalog.json", True)

    def test_complete_wire_digest(self):
        self.verify("wire.json", False)

    def test_complete_meter_digest(self):
        self.verify("meter.jsonl", False)
