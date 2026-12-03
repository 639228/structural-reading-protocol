"""Owner-authorized local regression controls for candidate, state and saved evidence."""
import json
import os
import shutil
import unittest
from pathlib import Path
from obs.r13_audit import assess
from obs.r13_data import digest, encode, load, write
from obs.r13_start import execute
from tests_unit6.test_r13 import document

CASES = load(Path(os.environ.get("R13_REPAIR_CASES", Path(__file__).with_name("r13_repair_cases.json"))))


def mutate_saved(folder, record, value):
    path = folder / (record + ".json")
    seal_file = folder / "seal.json"
    manifest = load(seal_file)
    if record == "none":
        if value == "report-outside-format":
            write(folder / "supplementary-report.json", {"note": "separate"})
        return
    if value in ("absent", "absent-with-previous"):
        path.unlink()
        return
    if value == "false-and-missing-meter":
        (folder / "meter.jsonl").unlink()
        value = False
    if value == "undecodable":
        raw = b"{"
    else:
        data = load(path)
        if value == "omit-wire":
            del data["wire.json"]
        elif value in ("extra", "invalid-path"):
            data["extra.bin" if value == "extra" else "../outside"] = "0" * 64
        elif value == "bad-sha":
            data["wire.json"] = 10
        elif value == "invalid-nonce":
            data["nonce"] = False
        elif value == "float-row":
            data["present"][0] = float(data["present"][0])
        elif value == "float-point":
            data["point"] = float(data["point"])
        elif value == "null-with-previous":
            data = None
        else:
            data = value
        raw = encode(data)
    path.write_bytes(raw)
    if record != "seal":
        manifest[path.name] = digest(raw)
        seal_file.write_bytes(encode(manifest))


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(os.environ["R13_TEST_OUTPUT"]) / self._testMethodName
        self.folder.mkdir(parents=True)

    def semantic(self, item):
        words = [tuple(x) if isinstance(x, list) else x for x in item["words"]]
        src = document(self.folder / "input", words, **{k:item[k] for k in
                       ("main","focus","links","missing","note") if k in item})
        run = self.folder / "run"
        result = execute(src, run)
        report = assess(run)
        write(self.folder / "audit.json", report)
        calls = [json.loads(line) for line in (run / "meter.jsonl").read_bytes().splitlines()]
        calls = [(e[1],e[2]) for e in calls if e[0] == "call"]
        actual = {k:result[k] for k in ("outcome","reason","route","owner","pending","main")}
        actual.update(F=[a[1]["n"] for f,a in calls if f=="F"],
                      S=[p["n"] for f,a in calls if f=="S" for p in a[1]],
                      R=[a[1] for f,a in calls if f=="R"], audit=report["verdict"])
        write(self.folder / "observed.json", actual)
        self.assertEqual({k:actual[k] for k in item if k in actual},
                         {k:item[k] for k in item if k in actual})
        self.assertEqual(sum(f=="S" for f,_ in calls),int(bool(item["S"])))

    def evidence(self, item):
        record,value,wanted = item
        seeds = Path(os.environ["R13_REPAIR_SEEDS"])
        seed = seeds / ("test_history_end/t2" if value in ("null-with-previous","absent-with-previous") else "test_beat_wait/run")
        run = self.folder / "run"
        shutil.copytree(seed, run)
        mutate_saved(run, record, value)
        report = assess(run)
        write(self.folder / "audit.json", report)
        self.assertEqual(report["verdict"], wanted)


def install(group, method):
    for name,item in CASES[group].items():
        def test(self, item=item):
            method(self,item)
        setattr(RepairTests, "test_"+group+"_"+name, test)


install("semantic", RepairTests.semantic)
install("evidence", RepairTests.evidence)
