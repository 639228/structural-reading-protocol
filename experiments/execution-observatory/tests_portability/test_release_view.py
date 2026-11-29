"""Task D offline controls. The driver provisions public Git and independent custody."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import fixed_supply as f
import release_view as rv


class ReleaseView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=Path(os.environ["D_FIXTURE"])
        cls.source=cls.base/"public"
        cls.receipt=json.loads((cls.base/"custody.json").read_bytes())
        cls.catalog=json.loads((cls.base/"release.json").read_bytes())

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.work=self.root/"work";self.work.mkdir()
        self.out=self.root/"out";self.out.mkdir()

    def note(self,name,**values):
        with Path(os.environ["D_LOG"]).open("a",encoding="utf8") as stream:
            stream.write(json.dumps(dict(id=self.id(),case=name,**values))+"\n")

    def git(self,repo,*args,data=None):
        return rv.invoke(repo,f.clean_env(),*args,data=data)

    def clone_fixture(self):
        repo=Path(tempfile.mkdtemp(dir=self.root))
        shutil.copytree(self.source,repo,dirs_exist_ok=True)
        return repo

    def build(self,repo,doc=None):
        state={}
        rv.construct(repo,self.root/"reader",self.root/"view",doc or self.catalog,f,state)
        return state

    def deny(self,repo,reason):
        with self.assertRaisesRegex(ValueError,"^"+reason+"$"):
            self.build(repo)
        self.assertFalse((self.root/"view").exists())
        self.note(reason,consumer_started=False)

    def test_D01_packed_clone(self):
        state=self.build(self.source)
        self.assertTrue(state["view_ready"])
        self.assertEqual(state["checkout"],f.M)
        self.assertNotEqual(state["checkout"],state["release_revision"])
        self.assertEqual(state["extra_objects"],[])
        self.assertTrue(any((self.source/".git/objects/pack").glob("*.pack")))
        self.note("clean-pack",ready=True,checkout=f.M)

    def test_D02_extra_blob_and_pack(self):
        repo=self.clone_fixture()
        oid=self.git(repo,"hash-object","-w","--stdin",data=b"selection-only").strip().decode()
        state=self.build(repo)
        self.assertEqual(state["extra_objects"],[oid])
        self.assertEqual(state["disclosure"],"NOT_EVALUATED")
        self.assertEqual(self.git(self.root/"view","cat-file","--batch-check",data=(oid+"\n").encode()).strip(),(oid+" missing").encode())
        self.note("extra-excluded",extra=1,view_accepted=True)

    def test_D02_incomplete_pack(self):
        repo=self.clone_fixture()
        pack=next((repo/".git/objects/pack").glob("*.pack"))
        pack.chmod(0o600);pack.unlink()
        with self.assertRaises(ValueError) as error:self.build(repo)
        self.assertRegex(str(error.exception),r"GIT_ERROR|PACK_PAIR")
        self.assertFalse((self.root/"view").exists())
        self.note("missing-pack",error=str(error.exception).splitlines()[0])

    def test_D03_refs(self):
        repo=self.clone_fixture();self.git(repo,"update-ref","refs/tags/unapproved",f.M)
        self.deny(repo,"UNAUTHORIZED_REFS")

    def test_D04_unapproved_revision(self):
        repo=self.clone_fixture()
        (repo/".git/HEAD").write_bytes((f.M+"\n").encode())
        self.deny(repo,"UNAUTHORIZED_REVISION")

    def test_D04_release_contract(self):
        import copy
        for key,reason in [("parents","RELEASE_PARENT_TREE"),("tree","RELEASE_PARENT_TREE"),
                           ("closure","RELEASE_CLOSURE"),("files","RELEASE_PATH_SET")]:
            doc=copy.deepcopy(self.catalog)
            if key=="parents":doc[key]=[]
            elif key=="tree":doc[key]="0"*40
            elif key=="closure":doc[key].pop()
            else:doc[key].pop(next(iter(doc[key])))
            with self.assertRaisesRegex(ValueError,reason):self.build(self.source,doc)
            self.note(key,reason=reason)
            shutil.rmtree(self.root/"reader")
        doc=copy.deepcopy(self.catalog)
        doc["files"]["runtime/Trigger_Index_candidate_v0.1.txt"]["role"]="execution-code"
        with self.assertRaisesRegex(ValueError,"RELEASE_MEMBERSHIP"):self.build(self.source,doc)
        self.note("role",reason="RELEASE_MEMBERSHIP")

    def test_D04_bootstrap(self):
        # The verifier lives outside the source. Its expected digest was fixed before copying.
        path=self.root/"entry.py";path.write_bytes(b"raise RuntimeError('unexpected execution')")
        fake=self.root/"changed-clone";fake.mkdir()
        (fake/"entry.py").write_bytes(path.read_bytes())
        (self.root/"changed-catalog").write_text(json.dumps({"entry":rv.digest(path.read_bytes())}))
        args=[sys.executable,"-I","-B",str(self.base/"trusted/bootstrap.py"),str(path),
              self.receipt["entry"],"--manifest",str(self.root/"changed-catalog"),"--source",str(self.root/"changed-clone")]
        p=subprocess.run(args,capture_output=True)
        self.assertEqual(p.returncode,7);self.assertIn(b"ENTRY_ANCHOR",p.stderr);self.assertNotIn(b"unexpected execution",p.stderr)
        self.note("altered-preparer",exit=p.returncode)

    def test_D04_catalog_anchor(self):
        doc=self.root/"catalog.json";doc.write_bytes(b"{}")
        state={}
        with self.assertRaisesRegex(ValueError,"RELEASE_ANCHOR"):
            rv.dispatch(self.source,self.work,self.out,doc,self.receipt["release"],self.base/"owner",
                        self.receipt["material"],f,lambda *_:self.fail("consumer"),state)
        self.assertFalse(state["consumer_started"])
        self.note("changed-manifest",started=False)

    def test_D05_external_state(self):
        for name,code in [("shallow","EXTERNAL_GIT_STATE"),("objects/info/alternates","EXTERNAL_GIT_STATE"),
                          ("info/grafts","EXTERNAL_GIT_STATE"),("refs/replace","EXTERNAL_GIT_STATE"),
                          ("config.worktree","EXTERNAL_GIT_STATE")]:
            repo=self.clone_fixture();p=repo/".git"/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"")
            self.deny(repo,code);shutil.rmtree(self.root/"reader")
        repo=self.clone_fixture();self.git(repo,"config","remote.origin.promisor","true");self.deny(repo,"UNREVIEWED_GIT_CONFIG")

    def test_D05_private_commit(self):
        repo=self.clone_fixture()
        for oid in (rv.DEVELOPMENT,f.PRIVATE[0]):
            with self.subTest(oid=oid):
                body=(self.base/"private-controls"/oid).read_bytes()
                self.assertEqual(self.git(repo,"hash-object","-t","commit","-w","--stdin",data=body).strip().decode(),oid)
                self.deny(repo,"PRIVATE_SOURCE");shutil.rmtree(self.root/"reader")
                p=repo/".git/objects"/oid[:2]/oid[2:]
                p.chmod(0o600);p.unlink()

    def test_D05_visibility(self):
        f.unavailable(self.source,f.clean_env());self.note("seven-missing")
        with self.assertRaisesRegex(f.SupplyError,"PRIVATE_VISIBILITY_UNCONFIRMED"):f.unavailable(self.root,f.clean_env())
        rows=[(i+" missing").encode() for i in f.PRIVATE]
        for label,reply,code in [("present",[rows[0].replace(b"missing",b"commit"),*rows[1:]],"PRIVATE_ALREADY_AVAILABLE"),
                ("short",rows[:-1],"PRIVATE_VISIBILITY_UNCONFIRMED"),("duplicate",[rows[0],*rows[:-1]],"PRIVATE_VISIBILITY_UNCONFIRMED"),
                ("malformed",[b"bad",*rows[1:]],"PRIVATE_VISIBILITY_UNCONFIRMED"),("wrong-ID",list(reversed(rows)),"PRIVATE_VISIBILITY_UNCONFIRMED")]:
            result=subprocess.CompletedProcess([],0,b"\n".join(reply)+b"\n",b"")
            with patch.object(subprocess,"run",return_value=result),self.assertRaisesRegex(f.SupplyError,code):
                f.unavailable(self.source,f.clean_env())
            self.note(label,reason=code)
        with patch.object(subprocess,"run",side_effect=subprocess.TimeoutExpired("git",30)),self.assertRaisesRegex(f.SupplyError,"PRIVATE_VISIBILITY_UNCONFIRMED"):
            f.unavailable(self.source,f.clean_env())
        self.note("timeout",reason="PRIVATE_VISIBILITY_UNCONFIRMED")

    def test_D06_exit_observations(self):
        original=f.unavailable
        for boundary in ("pre","release"):
            seen=[];state={};actual=[]
            def visibility(repo,env):
                seen.append(str(repo))
                if len(seen)==(1 if boundary=="pre" else 2):
                    return original(self.root,env)
                return original(repo,env)
            def child(repo,env):
                original_run=self.base/"explicit/owner-stage/runs/first-real-A-20261124-fc5a8d78/case-A"
                target=self.out/"comparison"
                cmd=[sys.executable,"-B","-m","obs.cli","evaluate",str(original_run),"--source-root",
                     str(repo/"runtime"),"--output",str(target),"--replay-gate-commit",f.V]
                env=dict(env,PYTHONPATH=str(self.base/"explicit/guard"),OBS_FORBIDDEN=str(self.source),
                         COMPARE_TRACE=str(self.out/"trace.json"),OBS_GUARD_LOG=str(self.out/"blocked"))
                p=subprocess.run(cmd,cwd=repo/rv.PREFIX,env=env,capture_output=True,check=True)
                measured=json.loads((target/"assessment.json").read_bytes())
                trace=json.loads((self.out/"trace.json").read_bytes())
                self.assertEqual((len(trace["calls"]),len(trace["normal_returns"])),(1,1))
                self.assertIn("actual_output",measured["historical_replay"])
                actual.append(measured["historical_replay"]["status"])
                state["comparison_observed"]=dict(status=actual[-1],calls=1,returns=1)
                return p.returncode
            with patch.object(f,"unavailable",side_effect=visibility),self.assertRaisesRegex(f.SupplyError,"PRIVATE_VISIBILITY_UNCONFIRMED"):
                rv.dispatch(self.source,self.work,self.out,self.base/"release.json",self.receipt["release"],self.base/"owner",self.receipt["material"],f,child,state)
            self.assertEqual(actual,[] if boundary=="pre" else ["PASS"])
            self.assertEqual(state["consumer_returned"],boundary=="release")
            self.assertNotIn("private_after_release",state)
            self.assertTrue(state["temporary_store_removed"])
            self.assertEqual(state["post_removal_visibility"],"ABSENT")
            self.note(boundary,record=state)

    def test_D08_paths(self):
        deep=self.root/("deep"*32)/("deep"*32)
        extended=Path(chr(92)*2+"?"+chr(92)+str(deep))
        extended.mkdir(parents=True)
        self.addCleanup(extended.rmdir)
        self.assertTrue(extended.is_dir())
        with self.assertRaisesRegex(ValueError,"PATH_ACCESS") as exc:
            rv.preflight(self.source,deep,self.out,f)
        self.assertTrue(extended.is_dir())
        self.note("deep",reason=str(exc.exception))

    def test_D09_boundaries(self):
        for alias in ("../a","a\\b","C:relative",".git/config","name."):
            with self.assertRaisesRegex(ValueError,"INVALID_MEMBER"):rv.relative(alias)
            self.note("path",member=alias)
        repo=self.clone_fixture();dst=repo/".git/objects/info/linked"
        p=subprocess.run(["cmd","/d","/c","mklink","/J",str(dst),str(self.out)],capture_output=True,check=True)
        self.deny(repo,"LINK_BOUNDARY")

    def test_D09_no_writes_into_inputs(self):
        owner=self.root/"mock-owner"
        owner.mkdir()
        (owner/"original").write_bytes(b"unchanged")
        before=f.files(owner)
        state={}
        with self.assertRaisesRegex(ValueError,"INPUT_OUTPUT_OVERLAP"):
            rv.dispatch(self.source,self.work,owner,self.base/"release.json",self.receipt["release"],owner,
                        self.receipt["material"],f,lambda *_:self.fail("consumer"),state)
        self.assertEqual(f.files(owner),before)
        self.assertFalse(state["consumer_started"])
        self.note("owner-output-overlap",write_count=0,consumer_started=False)

    def test_D15_environment(self):
        code="import os,sys;print(sys.platform,os.devnull,sys.version_info[:2])"
        p=subprocess.run([sys.executable,"-I","-c",code],capture_output=True,check=True)
        self.assertIn(os.devnull.encode(),p.stdout)
        self.note("environment",python=p.stdout.decode().strip(),git=self.git(self.source,"version").decode().strip())


class ReviewFixes(unittest.TestCase):
    setUpClass = classmethod(ReleaseView.setUpClass.__func__)
    setUp = ReleaseView.setUp
    note = ReleaseView.note

    def dispatch(self, state, consumer, bundle=None):
        return rv.dispatch(self.source,self.work,self.out,self.base/"release.json",self.receipt["release"],
                           bundle or self.base/"owner",self.receipt["material"],f,consumer,state)

    def compare(self, repo, env, state):
        run=self.base/"explicit/owner-stage/runs/first-real-A-20261124-fc5a8d78/case-A"
        target=Path(tempfile.mkdtemp(dir=self.out))
        trace=target/"trace.json"
        env=dict(env,PYTHONPATH=str(self.base/"explicit/guard"),COMPARE_TRACE=str(trace),
                 OBS_FORBIDDEN=str(self.source),OBS_GUARD_LOG=str(target/"blocked"))
        cmd=[sys.executable,"-B","-m","obs.cli","evaluate",str(run),"--source-root",str(repo/"runtime"),
             "--output",str(target/"assessment"),"--replay-gate-commit",f.V]
        subprocess.run(cmd,cwd=repo/rv.PREFIX,env=env,check=True,capture_output=True)
        replay=json.loads((target/"assessment/assessment.json").read_bytes())["historical_replay"]
        events=json.loads(trace.read_bytes())
        self.assertEqual((len(events["calls"]),len(events["normal_returns"]),replay["status"]),(1,1,"PASS"))
        self.assertIn("actual_output",replay)
        state["comparison"]=dict(calls=1,returns=1,result="PASS",saved=True)
        return 0

    def test_DF1_release_state(self):
        for label,reason in [("normal",None),("head","PUBLIC_HEAD_CHANGED"),("bytes","MATERIALS_CHANGED")]:
            state={}
            def exercise(repo,env):
                self.compare(repo,env,state)
                if label=="head":
                    (repo/".git/HEAD").write_bytes((f.V+"\n").encode())
                if label=="bytes":
                    (Path(env["GIT_ALTERNATE_OBJECT_DIRECTORIES"])/"changed").write_bytes(b"test-only")
                return 0
            if reason:
                with self.assertRaisesRegex(f.SupplyError,"^"+reason+"$"):
                    self.dispatch(state,exercise)
            else:
                self.assertEqual(self.dispatch(state,exercise),0)
            self.assertEqual(state["release_check"],"ABSENT")
            self.assertIs(state["private_after_release"],False)
            self.assertTrue(state["consumer_returned"])
            self.assertEqual(state["comparison"]["result"],"PASS")
            self.note(label,reason=reason,state=state)

    def test_DF2_native_and_responses(self):
        repo=self.root/"git";repo.mkdir()
        env=f.clean_env()
        subprocess.run(["git","-C",str(repo),"init","-q"],check=True,env=env)
        result=f.unavailable(repo,env)
        self.assertEqual((result["stderr"],result["returncode"]),("",0))
        self.assertEqual(result["stdout"].splitlines(),[v+" missing" for v in f.PRIVATE])
        self.note("native-missing",evidence=result)
        oid=f.PRIVATE[0];path=repo/".git/objects"/oid[:2]/oid[2:]
        path.parent.mkdir();body=(self.base/"private-controls"/oid).read_bytes()
        import zlib
        path.write_bytes(zlib.compress(b"commit "+str(len(body)).encode()+b"\0"+body))
        for label,code in [("native-present","PRIVATE_ALREADY_AVAILABLE"),("native-corrupt","PRIVATE_VISIBILITY_UNCONFIRMED")]:
            if label=="native-corrupt":path.write_bytes(b"damaged")
            with self.assertRaisesRegex(f.SupplyError,"^"+code+"$") as err:f.unavailable(repo,env)
            observation=err.exception.visibility
            if label=="native-corrupt":
                self.assertEqual(observation["stdout"],result["stdout"])
                self.assertEqual(observation["returncode"],0)
                self.assertTrue(observation["stderr"])
            self.note(label,code=code,evidence=observation)
        rows=result["stdout"].encode().splitlines(True)
        for label,code,reply,stderr in [
                ("stderr",0,rows,b"warning"),("rc",128,rows,b"fatal"),("short",0,rows[:-1],b""),
                ("id",0,[b"0"*40+b" missing\n",*rows[1:]],b""),("duplicate",0,[rows[1],*rows[1:]],b""),
                ("timeout",None,[],b"")]:
            outcome=subprocess.CompletedProcess([],code,b"".join(reply),stderr)
            fault=subprocess.TimeoutExpired("git",30) if code is None else None
            with patch.object(subprocess,"run",return_value=outcome,side_effect=fault) as call:
                with self.assertRaisesRegex(f.SupplyError,"^PRIVATE_VISIBILITY_UNCONFIRMED$") as err:f.unavailable(repo,env)
                self.assertEqual(call.call_count,1)
            self.note(label,evidence=err.exception.visibility)

    def test_DF2_dispatch_boundaries(self):
        real=subprocess.run
        for index,label in enumerate(("before_supply","release","post_removal"),1):
            count=[];state={}
            def inject(cmd,*args,**kwargs):
                reply=real(cmd,*args,**kwargs)
                if "--batch-check=%(objectname) %(objecttype)" in cmd:
                    count.append(1)
                    if len(count)==index:
                        self.assertEqual(reply.stderr,b"")
                        return subprocess.CompletedProcess(cmd,0,reply.stdout,b"visibility probe")
                return reply
            with patch.object(subprocess,"run",side_effect=inject):
                with self.assertRaisesRegex(f.SupplyError,"^PRIVATE_VISIBILITY_UNCONFIRMED$"):
                    self.dispatch(state,lambda repo,env:self.compare(repo,env,state))
            self.assertEqual(state["visibility"][label]["evidence"]["stderr"],"visibility probe")
            self.assertEqual(state["consumer_started"],index>1)
            self.assertEqual(state["consumer_returned"],index>1)
            self.assertEqual(state.get("comparison",{}).get("calls",0),int(index>1))
            if index==2:self.assertEqual(state["release_check"],"PRIVATE_VISIBILITY_UNCONFIRMED")
            if index==3:
                self.assertTrue(state["temporary_store_removed"])
                self.assertEqual(state["release_check"],"ABSENT")
                self.assertEqual(state["post_removal_visibility"],"PRIVATE_VISIBILITY_UNCONFIRMED")
            self.note(label,state=state)

    def test_DF3_real_tree(self):
        for label,delay,timeout in [("normal",0,10),("delayed",.7,10),("timeout",10,2)]:
            state={};marker=self.root/(label+".pid")
            grand="import pathlib,sys,time,os;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep("+str(delay)+")"
            child="import subprocess,sys,time;p=subprocess.Popen([sys.executable,'-I','-c',sys.argv[1],sys.argv[2]]);"
            if label=="timeout":child+="time.sleep(10)"
            def work(repo,env):
                with patch.object(rv,"_RUN_TIMEOUT",timeout):
                    return rv.joined([sys.executable,"-I","-c",child,grand,str(marker)],repo,env,state)
            if label=="timeout":
                with self.assertRaises(subprocess.TimeoutExpired):self.dispatch(state,work)
            else:self.assertEqual(self.dispatch(state,work),0)
            job=state["process_tree"]
            self.assertTrue(marker.exists())
            self.assertTrue(job["confirmed"])
            self.assertGreaterEqual(state["joined_processes"],3)
            self.assertEqual(state["active_after_join"],0)
            if label=="delayed":self.assertGreater(job["first_active_after_launcher"],0)
            if label=="timeout":
                self.assertTrue(job["termination_succeeded"]);self.assertEqual(job["launcher_exit"],126)
            self.assertEqual(state["release_check"],"ABSENT")
            self.assertEqual(state["owned_directories"]["release_view"]["state"],"REMOVED")
            self.note(label,state=state)

    def test_DF3_quarantine(self):
        import ctypes,time
        from ctypes import wintypes
        for mode in ("denied","query","deadline"):
            # This directory has no finalizer. A failed supervisor must retain the evidence and stores.
            work=Path(tempfile.mkdtemp(prefix="dfq-"))
            env=dict(os.environ,DF_TREE_WORK=str(work),DF_TREE_MODE=mode,PYTHONDONTWRITEBYTECODE="1")
            diagnostics=work/"subprocess.err"
            stream=diagnostics.open("xb")
            child=subprocess.Popen([sys.executable,"-B","-c",
                "from tests_portability.test_release_view import _measured_fault;_measured_fault()"],
                env=env,cwd=Path(rv.__file__).parent,stdout=subprocess.DEVNULL,stderr=stream)
            stream.close()
            deadline=time.monotonic()+90
            while not (work/"job").exists():
                self.assertIsNone(child.poll(),diagnostics.read_bytes() if child.poll() is not None else "")
                self.assertLess(time.monotonic(),deadline);time.sleep(.05)
            name=(work/"job").read_text()
            api=ctypes.WinDLL("kernel32",use_last_error=True)
            api.OpenJobObjectW.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.LPCWSTR]
            api.OpenJobObjectW.restype=wintypes.HANDLE
            handle=api.OpenJobObjectW(0x0004|0x0008,False,name)
            self.assertTrue(handle,ctypes.get_last_error())
            monitor=object.__new__(rv._WindowsJob)
            # Borrow definitions from an independent native observer; retain the actual measured job handle.
            spare=rv._WindowsJob("Local\\EO-monitor-"+work.name)
            monitor.__dict__.update(vars(spare));monitor.handle=handle;spare.close()
            try:
                (work/"supervised").touch()
                self.assertEqual(child.wait(timeout=90),0,diagnostics.read_bytes())
                state=json.loads((work/"measured.json").read_bytes())
                job=state["process_tree"];self.assertEqual(job["job"],name)
                self.assertTrue(job["termination_requested"])
                self.assertEqual(job["termination_succeeded"],mode=="query")
                self.assertTrue(state["consumer_returned"]);self.assertEqual(state["consumer_exit"],0)
                self.assertEqual(state["comparison"]["result"],"PASS")
                self.assertEqual(job["confirmed"],mode=="denied")
                retained={k:Path(v["path"]).is_dir() for k,v in state["owned_directories"].items()}
                self.assertTrue(all(value==(mode!="denied") for value in retained.values()))
                if mode!="denied":
                    self.assertTrue(state["cleanup_deferred"])
                    self.assertEqual(state["release_check"],"DEFERRED")
                    self.assertFalse(state["temporary_store_removed"])
                    self.assertNotIn("private_after_release",state)
                    self.assertEqual(state["post_removal_visibility"],"DEFERRED")
                active=monitor.counts()[1]
                if mode=="deadline":self.assertGreater(active,0)
            finally:
                monitor.terminate()
                deadline=time.monotonic()+10
                while monitor.counts()[1]:
                    self.assertLess(time.monotonic(),deadline);time.sleep(.05)
                monitor.close()
            for row in state["owned_directories"].values():
                self.assertTrue(Path(row["path"]).is_relative_to(work))
            shutil.rmtree(work)
            # The journal is not part of either store; remove only after independent confirmation.
            if "journal" in job:
                journal=Path(job["journal"])
                self.assertEqual(journal.parent,Path(tempfile.gettempdir()));self.assertTrue(journal.name.startswith("eo-launch-"))
                journal.unlink(missing_ok=True)
            self.note(mode,state=state,retained_after_exit=retained,independent_active_before=active,
                      supervisor_final_active=0,independent_recovery=True)


def _measured_fault():
    import time
    test=ReviewFixes();test.setUpClass()
    work=Path(os.environ["DF_TREE_WORK"]);mode=os.environ["DF_TREE_MODE"]
    test.work=work/"workspace";test.work.mkdir();test.out=work/"out";test.out.mkdir()
    state={};real_counts=rv._WindowsJob.counts;real_assign=rv._WindowsJob.assign
    def assigned(job,proc):
        real_assign(job,proc)
        partial=work/"job.tmp";partial.write_text(state["process_tree"]["job"]);partial.rename(work/"job")
        deadline=time.monotonic()+15
        while not (work/"supervised").exists():
            if time.monotonic()>deadline:raise RuntimeError("monitor unavailable")
            time.sleep(.02)
    checks=[]
    def counts(job):
        checks.append(1)
        if mode=="query" or (mode=="denied" and len(checks)==1):raise OSError(5,"injected accounting failure")
        return real_counts(job)
    def consume(repo,env):
        test.compare(repo,env,state)
        command=[sys.executable,"-I","-c","import subprocess,sys;subprocess.Popen([sys.executable,'-I','-c',sys.argv[1]])",
                 "import time;time.sleep("+("12" if mode=="deadline" else ".3")+")"]
        return rv.joined(command,repo,env,state)
    from contextlib import ExitStack
    with ExitStack() as stack:
        stack.enter_context(patch.object(rv._WindowsJob,"assign",assigned))
        stack.enter_context(patch.object(rv._WindowsJob,"counts",counts))
        stack.enter_context(patch.object(rv,"_JOIN_TIMEOUT",.8))
        if mode!="query":stack.enter_context(patch.object(rv._WindowsJob,"terminate",side_effect=OSError(5,"injected termination refusal")))
        try:test.dispatch(state,consume)
        except (ValueError,OSError) as exc:state["measured_error"]=str(exc)
        else:raise AssertionError("expected exceptional exit")
    (work/"measured.json").write_text(json.dumps(state),encoding="utf8")
