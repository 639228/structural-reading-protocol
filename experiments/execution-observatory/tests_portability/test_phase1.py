"""Phase 1 counterexamples. Run separately against a freshly measured strict session."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import CodeType, FunctionType
import unittest
from unittest.mock import patch

from obs.auditor import audit, verify
from obs.evaluation import evaluate, fingerprints, replay_gate
from obs.events import encoded, read_json, write_json
from obs.provenance import checked_runs, REVISION, session
from obs.relocation import SourceSpec, saved_run_sources, selected
from obs.source_loader import EXPECTED, ROOT, sha
from obs.synthetic_replay import METHODS, record_synthetic_rebuild
from unit1_check import reuse_history

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "tests_unit1"))
import test_unit1 as cases
from supply_evidence_cases import rebuild


class PhaseOne(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.output = Path(os.environ["OBS_PHASE1_HISTORY"])
        cls.logs = Path(os.environ["OBS_PHASE1_REGRESSION"])
        cls.logs.mkdir()
        cls.first = HOME / "runs/first-real-A-20261124-fc5a8d78/case-A"
        cls.second = HOME / "runs/second-real-20261126-d03ff940"
        cls.source = cls.output / "historical-runs/frozen-A"
        cls.ledger = sha((cls.output / "execution-ledger.json").read_bytes())
        cls.ticket = read_json(cls.output / "launch.json")
        cls.child = read_json(cls.output / "child-observations.json")
        cls.root = SourceSpec(root=ROOT / "runtime")

    def setUp(self):
        self.dest = self.logs / self._testMethodName
        self.dest.mkdir()
        self.enterContext(session(self.output, self.ledger))

    def assert_unconfirmed(self, directory, derivation=None):
        r = replay_gate(directory, REVISION, synthetic_derivation=derivation)
        self.assertEqual((r["status"], r["reason_code"]), ("UNCONFIRMED", "HISTORICAL_CODE_IDENTITY_UNCONFIRMED"))
        self.assertNotIn("actual_output", r)

    def validate_trace(self, observations):
        return checked_runs(self.output, self.ticket, observations, HOME / "history_child.py")

    def synth(self, target, scenario="AU03", generator=rebuild, mutator=None):
        method = getattr(cases.IndependentAudit, METHODS[scenario])
        code = next(c for c in method.__code__.co_consts if isinstance(c, CodeType) and c.co_name == "mutate")
        return record_synthetic_rebuild(source=self.source, target=target, scenario=scenario,
                                       rebuild=generator, mutate=mutator or FunctionType(code, vars(cases)))

    def test_A1_pinned_run(self):
        self.assertNotEqual(self.ticket["checkout"], REVISION)
        self.assertEqual(len(self.validate_trace(self.child)), 2)
        for name in ("frozen-A", "frozen-B"):
            r = replay_gate(self.source.parent / name, REVISION)
            self.assertEqual(r["status"], "PASS")
            self.assertEqual(r["implementation_identity"]["kind"], "OBSERVED_PINNED_EXECUTION")
        h = read_json(self.output / "historical-result.json")
        self.assertEqual((h["run"],h["success"],h["returncode"]), (103,103,0))
        actions = {a["action"] for a in self.child["legacy_exceptions"]}
        self.assertTrue({"patch","mixed-controller-compile","mixed-controller-run"} <= actions)

    def test_A2_bad_deployed_byte(self):
        gate = self.output / "historical-source/experiments/execution-observatory/obs/gate.py"
        original = Path.read_bytes
        def changed(p):
            data = original(p)
            return data + b" " if p == gate else data
        with patch.object(Path, "read_bytes", changed), self.assertRaisesRegex(ValueError, "DEPLOYED_SOURCE"):
            self.validate_trace(self.child)

    def test_A3_injected_module(self):
        child = HOME / "history_child.py"
        command = [sys.executable,"-B","-c",
                   "import runpy,sys;import obs.gate;sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0],run_name='__main__')",
                   str(child),str(self.output / "historical-source/experiments/execution-observatory"),str(self.output),str(ROOT)]
        failed = subprocess.run(command,capture_output=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn(b"Preloaded project module", failed.stderr)
        modified = copy.deepcopy(self.child)
        modified["loaded"]["obs.gate"]["origin"] = str(HOME / "obs/gate.py")
        with self.assertRaisesRegex(ValueError, "LOAD_IDENTITY"):
            self.validate_trace(modified)

    def test_A4_missing_call_load_and_run_binding(self):
        for name in ("controller","gate"):
            modified = copy.deepcopy(self.child)
            modified["runs"]["frozen-A"].remove([name,"call"])
            with self.subTest(name=name), self.assertRaisesRegex(ValueError,"RUN_CALL_RETURN_SAVE"):
                self.validate_trace(modified)
        modified = copy.deepcopy(self.child)
        del modified["loaded"]["obs.gate"]
        with self.assertRaisesRegex(ValueError,"LOAD_MISSING"):
            self.validate_trace(modified)
        modified = copy.deepcopy(self.child)
        modified["runs"]["frozen-A"] = modified["runs"]["frozen-B"]
        with self.assertRaisesRegex(ValueError,"RUN_CALL_RETURN_SAVE"):
            self.validate_trace(modified)

    def test_A4_deleted_or_partial_records(self):
        original = Path.read_bytes
        for name in ("launch.json","child-observations.json","execution-ledger.json","historical-result.json"):
            for missing in (True, False):
                def changed(p):
                    if p == self.output / name:
                        if missing: raise FileNotFoundError(name)
                        return b"{}"
                    return original(p)
                with self.subTest(name=name,missing=missing), patch.object(Path,"read_bytes",changed):
                    self.assert_unconfirmed(self.source)

    def test_A5_synthetic_compared_only(self):
        original = evaluate(self.source,self.dest/"AU01",REVISION)
        self.assertEqual(original["historical_replay"]["status"],"PASS")
        self.assertEqual(original["normative_assessment"]["necessity"]["verdict"],"VIOLATION")
        for scenario, verdict in (("AU03","VIOLATION"),("AU04","UNCONFIRMED")):
            p,record = self.synth(self.dest/scenario,scenario)
            a = evaluate(p,self.dest/(scenario+"-result"),REVISION,synthetic_derivation=record)
            self.assertEqual(a["integrity"]["status"], "PASS")
            self.assertEqual(a["normative_assessment"]["necessity"]["verdict"],verdict)
            r = a["historical_replay"]
            self.assertEqual((r["status"],r["reason_code"]),("FAIL","EXACT_GATE_OUTPUT_COMPARISON"))
            self.assertFalse(r["implementation_identity"]["historically_generated"])

    def test_A5_invalid_synthetic_records(self):
        p,record = self.synth(self.dest/"registered")
        self.assertTrue(record)
        q,other = self.synth(self.dest/"other")
        self.assert_unconfirmed(q,record)
        self.assert_unconfirmed(p,other)
        stored = self.output / ("derivation-" + sha(str(p).encode()) + ".json")
        original = Path.read_bytes
        def deleted(path):
            if path == stored:
                raise FileNotFoundError("removed derivation")
            return original(path)
        with patch.object(Path,"read_bytes",deleted):
            self.assert_unconfirmed(p,record)
        self.assert_unconfirmed(p,{})
        self.assert_unconfirmed(p)
        self.assert_unconfirmed(p,{**record,"source_sha256":"0"*64})
        for name,generator,mutator in (("wrong-generator",lambda *args:rebuild(*args),None),
                                       ("wrong-mutator",rebuild,lambda m,c,f:None)):
            target, invalid = self.synth(self.dest/name,generator=generator,mutator=mutator)
            self.assertEqual(invalid,{})
            self.assert_unconfirmed(target,invalid)
        case = p/"evidence/input/case.json"
        case.write_bytes(case.read_bytes()+b" ")
        self.assert_unconfirmed(p,record)

    def test_A6_unbound_and_unsupported(self):
        target = rebuild(self.source,self.dest/"unbound",lambda m,c,f:None)
        self.assert_unconfirmed(target)
        self.assertEqual(replay_gate(self.source,"HEAD")["reason_code"],"HISTORICAL_REVISION_UNSUPPORTED")

    def test_A6_reuse_is_not_execution(self):
        out = self.dest/"reuse"
        out.mkdir()
        with patch("unit1_check.historical_suite",side_effect=AssertionError("unexpected execution")):
            summary = reuse_history(self.output,out)
        self.assertEqual(summary["reuse_kind"],"PREVIOUS_MEASURED_RESULT_NOT_REEXECUTED")
        self.assertNotIn("ledger_sha256",summary)
        self.assertFalse((out/"child-observations.json").exists())

    def test_B1_relocated_saved_runs(self):
        filenames = {}
        for k,(name,_) in EXPECTED.items():
            filenames[k] = k + ".bin"
            shutil.copyfile(ROOT/"runtime"/name,self.dest/filenames[k])
        mapping = self.dest/"originals.json"
        write_json(mapping,filenames)
        for name,directory,decision,need in (("first",self.first,None,None),
                    ("A",self.second/"case-A","NO_START","PASS_LIMITED"),("C",self.second/"case-C","HOLD","UNCONFIRMED")):
            before = fingerprints(directory)
            r = evaluate(directory,self.dest/name,REVISION if name=="first" else None,sources=SourceSpec(mapping=mapping))
            self.assertEqual(r["integrity"]["status"],"PASS",r["integrity"])
            self.assertEqual(before,fingerprints(directory))
            if decision:
                self.assertEqual(read_json(directory/"manifest.json")["decision"],decision)
                self.assertEqual(r["normative_assessment"]["necessity"]["verdict"],need)
                self.assertEqual(r["historical_replay"]["status"],"NOT_EVALUATED")
            else:
                self.assertEqual((r["historical_replay"]["status"],r["historical_replay"]["scope"]),("PASS","GATE_ONLY"))

    def test_B2_wrong_original_and_history(self):
        for name,_ in EXPECTED.values(): shutil.copyfile(ROOT/"runtime"/name,self.dest/name)
        path = self.dest/EXPECTED["trigger"][0]
        data = path.read_bytes()
        path.write_bytes(data[:-1]+bytes([data[-1]^1]))
        r = verify(self.first,sources=SourceSpec(root=self.dest))
        self.assertIn("SOURCE_CHANGED",r["contradictions"])
        def mutate(m,c,f): m["sources"]["trigger"]["status"]="MISMATCH"
        target = rebuild(self.source,self.dest/"past",mutate)
        self.assertIn("SOURCE_RECORDED_IDENTITY_MISMATCH",verify(target,sources=self.root)["contradictions"])

    def test_B3_extraction_fields(self):
        for key in ("sha256","byte_start","byte_end","line_start","line_end","parent_sha256","fields"):
            def change(m,c,f):
                extract=next(v for k,v in f.items() if k.startswith("evidence/") and isinstance(v,dict)
                             and v.get("section")=="Row28.fields1-2" and "parent_sha256" in v)
                extract[key] = (extract[key]+1 if isinstance(extract[key],int) else
                                [2,1] if key=="fields" else "0"*64)
            target=rebuild(self.source,self.dest/key,change)
            r=verify(target,sources=self.root)
            self.assertIn("SOURCE_EXTRACTION_MISMATCH",r["contradictions"],key)
            self.assertFalse(any("HASH_CHAIN" in e for e in r["errors"]))

    def test_B4_supply_ref(self):
        def change(m,c,f):
            supplied=next(e for e in c["events.jsonl"] if e["type"]=="SOURCE_SUPPLIED")
            supplied["evidence_refs"][1]=supplied["evidence_refs"][0]
        target=rebuild(self.source,self.dest/"ref",change)
        self.assertIn("SUPPLIED_REQUEST_REF_MISMATCH",verify(target,sources=self.root)["contradictions"])
        self.assertEqual(verify(self.source,sources=self.root)["status"],"PASS")

    def test_B5_scope_priority_and_cleanup(self):
        bad=SourceSpec(root=self.dest/"missing")
        for thrown in (False,True):
            try:
                with saved_run_sources([self.first],self.root):
                    self.assertEqual(verify(self.first)["source_resolution"],"scoped")
                    self.assertEqual(selected(self.source,None),(None,"recorded_path"))
                    r=verify(self.first,sources=bad)
                    self.assertEqual(r["source_resolution"],"explicit")
                    self.assertIn("SOURCE_ORIGINAL_UNAVAILABLE",r["unverified_reasons"])
                    with saved_run_sources([self.first],bad):
                        self.assertIn("SOURCE_ORIGINAL_UNAVAILABLE",verify(self.first)["unverified_reasons"])
                        self.assertEqual(verify(self.first,sources=self.root)["status"],"PASS")
                    if thrown: raise ArithmeticError
            except ArithmeticError: pass
            self.assertEqual(selected(self.first,None),(None,"recorded_path"))

    def test_B5_map_ambiguity_and_escape(self):
        mapping=self.dest/"map.json"
        for name,_ in EXPECTED.values(): shutil.copyfile(ROOT/"runtime"/name,self.dest/name)
        trigger=EXPECTED["trigger"][0]
        cases_=[('{"protocol":"a","protocol":"b","trigger":"c"}',"SOURCE_MAP_DUPLICATE"),
                (json.dumps({"protocol":trigger,"trigger":trigger}),"SOURCE_MAP_AMBIGUOUS"),
                (json.dumps({"protocol":"../x","trigger":trigger}),"SOURCE_OUTSIDE_ROOT"),
                ("{}","SOURCE_KEYS_INVALID")]
        for content,reason in cases_:
            mapping.write_text(content,encoding="utf-8")
            self.assertIn(reason,verify(self.first,sources=SourceSpec(mapping=mapping))["unverified_reasons"])
        # Windows junctions do not require developer-mode symlink privileges.
        if os.name=="nt":
            junction=self.dest/"external"
            subprocess.run(["cmd","/d","/c","mklink","/J",str(junction),str(ROOT/"runtime")],check=True,capture_output=True)
            write_json(mapping,{k:"external/"+n for k,(n,_) in EXPECTED.items()})
            self.assertIn("SOURCE_OUTSIDE_ROOT",verify(self.first,sources=SourceSpec(mapping=mapping))["unverified_reasons"])

    def test_B5_no_probe_even_with_available_historical_paths(self):
        from contextlib import ExitStack
        paths = {Path(row["path"]) for row in read_json(self.source / "manifest.json")["sources"].values()}
        self.assertTrue(all(p.is_file() for p in paths))
        # Use separate copies. Even a successful read of an original would invalidate the test.
        for name,_ in EXPECTED.values(): shutil.copyfile(ROOT/"runtime"/name,self.dest/name)
        bad = SourceSpec(root=self.dest/"missing")
        attempts = []
        with ExitStack() as stack:
            for name in ("stat","is_file","exists","open","read_bytes"):
                original = getattr(Path,name)
                def guard(p,*args,_operation=name,_original=original,**kw):
                    if p in paths:
                        attempts.append(_operation)
                        raise AssertionError("historical source accessed")
                    return _original(p,*args,**kw)
                stack.enter_context(patch.object(Path,name,guard))
            with saved_run_sources([self.source],SourceSpec(root=self.dest)):
                self.assertEqual(verify(self.source)["status"],"PASS")
                self.assertIn("SOURCE_ORIGINAL_UNAVAILABLE",verify(self.source,sources=bad)["unverified_reasons"])
            with saved_run_sources([self.source],bad):
                self.assertIn("SOURCE_ORIGINAL_UNAVAILABLE",verify(self.source)["unverified_reasons"])
        self.assertEqual(attempts,[])

    def test_D_offline_checkout_and_raw_sources(self):
        snapshot=self.output/"historical-source"
        self.assertTrue(self.child["startup_guard"])
        self.assertEqual(Path(self.child["git_dir"]),ROOT/".git")
        self.assertEqual(Path(self.child["git_work_tree"]),snapshot)
        self.assertNotIn(str(HOME),self.child["sys_path"])
        self.assertNotEqual(self.ticket["checkout"],REVISION)
        self.assertFalse(self.output.is_relative_to(ROOT))
        self.assertEqual(read_json(self.source/"manifest.json")["git_commit"],self.ticket["checkout"])
        for name,expected in self.ticket["sources"].items():
            blob=subprocess.check_output(["git","-C",str(ROOT),"show",REVISION+":"+name])
            self.assertEqual(sha(blob),expected)
            self.assertEqual((snapshot/name).read_bytes(),blob)

    def test_B6_readonly_entrypoints(self):
        before=fingerprints(self.first)
        v=verify(self.first,sources=self.root)
        self.assertEqual(v,audit(self.first,sources=self.root)["integrity"])
        self.assertEqual(v,evaluate(self.first,self.dest/"eval",sources=self.root)["integrity"])
        with self.assertRaises(ValueError): evaluate(self.first,self.dest/"eval",sources=self.root)
        self.assertEqual(before,fingerprints(self.first))
