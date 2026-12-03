"""Residual R13 controls. Expected paths and outcomes remain on the test side."""
import os
from pathlib import Path
import shutil
import sys
import unittest

from obs.r13_audit import Reconstruction, assess
from obs.r13_data import encode, load, parse, write
from obs.r13_start import execute
from tests_unit6.test_r13 import document

CASES = load(Path(__file__).with_name("r13_r1_cases.json"))


def assess_counted(run):
    calls = []
    def profile(frame, event, arg):
        if event == "call" and frame.f_code is Reconstruction.derive.__code__:
            calls.append(frame.f_locals["self"].nonce)
    previous = sys.getprofile()
    sys.setprofile(profile)
    try:
        report = assess(run)
    finally:
        sys.setprofile(previous)
    return report, calls


def prepare_archive(seed, run, action):
    source = seed / "previous" if action == "standalone" else seed
    def ignore(folder, files):
        if Path(folder) == seed and action == "prior-absent":
            return {"previous"}
        if Path(folder) != seed / "previous":
            return set()
        if action in ("missing-wire","wrong-meter-other-missing"):
            return {"wire.json"}
        if action in ("missing-meter","wrong-wire-other-missing","wrong-event-then-missing"):
            return {"meter.jsonl"}
        return set()
    shutil.copytree(source, run, ignore=ignore)
    prior = run / "previous"
    if action.startswith(("wrong-wire","wrong-meter")):
        name = "wire.json" if action.startswith("wrong-wire") else "meter.jsonl"
        seal = load(run/"seal.json")
        seal["previous/"+name] = "0"*64
        (run/"seal.json").write_bytes(encode(seal))
    elif action == "prefix-meter":
        meter = prior/"meter.jsonl"
        meter.write_bytes(b"".join(meter.read_bytes().splitlines(keepends=True)[:-1]))
    elif action in ("prefix-wire","wrong-event-then-missing"):
        path = prior/"wire.json"
        wire = load(path)
        if action == "prefix-wire":
            wire.pop()
        else:
            wire[0][0][0] = "finish"
        path.write_bytes(encode(wire))


class ResidualTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(os.environ["R13_TEST_OUTPUT"])/self._testMethodName
        self.folder.mkdir(parents=True)

    def semantic(self, spec):
        src = document(self.folder/"input",spec["words"],main=spec["main"],focus=spec["focus"],
                       links=spec["links"],missing=spec["missing"],complete=spec["complete"])
        run = self.folder/"run"
        result = execute(src,run)
        report = assess(run)
        write(self.folder/"audit.json",report)
        wire = load(run/"wire.json")
        meter = [parse(line) for line in (run/"meter.jsonl").read_bytes().splitlines()]
        calls = [(e[1],e[2]) for e in meter if e[0]=="call"]
        observed = {k:result[k] for k in ("route","outcome","reason","owner","pending","main")}
        observed.update(F=[a[1]["n"] for fn,a in calls if fn=="F"],
                        S=[[p["n"] for p in a[1]] for fn,a in calls if fn=="S"],
                        R=[a[1] for fn,a in calls if fn=="R"],
                        get=[a for (op,a),reply in wire if op=="get"],
                        reuse=[a["n"] for (op,a),reply in wire if op=="reuse"],
                        audit=report["verdict"])
        write(self.folder/"observed.json",observed)
        self.assertEqual(observed,{k:spec[k] for k in observed})
        self.assertEqual([a[0]["main"] for _,a in calls],[spec["main"]]*len(calls))
        self.assertEqual(load(run/"route.json"),spec["route"])
        for (op,n),(ok,packet) in wire:
            if op=="get":
                self.assertTrue(ok)
                self.assertEqual(packet is None,n in spec["missing"])

    def archive(self, spec):
        run = self.folder/"run"
        seed = Path(os.environ["R13_R1_SEEDS"])/"test_history_end/t2"
        prepare_archive(seed,run,spec["mutation"])
        report,calls = assess_counted(run)
        prior = run if spec["mutation"]=="standalone" else run/"previous"
        inner = assess(prior) if prior.is_dir() else None
        write(self.folder/"audit.json",report)
        write(self.folder/"prior-audit.json",inner)
        write(self.folder/"reconstructions.json",calls)
        self.assertEqual(len(calls),2 if (run/"previous").is_dir() else 1)
        self.assertEqual(len(set(calls)),len(calls))
        self.assertEqual(inner["verdict"] if inner else None,spec["prior_verdict"])
        self.assertEqual(report["verdict"],spec["verdict"],report)
        if spec["contradiction"]:
            self.assertIn(spec["contradiction"],report["contradictions"])
        if spec["verdict"]!="VIOLATION":
            self.assertEqual(report["contradictions"],[])


def register(group, method):
    for name,spec in CASES[group].items():
        def test(self,spec=spec):
            method(self,spec)
        setattr(ResidualTests,"test_r1_"+group+"_"+name,test)


register("semantic",ResidualTests.semantic)
register("archive",ResidualTests.archive)
