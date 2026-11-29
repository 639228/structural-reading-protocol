"""Owner-supplied offline controls. Inputs and observations are scoped to one strict trial."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

import fixed_supply as fixed
from obs import provenance
from obs.evaluation import replay_gate
from obs.persisted import Proof
from obs.relocation import SourceSpec
from unit1_check import reuse_history

def read(path):
    return json.loads(path.read_bytes())


class FixedMaterials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(os.environ["B1_BASE"])
        cls.repo = Path(os.environ["C_PUBLIC"])
        cls.home = Path(__file__).resolve().parents[1]
        cls.bundle = Path(os.environ["C_BUNDLE"])
        cls.anchor = os.environ["C_EXPECTED"]
        cls.fresh = cls.base/"producer/o"
        cls.manifest = read(cls.bundle/"manifest.json")
        cls.gate = next(row["git_blob"] for row in cls.manifest["roles"]
                        if row["role"]=="V-source" and row["path"].endswith("/obs/gate.py"))
        cls.work = cls.base/"c-tests"
        cls.work.mkdir()
        cls.cases = cls.base/"verifier-logs/cases"

    def setUp(self):
        self.dir = self.work/self._testMethodName
        self.dir.mkdir()

    def observe(self,label,**values):
        with Path(os.environ["C_TEST_LOG"]).open("a",encoding="utf8") as f:
            f.write(json.dumps(dict(test=self.id(),control=label,**values),ensure_ascii=False)+"\n")

    def bundle_copy(self,label):
        path=self.dir/label
        shutil.copytree(self.bundle,path)
        return path

    def ctx(self,bundle,anchor,record):
        return fixed.supply(self.repo,mode="explicit",bundle=bundle,expected_sha=anchor,
                            scratch=self.dir,record=record)

    def denied(self,label,path,reason,anchor=None):
        state={};calls=[]
        def observer(frame,event,arg):
            if event=="call" and frame.f_code.co_name in {"historical_suite","_compare","run_child"}:
                calls.append(frame.f_code.co_name)
        saved=sys.getprofile();sys.setprofile(observer)
        try:
            with self.assertRaises(fixed.SupplyError) as error:
                with self.ctx(path,self.anchor if anchor is None else anchor,state):
                    self.fail("consumer reached")
        finally:
            sys.setprofile(saved)
        self.assertEqual(str(error.exception),reason)
        self.assertFalse(state["ready"]);self.assertEqual(calls,[])
        self.observe(label,diagnostic=reason,consumer_started=False,observed=calls)

    def mutate_doc(self,label,change,reason):
        path=self.bundle_copy(label);doc=read(path/"manifest.json")
        change(doc)
        data=json.dumps(doc).encode();(path/"manifest.json").write_bytes(data)
        self.denied(label,path,reason,fixed.sha(data))

    def test_C01_offline_session(self):
        state={}
        fixed.unavailable(self.repo,fixed.clean_env())
        with self.ctx(self.bundle,self.anchor,state) as env:
            self.assertEqual(fixed.git(self.repo,env,"rev-parse","HEAD").stdout.strip().decode(),fixed.M)
            self.assertTrue(fixed.git(self.repo,env,"show",fixed.V+":experiments/execution-observatory/obs/gate.py").stdout)
            self.assertEqual(state["supplied"],321)
        self.assertEqual(state["permanent_before"],state["permanent_after"])
        self.assertEqual(state["store_before"],state["store_after"])
        self.observe("public-before-supplied-released",**state)

    def test_C02_changed_gate(self):
        p=self.bundle_copy("changed");gate=p/"objects"/self.gate
        data=gate.read_bytes();gate.write_bytes(data[:-1]+bytes([data[-1]^1]))
        self.denied("one-byte",p,"OBJECT_BYTES")

    def test_C03_exact_members(self):
        for label in ("missing","extra","duplicate","alias"):
            p=self.bundle_copy(label);obj=p/"objects"/self.gate
            if label=="missing":
                obj.unlink();reason="MISSING_MEMBER"
            elif label=="extra":
                (p/"objects"/("f"*40)).write_bytes(b"x");reason="EXTRA_MEMBER"
            elif label=="alias":
                obj.rename(p/"objects"/self.gate.upper());reason="EXTRA_MEMBER"
            else:
                data=(p/"manifest.json").read_bytes().replace(b'"schema":',b'"schema":"dup","schema":',1)
                (p/"manifest.json").write_bytes(data)
                self.denied(label,p,"DUPLICATE_KEY",fixed.sha(data));continue
            self.denied(label,p,reason)

    def test_C04_revision_and_role(self):
        for key,value in [("role","X-mixed"),("revision",fixed.M)]:
            self.mutate_doc(key,lambda doc:doc["roles"][0].update({key:value}),"REVISION_PATH_ROLE")

    def test_C05_independent_anchor(self):
        self.denied("absent",self.bundle,"MISSING_MATERIAL_ANCHOR","")
        self.denied("wrong",self.bundle,"MATERIAL_ANCHOR_MISMATCH","0"*64)
        p=self.bundle_copy("combined")
        doc=read(p/"manifest.json");data=b"changed"
        (p/"objects"/self.gate).write_bytes(data)
        doc["objects"][self.gate].update(size=len(data),sha256=fixed.sha(data))
        (p/"manifest.json").write_text(json.dumps(doc),encoding="utf8")
        self.denied("consistent-replacement",p,"MATERIAL_ANCHOR_MISMATCH")

    def test_C06_membership(self):
        for field,value in [("mode","100755"),("git_blob","0"*40),("path","unregistered"),
                            ("revision",fixed.M)]:
            self.mutate_doc(field,lambda d:d["roles"][0].update({field:value}),"REVISION_PATH_ROLE")
        p=self.bundle_copy("blob-alone")
        for obj in (p/"objects").iterdir():
            if obj.name!=self.gate:obj.unlink()
        self.denied("blob-without-tree",p,"MISSING_MEMBER")

    def test_C07_no_fallback(self):
        p=self.bundle_copy("bad");(p/"objects"/self.gate).unlink()
        with patch.dict(os.environ,{"GIT_ALTERNATE_OBJECT_DIRECTORIES":str(self.bundle/"objects"),
                                    "GIT_DIR":str(self.home.parents[1]/".git")}):
            self.denied("healthy-other-mode",p,"MISSING_MEMBER")
            self.assertNotIn("GIT_DIR",fixed.clean_env())
            self.assertNotIn("GIT_ALTERNATE_OBJECT_DIRECTORIES",fixed.clean_env())
        state={}
        with self.assertRaisesRegex(fixed.SupplyError,"MODE_CONFLICT"):
            with fixed.supply(self.repo,mode="development",bundle=p,record=state):
                self.fail("implicit fallback")
        self.observe("reverse-mode-conflict",ready=state["ready"])

    def test_C08_reuse_five_product_controls(self):
        expected=fixed.pinned_sources()
        self.assertEqual(len(expected),65)
        source=self.dir/"reference";shutil.copytree(self.fresh/"historical-source",source/"historical-source")
        shutil.copytree(self.fresh/"historical-runs",source/"historical-runs")
        for n in ("historical-tests.txt","historical-process.txt"):shutil.copyfile(self.fresh/n,source/n)
        original=read(self.fresh/"historical-result.json")
        self.assertEqual(original["execution_kind"],"NEW_EXECUTION")
        self.assertEqual(original["newly_executed_tests"],103)
        first=next(iter(expected))
        for label,reason in [("correct",None),("missing","HISTORICAL_SOURCE_MISSING"),("empty","HISTORICAL_SOURCE_MISSING"),
                             ("extra","HISTORICAL_SOURCE_EXTRA"),("wrong","HISTORICAL_EXPECTATION_MISMATCH")]:
            doc=copy.deepcopy(original);entries=doc["source_sha256"]
            if label=="missing":del entries[first]
            if label=="empty":entries.clear()
            if label=="extra":entries["unknown"]="0"*64
            if label=="wrong":entries[first]="0"*64
            (source/"historical-result.json").write_text(json.dumps(doc),encoding="utf8")
            before=fixed.files(source);out=self.dir/label;out.mkdir()
            calls=[]
            def watch(frame,event,arg):
                if event=="call" and (frame.f_code in (provenance.FreshLaunch.__init__.__code__,
                      provenance.FreshLaunch.bind.__code__,provenance.seal.__code__) or frame.f_code.co_name=="historical_suite"):
                    calls.append(frame.f_code.co_name)
            prev=sys.getprofile();sys.setprofile(watch)
            try:
                if reason:
                    with self.assertRaisesRegex(ValueError,"^"+reason+"$"):reuse_history(source,out)
                    self.assertEqual(list(out.iterdir()),[])
                else:
                    value=reuse_history(source,out)
                    self.assertEqual((value["execution_kind"],value["newly_executed_tests"]),("REUSED",0))
                    self.assertFalse((out/"execution-ledger.json").exists())
            finally:sys.setprofile(prev)
            self.assertEqual(before,fixed.files(source));self.assertEqual(calls,[])
            self.observe(label,diagnostic=reason or "REUSED",new_execution_or_issue=calls,files=sorted(p.name for p in out.iterdir()),original_unchanged=True)

    def test_C09_legacy_and_H1(self):
        rows=[read(p) for p in (self.cases/"test_P1b02_all_reviewed_pairs").glob("*.json")]
        self.assertEqual((len(rows),sum(len(r["observed"]) for r in rows)),(23,9))
        self.assertEqual(sum(r["result"]["status"]=="UNCONFIRMED" for r in rows),14)
        h1=next(r["git_blob"] for r in self.manifest["roles"] if r["role"]=="B-H1")
        p=self.bundle_copy("H1-absent");(p/"objects"/h1).unlink()
        self.denied("missing-H1",p,"MISSING_MEMBER")
        self.observe("23-real-comparisons",allowed=9,excluded=14)

    def test_C10_load_call_return(self):
        child=read(self.fresh/"child-observations.json")
        for name,actions in child["runs"].items():
            self.assertIn(["gate","call"],actions)
            self.assertEqual(sum(a[:2]==["gate","returned"] for a in actions),1)
            self.observe(name,actions=[a[:2] for a in actions])
        self.assertIn("obs.gate",child["loaded"])
        self.assertTrue(any(x["action"]=="mixed-controller-run" for x in child["legacy_exceptions"]))

    def test_C11_baseline(self):
        from protection import ProtectedFiles
        guard=ProtectedFiles()
        before=guard.snapshot();self.assertEqual(len(before),39)
        self.assertEqual(guard.evaluate(before,before)["baseline_match"]["status"],"PASS")
        path=next(iter(before));bad=copy.deepcopy(before);bad[path]["sha256"]="0"*64
        r=guard.evaluate(bad,bad)
        self.assertEqual(r["baseline_match"]["status"],"FAIL")
        self.assertEqual(r["runtime_immutability"]["status"],"PASS")
        for label in ("M-baseline","missing","extra"):
            def change(doc):
                row=next(r for r in doc["roles"] if r["role"]=="Z-baseline")
                if label=="M-baseline":row["revision"]=fixed.M
                if label=="missing":doc["roles"].remove(row)
                if label=="extra":doc["roles"].append(dict(row,path="unexpected"))
            self.mutate_doc(label,change,"REVISION_PATH_ROLE")
        self.observe("changed-but-stable-baseline",baseline="FAIL",immutability="PASS")

    def test_C12_tree_cases(self):
        Z=fixed.PRIVATE[-1];repo=self.home.parents[1]
        def output(*args):return subprocess.check_output(["git","-C",str(repo),*args])
        self.assertEqual(output("rev-parse",Z+"^").decode().strip(),fixed.M)
        self.assertEqual(len(output("ls-tree","-rz","--name-only",Z).split(b"\0"))-1,473)
        self.assertEqual(len(output("diff-tree","--no-commit-id","--name-only","-r","-z",fixed.M,Z).split(b"\0"))-1,434)
        cases=[r for r in self.manifest["roles"] if r["role"]=="Z-comparison" and "/smoke-" in r["path"]]
        self.assertEqual(len(cases),16)
        for r in cases:self.assertEqual(fixed.sha(output("show",Z+":"+r["path"])),self.manifest["objects"][r["git_blob"]]["sha256"])
        self.mutate_doc("case-exchange",lambda d:d["roles"][-2].update(git_blob=self.gate),"REVISION_PATH_ROLE")
        self.mutate_doc("different-parent",lambda d:d["roles"][-2].update(revision=fixed.M),"REVISION_PATH_ROLE")
        self.observe("actual-parent-and-tree",files=473,changes=434,case_blobs=16)

    def test_C13_material_anchor_is_not_proof_anchor(self):
        moved=self.base/"moved";target=moved/"originals/frozen-A"
        receipt=read(self.base/"custodian/receipt.json")
        for label,anchor in [("proof",receipt["sha256"]),("material",self.anchor)]:
            proof=Proof(str(moved/"records/final-proof.json"),anchor,receipt["execution_id"],"original/frozen-A",str(moved/"map.json"))
            r=replay_gate(target,fixed.V,persisted=proof,sources=SourceSpec(root=self.base/"relocated-runtime"))
            self.assertEqual(r["compared"],label=="proof")
            if label=="material":self.assertEqual(r["diagnostic"],"ANCHOR_MISMATCH")
            self.observe(label,compared=r["compared"],reason=r["reason_code"])

    def test_C14_post_comparison(self):
        rows=[read(p) for p in self.cases.rglob("*.json")]
        found=[]
        for r in rows:
            if r.get("expected_code")==6 and "observation" in r:
                count=len(r["observation"]["calls"])
                self.assertEqual(count,len(r["observation"]["normal_returns"]))
                self.assertEqual(r["response"]["compared"],bool(count))
                self.assertTrue(r["protected_equal"])
                found.append(count)
        self.assertIn(0,found);self.assertGreaterEqual(found.count(1),3)
        self.observe("pre-and-post-faults",observed_gate_counts=found)

    def test_C15_physical_boundary(self):
        for label in ("pack","nested","junction"):
            p=self.bundle_copy(label)
            if label=="junction":
                target=self.dir/"outside";target.mkdir()
                subprocess.run(["cmd","/d","/c","mklink","/J",str(p/"unreviewed"),str(target)],capture_output=True,check=True)
                reason="LINK_BOUNDARY"
            else:
                (p/"objects"/label).mkdir()
                (p/"objects"/label/"extra").write_bytes(b"unreviewed")
                reason="UNEXPECTED_DIRECTORY"
            self.denied(label,p,reason)
        self.denied("dotdot",self.bundle/"objects"/"..","INVALID_LOCATION")

class DevelopmentHead(unittest.TestCase):
    """Run against real, isolated commit objects after the mode's 498-test suite."""

    def test_CF1_development_admission(self):
        import zlib

        base = Path(os.environ["CF1_FIXTURE"])
        expected = read(base / "fixture.json")
        repo = base / "probe"
        dot = repo / ".git"
        dot.mkdir(parents=True)
        (dot / "refs").mkdir()
        (dot / "info").mkdir()
        (dot / "config").write_text("[core]\nrepositoryformatversion = 0\nbare = false\n", encoding="ascii")
        for member in (base / "commits").iterdir():
            data = member.read_bytes()
            self.assertEqual(hashlib.sha1(b"commit " + str(len(data)).encode() + b"\0" + data).hexdigest(), member.name)
            path = dot / "objects" / member.name[:2] / member.name[2:]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(zlib.compress(b"commit " + str(len(data)).encode() + b"\0" + data))

        def probe(label, head, reason=None, git_error=False):
            (dot / "HEAD").write_text(head + "\n", encoding="ascii")
            state = {}
            consumers = []
            diagnostic = None
            rc = None
            try:
                with fixed.supply(repo, mode="development", record=state) as env:
                    consumers.append(fixed.git(repo, env, "rev-parse", "HEAD").stdout.decode().strip())
            except fixed.SupplyError as exc:
                diagnostic = str(exc)
            except subprocess.CalledProcessError as exc:
                self.assertIn("merge-base", exc.cmd)
                self.assertNotIn(exc.returncode, (0, 1))
                rc = exc.returncode
                diagnostic = "ANCESTRY_GIT_ERROR"

            with (base / "controls.jsonl").open("a", encoding="utf8") as stream:
                stream.write(json.dumps(dict(control=label, head=head, record=state, reason=diagnostic,
                                             git_error_exit=rc, consumer_heads=consumers)) + "\n")
            self.assertEqual(diagnostic, reason)
            self.assertEqual(rc is not None, git_error)
            self.assertEqual(consumers, [] if reason else [head])
            self.assertEqual(state["ready"], reason is None)
            if reason is None:
                self.assertEqual(state["checkout"], head)
                self.assertEqual(state["baseline"], fixed.PRIVATE[0])
                self.assertEqual(state["available_commits"], expected["required"])

        head = fixed.PRIVATE[0]
        probe("accepted-baseline", head)
        probe("actual-child", expected["child"])
        probe("public-M", fixed.M, "DEVELOPMENT_NOT_DESCENDANT")
        for role, oid in expected["required"].items():
            path = dot / "objects" / oid[:2] / oid[2:]
            data = path.read_bytes()
            path.unlink()
            try:
                probe("missing-" + role, head, "DEVELOPMENT_COMMIT_UNAVAILABLE:" + role)
            finally:
                path.write_bytes(data)
        # Replace is ignored for both parent and consumer. A graft file stops admission.
        replacements = dot / "refs/replace"
        replacements.mkdir()
        (replacements / fixed.M).write_text(expected["child"] + "\n", encoding="ascii")
        probe("replacement-parent", fixed.M, "DEVELOPMENT_NOT_DESCENDANT")
        (dot / "info/grafts").write_text(fixed.M + " " + head + "\n", encoding="ascii")
        probe("grafted-parent", fixed.M, "DEVELOPMENT_GRAFTS")
        (dot / "info/grafts").unlink()
        (dot / "objects" / head[:2] / head[2:]).unlink()
        probe("ancestry-command-error", expected["child"], "ANCESTRY_GIT_ERROR", git_error=True)
