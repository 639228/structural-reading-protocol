"""Phase 1b offline acceptance. Each independent mutation has its own recorded outcome."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import CodeType, FunctionType
import unittest
from unittest.mock import patch
from uuid import uuid4

from obs import provenance as prov
from obs.events import encoded, read_json, write_json
from obs.evaluation import replay_gate
from obs.legacy_profile import FIRST
from obs.persisted import Proof
from obs.relocation import SourceSpec
from obs.source_loader import EXPECTED, ROOT, sha
from obs.synthetic_replay import record_synthetic_rebuild, METHODS

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HOME/"tests_unit1"))
import test_unit1 as unit


def sums(root):
    return {p.relative_to(root).as_posix():sha(p.read_bytes()) for p in root.rglob("*") if p.is_file()}


class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(os.environ["B1_BASE"])
        cls.logs = Path(os.environ["B1_LOGS"])
        cls.meta = read_json(cls.logs/"environment.json")
        cls.receipt = read_json(cls.base/"custodian/receipt.json")
        cls.expected = cls.receipt["sha256"]
        cls.catalog = read_json(cls.base/"catalog.json")
        cls.producer = cls.base/"producer/o"

    def setUp(self):
        self.work = self.base/"counterexamples"/self._testMethodName
        self.work.mkdir(parents=True)
        self.moved = self.base/"moved"
        self.root = self.work/"bundle"
        shutil.copytree(self.moved,self.root)
        self.manifest = self.root/"records/final-proof.json"
        self.final = read_json(self.manifest)
        self.mapping = self.root/"map.json"
        self.locations = read_json(self.mapping)
        for key in self.locations["roots"]:
            self.locations["roots"][key] = str(self.root/key)
        write_json(self.mapping,self.locations)
        self.orig = "original/frozen-A"
        self.synth = {r["scenario"]:key for key,r in self.final["members"].items() if "scenario" in r}
        self.case_number = 0

    def mapped(self,key):
        item = next(r for r in self.locations["locations"] if r["id"]==key)
        return Path(self.locations["roots"][item["root"]])/item["relative"]

    def log(self,label,details):
        self.case_number += 1
        path=self.logs/"cases"/self._testMethodName
        path.mkdir(parents=True,exist_ok=True)
        write_json(path/(str(self.case_number).zfill(2)+"-"+label+".json"),details)

    def cli(self,label,expected_code,expect_calls,*,key=None,options=None,run=None,script=None,
            expected_detail=None,norm=None,output=None,late_args=()):
        key=key or self.orig
        run=run or self.mapped(key)
        output=output or self.work/("result-"+label)
        args={"--output":str(output),"--replay-gate-commit":prov.REVISION,"--proof-manifest":str(self.manifest),
              "--expected-proof-sha256":self.expected,"--execution-id":self.receipt["execution_id"],
              "--target-id":key,"--proof-map":str(self.mapping),"--source-root":str(self.base/"relocated-runtime")}
        args.update(options or {})
        argv=["evaluate",str(run)]
        for option,value in args.items():
            if value is not None:argv.extend([option,value])
        argv.extend(late_args)
        trace=self.work/("trace-"+label+".json")
        env=dict(os.environ,COMPARE_TRACE=str(trace),PROOF_DENY=str(self.base/"producer"),
                 OBS_GUARD_LOG=str(self.work/("blocked-"+label+".txt")),PROOF_OLD_RUNTIME=str(ROOT/"runtime"))
        if label=="different-root":env["PROOF_FIRST_LOCATION"]=str(self.root/"originals")
        before=sums(self.root)
        originals = self.base / "relocated-runtime"
        original_before = sums(originals)
        command=[sys.executable,"-B"]+(["-c",script] if script else ["-m","obs.cli"])+argv
        proc=subprocess.run(command,env=env,cwd=HOME,capture_output=True)
        obs=read_json(trace)
        response=json.loads(proc.stdout.decode("utf8"))
        evidence={"argv":argv,"returncode":proc.returncode,"response":response,"observation":obs,
                  "expected_code":expected_code,"expected_calls":expect_calls,"issuer_pid":self.meta["issuer_pid"],
                  "issuer_exit_ns":self.meta["issuer_finished_ns"],"protected_equal":before==sums(self.root),
                  "stdout":proc.stdout.decode("utf8"),"stderr":proc.stderr.decode("utf8"),
                  "trust_sha256":self.expected,"original_access_attempts":Path(env["OBS_GUARD_LOG"]).exists()}
        original_after = sums(originals)
        evidence["regulatory_originals"] = {
            "directory": str(originals), "supplied_root": args.get("--source-root"),
            "before": original_before, "after": original_after,
        }
        self.log(label,evidence)
        self.assertEqual(original_before, dict(EXPECTED.values()))
        self.assertEqual(original_after, original_before)
        self.assertEqual(proc.returncode,expected_code,response)
        self.assertEqual(response["exit_code"],expected_code)
        self.assertEqual(len(obs["calls"]),expect_calls,response)
        self.assertEqual(obs["routes"],[])
        self.assertEqual(response["compared"],bool(expect_calls))
        self.assertEqual("actual_output" in response["historical_replay"],bool(expect_calls))
        self.assertTrue(evidence["protected_equal"])
        self.assertFalse(evidence["original_access_attempts"])
        self.assertNotEqual(obs["pid"],self.meta["issuer_pid"])
        self.assertGreater(obs["started_ns"],self.meta["issuer_finished_ns"])
        self.assertEqual(read_json(self.base/"custodian/receipt.json")["sha256"],self.expected)
        if expected_detail:self.assertIn(expected_detail,response["diagnostic"])
        if norm:self.assertEqual(response["normative_assessment"]["necessity"]["verdict"],norm)
        return response

    def legacy(self,label,run,expect_status,calls):
        actual=[]
        def profile(frame,event,arg):
            if event=="call" and frame.f_code.co_filename=="<pinned-historical-gate>" and frame.f_code.co_name=="external_gate":
                if frame.f_globals["external_gate"].__code__ is frame.f_code and frame.f_back.f_code.co_name=="_compare":
                    actual.append(frame.f_code.co_name)
        sys.setprofile(profile)
        try:result=replay_gate(run,prov.REVISION)
        finally:sys.setprofile(None)
        self.log(label,{"source":str(run),"expected":expect_status,"observed":actual,"result":result})
        self.assertEqual(result["status"],expect_status)
        self.assertEqual(len(actual),calls)
        self.assertEqual("actual_output" in result,bool(calls))
        return result

    def test_P1b01_unknown_checkout(self):
        row=next(x for x in self.catalog if x["role"]=="case-A" and x["allowed"])
        original=Path(row["provided"])
        self.legacy("control",original,"PASS",1)
        for i,revision in enumerate(["f"*40,"1"*40,self.meta["checkout"]]):
            run=self.work/str(i)/"group"/"case-A"
            shutil.copytree(original,run)
            m=read_json(run/"manifest.json");m["git_commit"]=revision;write_json(run/"manifest.json",m)
            p=read_json(original.parent/"preflight.json");p["head"]=revision;write_json(run.parent/"preflight.json",p)
            write_json(run.parent.parent/"historical-result.json",{"revision":prov.REVISION,"successful":True})
            self.assertEqual(self.legacy(str(i),run,"UNCONFIRMED",0)["reason_code"],"HISTORICAL_CODE_IDENTITY_UNCONFIRMED")

    def test_P1b02_all_reviewed_pairs(self):
        self.assertEqual(len(self.catalog),23)
        for i,row in enumerate(self.catalog):
            r=self.legacy(str(i),Path(row["provided"]),row["expected"],int(row["allowed"]))
            if row["allowed"]:
                self.assertEqual(r["implementation_identity"]["sha256"],row["record_sha"])
                self.assertEqual(r["implementation_identity"]["role"],row["identity"]["role"])
                if row["role"].startswith("test_"):self.assertFalse(r["implementation_identity"]["historically_generated"])
                if row["identity"].get("reuse_kind"):self.assertEqual(r["implementation_identity"]["newly_executed_tests"],0)

    def test_P1b02_and_10_wrong_levels(self):
        for label in ("case-A","frozen-A"):
            row=next(x for x in self.catalog if x["allowed"] and x["role"]==label)
            original=Path(row["provided"])
            run=self.work/label/"group"/label
            shutil.copytree(original,run)
            first=label=="case-A"
            name="preflight.json" if first else "historical-result.json"
            correct=run.parent/name if first else run.parent.parent/name
            wrong=run.parent.parent/name if first else run.parent/name
            shutil.copyfile(original.parent/name if first else original.parent.parent/name,wrong)
            self.legacy(label+"-other-level",run,"UNCONFIRMED",0)
            correct.write_bytes(wrong.read_bytes()+b" ")
            self.legacy(label+"-bad-at-correct-level",run,"UNCONFIRMED",0)

    def test_P1b03_separate_process(self):
        for name in ("frozen-A","frozen-B"):
            r=self.cli(name,0,1,key="original/"+name)
            self.assertEqual(r["historical_replay"]["scope"],"GATE_ONLY")
            self.assertEqual(r["integrity"]["status"],"PASS")

    def test_P1b04_relocated(self):
        old=self.mapped(self.orig)
        moved=self.work/"other-root"
        shutil.copytree(old,moved/"renamed")
        self.locations["roots"]["different"]=str(moved)
        row=next(x for x in self.locations["locations"] if x["id"]==self.orig)
        row.update(root="different",relative="renamed")
        del self.locations["roots"]["originals"]
        self.locations["locations"]=[item for item in self.locations["locations"] if item["root"]!="originals"]
        write_json(self.mapping,self.locations)
        self.cli("different-root",0,1,norm="VIOLATION")

    def test_P1b05_anchor_and_arguments(self):
        self.cli("control",0,1)
        for label,param,value in (("missing","--expected-proof-sha256",None),("empty","--expected-proof-sha256",""),
            ("bad-hex","--expected-proof-sha256","abc"),("missing-map","--proof-map",None),
            ("missing-revision","--replay-gate-commit",None),("missing-originals","--source-root",None)):
            self.cli(label,2,0,options={param:value})
        self.cli("parser",2,0,late_args=["--source-map",str(self.mapping)])
        self.cli("wrong-anchor",4,0,options={"--expected-proof-sha256":"0"*64},expected_detail="ANCHOR_MISMATCH")

    def test_P1b06_consistent_rewrite(self):
        child=self.mapped("child-observations.json")
        changed=read_json(child);changed["runs"]["frozen-A"].pop(1);write_json(child,changed)
        ledger=self.mapped("ledger");body=read_json(ledger);body["records"][child.name]=sha(child.read_bytes())
        write_json(ledger,body)
        self.cli("ledger-only",4,0,expected_detail="LEDGER_DIGEST_MISMATCH")
        self.final["ledger_sha256"]=sha(ledger.read_bytes())
        for key in self.synth.values():
            path=self.mapped("derivation/"+key)
            d=read_json(path);d["source_identity"]["ledger_sha256"]=self.final["ledger_sha256"]
            write_json(path,d);self.final["members"][key]["record_sha256"]=sha(path.read_bytes())
        write_json(self.manifest,self.final)
        self.cli("whole-graph",4,0,expected_detail="ANCHOR_MISMATCH")

    def test_P1b07_synthetic(self):
        for scenario,verdict in (("AU03","VIOLATION"),("AU04","UNCONFIRMED")):
            r=self.cli(scenario,5,1,key=self.synth[scenario],norm=verdict)
            self.assertEqual(r["integrity"]["status"],"PASS")
            replay=r["historical_replay"]
            self.assertEqual((replay["status"],replay["reason_code"]),("FAIL","EXACT_GATE_OUTPUT_COMPARISON"))
            ident=replay["implementation_identity"]
            self.assertEqual(ident["kind"],"SYNTHETIC_INPUT_COMPARISON")
            self.assertFalse(ident["historically_generated"])

    def test_P1b08_derivation(self):
        key=self.synth["AU03"];path=self.mapped("derivation/"+key)
        good=path.read_bytes()
        path.write_bytes(good+b" ")
        self.cli("changed",4,0,key=key,expected_detail="DERIVATION_DIGEST_MISMATCH")
        path.write_bytes(self.mapped("derivation/"+self.synth["AU04"]).read_bytes())
        self.cli("reused",4,0,key=key,expected_detail="DERIVATION_DIGEST_MISMATCH")
        path.unlink()
        self.cli("missing",4,0,key=key)
        path.write_bytes(good)
        (path.parent/"derivation-unissued.json").write_bytes(good)
        self.cli("unissued",4,0,options={"--target-id":"synthetic/"+("0"*32)},expected_detail="NOT_ISSUED")
        bad=read_json(path);bad["generator"]="unregistered"
        write_json(path,bad);self.final["members"][key]["record_sha256"]=sha(path.read_bytes())
        write_json(self.manifest,self.final)
        self.cli("rehashed",4,0,key=key,expected_detail="ANCHOR_MISMATCH")

    def test_P1b08_09_reissue_before_generator(self):
        source=self.producer/"historical-runs/frozen-A"
        code=next(n for n in getattr(unit.IndependentAudit,METHODS["AU03"]).__code__.co_consts
                  if isinstance(n,CodeType) and n.co_name=="mutate")
        mutate=FunctionType(code,vars(unit))
        target=self.work/"issued-target"
        digest=self.expected
        with prov.session(self.producer,self.final["ledger_sha256"]):
            def issue(t,ident,generator):
                return record_synthetic_rebuild(source=source,target=t,rebuild=generator,mutate=mutate,
                                               scenario="AU03",issuance_id=ident)
            _,d=issue(target,"1"*32,unit.rebuild);self.assertTrue(d)
            result=replay_gate(target,prov.REVISION,synthetic_derivation=d)
            self.assertEqual(result["status"],"FAIL")
            state=prov._active.get()[2]
            record=state[target][0]
            def snapshot():return (sums(target),record.read_bytes(),dict(state),dict(state.ids),dict(state.confirmed),set(state.pending))
            before=snapshot()
            for label,t,ident in (("different-id",target,"2"*32),("same-id",self.work/"new","1"*32),
                                 ("alias",target.parent/"unused"/".."/target.name,"3"*32)):
                with patch.object(unit,"rebuild",wraps=unit.rebuild) as observed:
                    with self.assertRaisesRegex(ValueError,"ISSUANCE_ALREADY_EXISTS"):issue(t,ident,observed)
                    self.assertEqual(observed.call_count,0)
                self.assertEqual(snapshot(),before)
                self.log(label,{"rebuild_calls":0,"state_and_files_unchanged":True,"target_sha":prov.files_digest(target),
                                "record_sha":sha(record.read_bytes()),"trusted_sha":digest})

        # The measured-only reuse route has no issuance rights and must never call the generator on this target.
        with prov.session(self.producer,None), patch.object(unit,"rebuild",wraps=unit.rebuild) as observed:
            with self.assertRaisesRegex(ValueError,"ISSUANCE_ALREADY_EXISTS"):
                issue(target,"4"*32,observed)
            self.assertEqual(observed.call_count,0)
        self.assertEqual(snapshot(),before)
        self.log("inactive-reuse",{"rebuild_calls":0,"state_and_files_unchanged":True})

    def test_P1b09_map_and_binding(self):
        key=self.synth["AU03"]
        self.cli("foreign-execution",4,0,options={"--execution-id":"0"*32})
        self.cli("wrong-role",4,0,options={"--target-id":key},expected_detail="RUN_BINDING_MISMATCH")
        orig=copy.deepcopy(self.locations)
        for label in ("duplicate-id","duplicate-physical","traversal","unmapped","wrong-target","absolute","junction"):
            cfg=copy.deepcopy(orig)
            row=next(r for r in cfg["locations"] if r["id"]==key)
            if label=="duplicate-id":cfg["locations"].append(row)
            if label=="duplicate-physical":cfg["locations"].append({**row,"id":"different"})
            if label=="traversal":row["relative"]="../targets/"+row["relative"]
            if label=="unmapped":cfg["locations"].remove(row)
            if label=="absolute":row["relative"]=str(self.mapped(key))
            if label=="wrong-target":
                other=next(r for r in cfg["locations"] if r["id"]==self.synth["AU04"])
                row["relative"],other["relative"]=other["relative"],row["relative"]
            if label=="junction":
                link=self.root/"targets/exit"
                subprocess.run(["cmd","/d","/c","mklink","/J",str(link),str(self.root/"originals")],
                               capture_output=True,check=True)
                row["relative"]="exit/frozen-A"
            write_json(self.mapping,cfg);self.cli(label,4,0,key=key)
        self.mapping.write_bytes(encoded(orig).replace(b'"roots":',b'"roots":{},"roots":',1))
        self.cli("duplicate-key",4,0)
        write_json(self.mapping,orig)
        source=self.mapped(self.orig);gate=source/"manifest.json"
        gate.write_bytes(gate.read_bytes()+b" ")
        self.cli("bad-source-fingerprint",4,0,key=key,expected_detail="RUN_BINDING_MISMATCH")

    def test_P1b10_no_fallback(self):
        row=next(x for x in self.catalog if x["allowed"] and x["role"]=="case-A")
        old=Path(row["provided"])
        self.legacy("legacy-control",old,"PASS",1)
        self.cli("valid-legacy-bad-anchor",4,0,run=old,options={"--expected-proof-sha256":"a"*64},
                 expected_detail="ANCHOR_MISMATCH")
        self.cli("no-default-run-search",4,0,run="case-A",options={"--expected-proof-sha256":"a"*64})
        script="import sys;from obs.provenance import session;from obs.cli import main;from pathlib import Path;"+ \
               "ctx=session(Path.cwd(),'0'*64);ctx.__enter__();sys.exit(main(sys.argv[1:]))"
        self.cli("active-context",4,0,script=script,options={"--expected-proof-sha256":"b"*64})
        proof=Proof(str(self.manifest),self.expected,self.receipt["execution_id"],self.orig,str(self.mapping))
        invalid=replay_gate(self.mapped(self.orig),prov.REVISION,persisted=proof,synthetic_derivation={},
                            sources=SourceSpec(root=ROOT/"runtime"))
        self.assertFalse(invalid["compared"]);self.assertEqual(invalid["diagnostic"],"PROOF_CONFIGURATION")
        self.log("conflicting-function-input",invalid)

    def test_P1b10_live_and_functions(self):
        from obs.evaluation import evaluate
        from obs.relocation import saved_run_sources
        source=self.producer/"historical-runs/frozen-A"
        spec=SourceSpec(root=self.base/"relocated-runtime")
        proof=Proof(str(self.manifest),"0"*64,self.receipt["execution_id"],self.orig,str(self.mapping))
        with prov.session(self.producer,self.final["ledger_sha256"]), saved_run_sources([source],spec):
            self.legacy("live-control",source,"PASS",1)
            with patch("obs.provenance.required_identity",side_effect=AssertionError("live fallback")), \
                 patch("obs.evaluation.historical_code_identity",side_effect=AssertionError("legacy fallback")), \
                 patch("obs.persisted.audit",side_effect=AssertionError("audit before anchor")):
                r=replay_gate(source,prov.REVISION,persisted=proof,sources=spec)
                self.assertEqual(r["diagnostic"],"ANCHOR_MISMATCH")
                self.log("direct-function-negative",r)
                assessment=evaluate(source,self.work/"no-write",prov.REVISION,persisted=proof,sources=spec)
                self.assertEqual(assessment["exit_code"],4)
                self.assertFalse((self.work/"no-write").exists())
        good=Proof(str(self.manifest),self.expected,self.receipt["execution_id"],self.orig,str(self.mapping))
        result=replay_gate(self.mapped(self.orig),prov.REVISION,persisted=good,sources=spec)
        self.assertTrue(result["compared"])
        self.assertEqual(result["status"],"PASS")
        self.log("direct-function-positive",result)

    def test_P1b11_readonly_exit_codes(self):
        self.cli("success",0,1)
        self.cli("missing-original",3,0,options={"--source-root":str(self.work/"missing")})
        self.cli("occupied",2,0,output=self.work/"result-success",expected_detail="OUTPUT_COLLISION")
        self.cli("within-target",2,0,output=self.mapped(self.orig)/"assessment",expected_detail="OUTPUT_COLLISION")
        self.cli("within-records",2,0,output=self.root/"records"/"result",expected_detail="OUTPUT_COLLISION")
        script="import sys;from unittest.mock import patch;from obs.cli import main;"+ \
               "p=patch('obs.evaluation._compare',side_effect=RuntimeError('test fault before gate'));p.start();sys.exit(main(sys.argv[1:]))"
        self.cli("runtime-error",6,0,script=script,expected_detail="RuntimeError")
