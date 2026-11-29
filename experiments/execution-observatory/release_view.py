"""Prepare a detached M verifier from an externally authorized local release.

Run a trusted installation of this module. The source checkout is data only.
The caller supplies verified fixed_supply code and synchronous, trusted consumers.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import subprocess
import sys
import tempfile
import types
import time
import uuid
import zlib

PREFIX = "experiments/execution-observatory/"
DEVELOPMENT = "65e169cc8401397d5bccb71c0233cfb81ed55312"
OID = re.compile(r"[0-9a-f]{40}")
PACK = re.compile(r"pack/pack-[0-9a-f]{40}\.(?:pack|idx|rev|bitmap)")
CONFIG = b"[core]\nrepositoryformatversion=0\nbare=false\nlongpaths=true\nautocrlf=false\n"


class AdmissionError(ValueError):
    pass


def require(ok, code):
    if not ok:
        raise AdmissionError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def trusted_supply(path, expected):
    raw = path.read_bytes()
    require(digest(raw) == expected, "SUPPLIER_CODE_ANCHOR")
    mod = types.ModuleType("trusted_fixed_supply")
    mod.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), mod.__dict__)
    return mod


def relative(name):
    win = PureWindowsPath(name)
    require(name and not win.drive and not win.root and "\\" not in name
            and all(s not in ("", ".", "..") and not s.endswith((" ", ".")) and
                    not PureWindowsPath(s).is_reserved() and not re.search(r'[:*?"<>|\x00-\x1f]', s)
                    and s.casefold() != ".git" for s in name.split("/")), "INVALID_MEMBER")
    return PurePosixPath(name)


def invoke(repo, env, *args, data=None):
    result = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                            env=env, input=data, capture_output=True, timeout=90)
    if result.returncode:
        raise AdmissionError("GIT_ERROR " + str(result.returncode) + " " +
                             result.stderr.decode("utf8", "replace").strip())
    return result.stdout


def private_repo(root):
    dot = root / ".git"
    (dot / "objects").mkdir(parents=True)
    (dot / "refs").mkdir()
    (dot / "config").write_bytes(CONFIG)
    return dot


def exclusive(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def input_files(source, f, reader=None):
    dot = f.plain(source / ".git")
    for rel in ("commondir", "shallow", "info/grafts", "config.worktree", "refs/replace",
                "objects/info/alternates", "objects/info/http-alternates"):
        require(not os.path.lexists(dot / rel), "EXTERNAL_GIT_STATE")
    config = f.plain(dot / "config").read_bytes()
    # Parse inert bytes outside the source repo. Never load its config into a Git consumer.
    env = f.clean_env()
    records = invoke(source.parent, dict(env,GIT_DIR=os.devnull), "config", "--no-includes", "--file", "-", "-z", "--list", data=config)
    approved = {"core.repositoryformatversion":{"0"}, "core.bare":{"false"},
                "core.filemode":{"false","true"}, "core.logallrefupdates":{"true","false"},
                "core.symlinks":{"true","false"}, "core.ignorecase":{"true","false"},
                "core.autocrlf":{"true","false","input"}, "core.longpaths":{"true","false"}}
    for item in records.rstrip(b"\0").split(b"\0"):
        key, _, val = item.decode().partition("\n")
        ordinary = (key in approved and val.lower() in approved[key])
        remote = (key == "remote.origin.url" or
                  key == "remote.origin.fetch" and val == "+refs/heads/*:refs/remotes/origin/*" or
                  re.fullmatch(r"branch\.[\w/-]+\.remote",key) and val == "origin" or
                  re.fullmatch(r"branch\.[\w/-]+\.merge",key) and val.startswith("refs/heads/"))
        require(ordinary or remote, "UNREVIEWED_GIT_CONFIG")
    result = {"config":digest(config)}
    def member(name):
        p = f.plain(dot / name)
        require(p.is_file() and p.stat().st_nlink == 1, "SHARED_OR_SPECIAL_MEMBER")
        raw = p.read_bytes()
        result[name] = digest(raw)
        if reader is not None and name != "objects/info/packs":
            exclusive(reader / name, raw)
    member("HEAD")
    if os.path.lexists(dot / "packed-refs"):
        member("packed-refs")
    for directory in ("refs", "objects"):
        for name in f.files(dot / directory):
            if directory == "objects":
                require(PACK.fullmatch(name) or re.fullmatch(r"[0-9a-f]{2}/[0-9a-f]{38}",name)
                        or name == "info/packs", "UNREVIEWED_OBJECT_STORE")
            else:
                relative(name)
            member(directory + "/" + name)
    pack_bases = {n[:-5] for n in result if n.endswith(".pack")}
    index_bases = {n[:-4] for n in result if n.endswith(".idx")}
    require(pack_bases == index_bases, "PACK_PAIR")
    return result


# Digest of the independently reviewed path / role / placement / entry table.
CAPABILITY_SHA256 = "4a7b93d43a736570e265775a47262efe8ce7ed1079c242e8939f70925bd10e9a"

def capabilities(files, supplier):
    policy = {}
    for path, item in files.items():
        require(isinstance(item, dict) and
                set(item) == {"mode", "blob", "sha256", "role", "deploy", "entry"},
                "RELEASE_MEMBERSHIP")
        policy[path] = {key: item[key] for key in ("role", "deploy", "entry")}
    require(supplier.canonical(policy) == CAPABILITY_SHA256, "RELEASE_MEMBERSHIP")
    return policy


def tree(repo, env, rev):
    result = {}
    folded = set()
    for item in invoke(repo, env, "ls-tree", "-rz", rev).split(b"\0"):
        if not item:
            continue
        fields, name = item.split(b"\t",1)
        name = name.decode("utf8")
        relative(name)
        require(name.casefold() not in folded, "CASE_ALIAS")
        folded.add(name.casefold())
        mode, kind, oid = fields.decode().split()
        require(mode == "100644" and kind == "blob", "UNSUPPORTED_TREE_MEMBER")
        result[name] = (mode,oid)
    return result


def closure(repo, env, rev):
    return sorted(invoke(repo,env,"rev-list","--objects","--no-object-names",rev).decode().splitlines())


def objects(repo, env, ids):
    raw = invoke(repo,env,"cat-file","--batch",data=("\n".join(ids)+"\n").encode())
    offset = 0
    for expected in ids:
        end = raw.index(b"\n",offset)
        name,kind,size = raw[offset:end].split()
        start = end+1
        offset = start+int(size)+1
        body = raw[start:offset-1]
        header = kind+b" "+size+b"\0"
        require(name.decode()==expected and len(body)==int(size) and raw[offset-1:offset]==b"\n"
                and hashlib.sha1(header+body).hexdigest()==expected, "OBJECT_ID")
        yield expected,header,body
    require(offset==len(raw), "OBJECT_TRAILING_BYTES")


def construct(source, reader, repo, catalog, f, record):
    env = f.clean_env()
    dot = private_repo(reader)
    first = input_files(source,f,dot)
    record["source_state_before"] = f.canonical(first)
    rev = catalog["revision"]
    require(OID.fullmatch(rev) and catalog["schema"]=="release-view/2","RELEASE_SCHEMA")
    all_ids = set(invoke(reader,env,"cat-file","--batch-all-objects","--batch-check=%(objectname)").decode().splitlines())
    require(not all_ids.intersection((*f.PRIVATE,DEVELOPMENT)), "PRIVATE_SOURCE")
    head = invoke(reader,env,"rev-parse","--verify","HEAD^{commit}").decode().strip()
    require(head == rev, "UNAUTHORIZED_REVISION")
    refs = dict(line.split(" ",1) for line in invoke(reader,env,"for-each-ref","--format=%(refname) %(objectname)").decode().splitlines())
    require(refs == catalog["refs"] and not any(n.startswith("refs/replace/") for n in refs),"UNAUTHORIZED_REFS")
    root_tree, *parents = invoke(reader,env,"show","-s","--format=%T %P",rev).decode().strip().split()
    require(parents==catalog["parents"]==[f.M] and root_tree==catalog["tree"], "RELEASE_PARENT_TREE")
    ids = closure(reader,env,rev)
    require(ids==catalog["closure"] and set(ids)<=all_ids, "RELEASE_CLOSURE")
    m_ids = closure(reader,env,f.M)
    require(len(m_ids)==192 and f.canonical(m_ids)==f.M_STORE_SHA, "PUBLIC_STORE_SET")
    metadata = tree(reader,env,rev)
    pinned = catalog["files"]
    require(set(metadata)==set(pinned), "RELEASE_PATH_SET")
    record.update(source_readable=True, release_revision=rev, checkout=f.M, source_refs=refs,
                  extra_objects=sorted(all_ids-set(ids)), disclosure="NOT_EVALUATED")
    policy = capabilities(pinned, f)
    baseline_tree = tree(reader, env, f.M)
    require(baseline_tree.keys() <= metadata.keys(), "PUBLIC_BASE_MISSING")
    bodies = {oid: (header, body) for oid, header, body in objects(reader, env, ids)}
    verified = {}
    selected = {}
    for path, (mode, oid) in metadata.items():
        header, body = bodies[oid]
        item = pinned[path]
        actual = digest(body)
        require(header.startswith(b"blob ") and
                (mode, oid, actual) == (item["mode"], item["blob"], item["sha256"]),
                "RELEASE_MEMBERSHIP")
        if path in baseline_tree:
            require((mode, oid) == baseline_tree[path], "PUBLIC_BASE_CHANGED")
        verified[path] = actual
        if policy[path]["deploy"]:
            selected[path] = actual
    record.update(verified_distribution_sha256=verified,
                  deployment_authorized=selected,
                  entry_permissions={p: row["entry"] for p, row in policy.items() if row["entry"]},
                  distribution_only={p: row["role"] for p, row in policy.items() if not row["deploy"]})
    out = private_repo(repo)
    (out/"HEAD").write_bytes((f.M+"\n").encode())
    for oid in m_ids:
        header, body = bodies[oid]
        exclusive(out/"objects"/oid[:2]/oid[2:], zlib.compress(header+body))
    for path in selected:
        exclusive(repo/path, bodies[metadata[path][1]][1])
    deployed = {}
    for path in repo.iterdir():
        if path.name == ".git":
            continue
        f.plain(path)
        if path.is_dir():
            deployed.update({path.name + "/" + p: value for p, value in f.files(path).items()})
        else:
            deployed[path.name] = digest(path.read_bytes())
    require(deployed == selected, "DEPLOYED_BYTES")
    f.public_store(repo,env)
    require(first==input_files(source,f),"SOURCE_CHANGED")
    record.update(view_ready=True, deployed_sha256=deployed,
                  source_state_after=record["source_state_before"])


def preflight(source, workspace, output, f):
    # No writes into the source. Probe new outputs and the actual interpreter before admission.
    try:
        for path in (source,workspace,output):
            f.plain(path)
    except OSError as exc:
        raise AdmissionError("PATH_ACCESS: use a shorter independent directory") from exc
    for a,b in ((source,workspace),(source,output),(workspace,output)):
        require(not(a.is_relative_to(b) or b.is_relative_to(a)), "OVERLAPPING_ROOTS")
    try:
        for path in (workspace,output):
            with tempfile.TemporaryDirectory(dir=path) as tmp:
                probe=Path(tmp)/"historical-runs"/"frozen-A"/"evidence"/"work"/"external_gate.json"
                probe.parent.mkdir(parents=True)
                dot=private_repo(Path(tmp))
                (dot/"HEAD").write_bytes((f.M+"\n").encode())
                oid=invoke(tmp,f.clean_env(),"hash-object","-w","--stdin",data=b"D").strip().decode()
                require(invoke(tmp,f.clean_env(),"cat-file","blob",oid)==b"D","PATH_ACCESS")
                probe.write_bytes(b"D")
                subprocess.run([sys.executable,"-I","-B","-c",
                                "from pathlib import Path;import sys;p=Path(sys.argv[1]);assert p.read_bytes()==b'D';p.write_bytes(b'OK')",str(probe)],
                               check=True,capture_output=True,timeout=20)
                require(probe.read_bytes()==b"OK","PATH_ACCESS")
        subprocess.run([sys.executable,"-I","-B","-c","from pathlib import Path;import sys;assert Path(sys.argv[1]).read_bytes()",str(source/".git/HEAD")],
                       capture_output=True,check=True,timeout=20)
        invoke(source.parent,f.clean_env(),"hash-object","--stdin",data=b"D")
    except (OSError,subprocess.SubprocessError) as exc:
        raise AdmissionError("PATH_ACCESS: use a shorter independent directory") from exc


def protect_inputs(workspace, output, *inputs):
    for supplied in inputs:
        if supplied is None:
            continue
        p=supplied.resolve()
        for writable in (workspace.resolve(),output.resolve()):
            require(not (p.is_relative_to(writable) or writable.is_relative_to(p)),
                    "INPUT_OUTPUT_OVERLAP")


def install_saved_runs(source, repo, fixed):
    """Copy the established owner-run inputs only. Historical consumers verify their meaning."""
    groups = ("first-real-A-20261124-fc5a8d78", "second-real-20261126-d03ff940")
    before = {}
    for group in groups:
        cases = ("case-A",) if group==groups[0] else ("case-A","case-C")
        for case in cases:
            directory = fixed.plain(source/group/case)
            for name,expected in fixed.files(directory).items():
                rel = Path(group)/case/relative(name)
                raw = fixed.plain(source/rel).read_bytes()
                require(digest(raw)==expected,"SAVED_INPUT_CHANGED")
                exclusive(repo/PREFIX/"runs"/rel,raw)
                before[rel.as_posix()]=expected
    rel=Path(groups[0])/"preflight.json"
    raw=fixed.plain(source/rel).read_bytes()
    exclusive(repo/PREFIX/"runs"/rel,raw)
    before[rel.as_posix()]=digest(raw)
    require(fixed.files(repo/PREFIX/"runs")==before,"SAVED_INPUT_CHANGED")
    return fixed.canonical(before)


def dispatch(source, workspace, output, manifest, anchor, bundle, material_anchor, f,
             consumer, record, prepare_inputs=None, saved_runs=None):
    """Trusted caller supplies a synchronous consumer which joins all its children."""
    record.update(view_ready=False,consumer_started=False,consumer_returned=False)
    protect_inputs(workspace,output,bundle,manifest,saved_runs)
    preflight(source,workspace,output,f)
    raw=f.plain(manifest).read_bytes()
    require(digest(raw)==anchor,"RELEASE_ANCHOR")
    catalog=json.loads(raw,object_pairs_hook=f.unique)
    with f.owned_directory(workspace, "d", record, "release_view") as root:
        repo=root/"r"
        scratch=root/"s"
        scratch.mkdir()
        construct(source,root/"reader",repo,catalog,f,record)
        before,_=f.public_store(repo,f.clean_env())
        args=dict(mode="explicit",bundle=bundle,expected_sha=material_anchor,scratch=scratch,record=record)
        if saved_runs is not None:
            record["saved_input_sha256"]=install_saved_runs(saved_runs,repo,f)
        if prepare_inputs is not None:
            prepare_inputs(repo)
        require(all(not os.path.lexists(repo / path) for path in record["distribution_only"]),
                "DISTRIBUTION_ONLY_PRESENT")
        if saved_runs is not None:
            require(f.canonical(f.files(repo/PREFIX/"runs")) == record["saved_input_sha256"],
                    "SAVED_INPUT_CHANGED")
        def after_store():
            record["temporary_store_removed"] = not any(scratch.iterdir())
            if record.get("cleanup_deferred"):
                record.update(post_removal_visibility="DEFERRED", view_removed=False)
                return
            require(record["temporary_store_removed"], "TEMPORARY_STORE_REMAINS")
            try:
                f.visibility_check(repo, f.clean_env(), record, "post_removal")
            except f.SupplyError as exc:
                record["post_removal_visibility"] = str(exc)
                raise
            record["post_removal_visibility"] = "ABSENT"
            after,_=f.public_store(repo,f.clean_env())
            require(before==after,"PERMANENT_STORE_CHANGED")
            require(f.canonical(input_files(source,f))==record["source_state_before"],"SOURCE_CHANGED")
            record["source_after_consumer"]=record["source_state_before"]
            record["post_removal_permanent_sha256"]=f.canonical(after)
        with f.on_exit(record, "post_removal", after_store):
            with f.supply(repo,**args) as env:
                env={k:v for k,v in env.items() if not k.upper().startswith("PYTHON") and
                     not any(word in k.upper() for word in ("API_KEY","TOKEN","PASSWORD","SECRET","CREDENTIAL"))}
                env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONIOENCODING="utf8")
                record["consumer_requested"]=True
                # A synchronous callback may perform the comparison itself. joined()
                # records the separate process start/return from its launcher journal.
                record["consumer_exit"]=consumer(repo,env)
                if "process_tree" not in record:
                    record.update(consumer_started=True,consumer_returned=True)
    record["view_removed"]=not root.exists()
    return record["consumer_exit"]


_RUN_TIMEOUT = 1800
_JOIN_TIMEOUT = 30


class _WindowsJob:
    def __init__(self, name):
        import ctypes
        from ctypes import wintypes
        class Accounting(ctypes.Structure):
            _fields_ = [(k, ctypes.c_int64) for k in ("user","kernel","period_user","period_kernel")]
            _fields_ += [(k, wintypes.DWORD) for k in ("faults","total","active","terminated")]
        self.ct = ctypes
        self.accounting = Accounting
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = wintypes.HANDLE
        for fn, args, ret in (
            ("CreateJobObjectW",[ctypes.c_void_p,wintypes.LPCWSTR],handle),
            ("AssignProcessToJobObject",[handle,handle],wintypes.BOOL),
            ("QueryInformationJobObject",[handle,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p],wintypes.BOOL),
            ("TerminateJobObject",[handle,wintypes.UINT],wintypes.BOOL),
            ("CloseHandle",[handle],wintypes.BOOL)):
            api = getattr(self.kernel, fn)
            api.argtypes, api.restype = args, ret
        self.handle = self.kernel.CreateJobObjectW(None, name)
        already_exists = ctypes.get_last_error() == 183
        self.check(self.handle)
        if already_exists:
            self.close()
            raise AdmissionError("JOB_NAME_COLLISION")

    def check(self, value):
        if not value:
            raise self.ct.WinError(self.ct.get_last_error())

    def assign(self, proc):
        self.check(self.kernel.AssignProcessToJobObject(self.handle,int(proc._handle)))

    def counts(self):
        info = self.accounting()
        self.check(self.kernel.QueryInformationJobObject(self.handle,1,self.ct.byref(info),self.ct.sizeof(info),None))
        return info.total, info.active

    def terminate(self):
        self.check(self.kernel.TerminateJobObject(self.handle,126))

    def close(self):
        self.check(self.kernel.CloseHandle(self.handle))


_LAUNCHER = """import json, subprocess, sys
if sys.stdin.buffer.read(1) != b'1':
    sys.exit(125)
with open(sys.argv[1], 'x', encoding='ascii') as stream:
    child = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL)
    print(json.dumps({'pid':child.pid}),file=stream,flush=True)
    code = child.wait()
    print(json.dumps({'returncode':code}),file=stream,flush=True)
sys.exit(code)
"""


def joined(command, cwd, env, record, stdout=None, stderr=None):
    """Release the supply only after the enrolled job reports zero active processes."""
    if os.name != "nt":
        raise AdmissionError("PROCESS_TREE_OBSERVER_UNAVAILABLE")
    name = "Local\\ExecutionObservatory-" + uuid.uuid4().hex
    state = record["process_tree"] = dict(job=name, termination_requested=False, confirmed=False)
    record.update(consumer_requested=True, consumer_started=False, consumer_returned=False)
    job = _WindowsJob(name)
    proc = None
    enrolled = False
    journal = Path(tempfile.gettempdir()) / ("eo-launch-" + uuid.uuid4().hex + ".jsonl")
    def fault(stage, exc):
        state.setdefault("diagnostics", []).append(dict(stage=stage, error=str(exc),
                                                       winerror=getattr(exc, "winerror", None)))
    def wait_empty():
        deadline = time.monotonic() + _JOIN_TIMEOUT
        while True:
            total, active = job.counts()
            state.setdefault("first_active_after_launcher", active)
            state.update(last_total=total,last_active=active)
            if active == 0:
                record.update(joined_processes=total,active_after_join=0)
                return
            require(time.monotonic()<deadline, "DESCENDANTS_STILL_RUNNING")
            time.sleep(.05)
    try:
        proc = subprocess.Popen([sys.executable,"-I","-S","-c",_LAUNCHER,str(journal),*command],
                                cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=stdout,stderr=stderr)
        record["launcher_pid"] = proc.pid
        job.assign(proc)
        enrolled = True
        proc.stdin.write(b"1")
        proc.stdin.close()
        proc.wait(timeout=_RUN_TIMEOUT)
        state["launcher_exit"] = proc.returncode
        wait_empty()
        state["confirmed"] = True
        return proc.returncode
    except BaseException as primary:
        fault("operation", primary)
        if proc is not None:
            state["termination_requested"] = True
            try:
                if enrolled:
                    job.terminate()
                else:
                    # No token has been sent. This launcher cannot create a child.
                    proc.kill()
                state["termination_succeeded"] = True
            except OSError as exc:
                state["termination_succeeded"] = False
                fault("terminate", exc)
            try:
                proc.wait(timeout=_JOIN_TIMEOUT)
                state["launcher_exit"] = proc.returncode
            except (OSError, subprocess.TimeoutExpired) as exc:
                fault("launcher_wait", exc)
            try:
                wait_empty()
                state["confirmed"] = "launcher_exit" in state
            except (OSError, AdmissionError) as exc:
                fault("job_accounting", exc)
        raise
    finally:
        if proc is not None and not state["confirmed"]:
            record["cleanup_deferred"] = True
            state["journal"] = str(journal)
        pending = sys.exc_info()[1]
        try:
            if proc is not None and not proc.stdin.closed:
                proc.stdin.close()
            if journal.exists():
                for line in journal.read_bytes().splitlines():
                    event = json.loads(line)
                    if "pid" in event:
                        record.update(consumer_started=True, consumer_pid=event["pid"])
                    if "returncode" in event:
                        record.update(consumer_returned=True, consumer_exit=event["returncode"])
                if state["confirmed"]:
                    journal.unlink()
        except (OSError, ValueError) as exc:
            fault("launcher_journal", exc)
            if pending is None:
                raise
        finally:
            try:
                job.close()
            except OSError as exc:
                fault("job_close", exc)
                if pending is None:
                    raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","workspace","output","manifest","bundle","trusted-supplier"):
        parser.add_argument("--"+name,required=True,type=Path)
    for name in ("release-anchor","material-anchor","supplier-sha256"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--saved-runs",type=Path,help="Owner directory with first and second recorded runs for the unit1 consumer")
    args=parser.parse_args()
    f=trusted_supply(args.trusted_supplier,args.supplier_sha256)
    record={}
    def unit(repo,env):
        path = PREFIX + "unit1_check.py"
        require(record["entry_permissions"].get(path) == "unit1", "ENTRY_NOT_AUTHORIZED")
        measured = digest(f.plain(repo/path).read_bytes())
        require(measured == record["deployed_sha256"][path], "ENTRY_BYTES")
        record["requested_entry"] = {"path":path, "sha256":measured, "function":"run"}
        return joined([sys.executable,"-B","-c","from unit1_check import run;import sys;sys.exit(run(sys.argv[1])['status']!='PASS')",
                               str(args.output/"unit1")],repo/PREFIX,env,record)
    try:
        protect_inputs(args.workspace,args.output,args.bundle,args.manifest,args.saved_runs,args.trusted_supplier)
        preflight(args.source,args.workspace,args.output,f)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({"diagnostic":str(exc),"consumer_started":False}),file=sys.stderr)
        return 7
    with (args.output/"release-view-result.json").open("x",encoding="utf8") as stream:
        try:
            return dispatch(args.source,args.workspace,args.output,args.manifest,args.release_anchor,args.bundle,args.material_anchor,f,unit,record,saved_runs=args.saved_runs)
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            record["diagnostic"]=str(exc)
            return 7
        finally:
            json.dump(record,stream,ensure_ascii=False,indent=2)


if __name__=="__main__":
    raise SystemExit(main())
