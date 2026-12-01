"""Offline R9 broker. Run 'python -m obs.r9_start --help'."""
import argparse
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from . import r9_audit
from .full_audit import verify_saved
from .full_record import history_evidence, history_status, history_key
from .material_contract import checked_policy
from .r9_contract import (base_scope, checked_case, digest, dump_new, encoded, exact, keys, parse,
                          pin, projection, require, select, write_new)

MODULE_ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def guard_file(path):
    """Provider retains the only open handle to this pre-existing Windows file."""
    import ctypes
    import msvcrt
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,wintypes.LPVOID,
                       wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    handle = create(str(Path(path).resolve()),0x80000000,0,None,3,0x80,None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    fd = msvcrt.open_osfhandle(handle,os.O_RDONLY | os.O_BINARY)
    with os.fdopen(fd,"rb") as source:
        yield source


def child(command, cwd):
    return subprocess.Popen([sys.executable,"-I","-B","-X","utf8","-c",command],
                            cwd=cwd,env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR") if k in os.environ},
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)


def accepted_cause(link, norm, doc, receipt):
    if link is None or "cause" not in doc["questions"]:
        return None
    # The caller selects all independently held Unit 3 coordinates.
    try:
        prior = verify_saved(Path(link["run"]),Path(link["case"]),link["sha"],None,norm,
                             history_dir=Path(link["history"]), origin=Path(link["origin"]))
        if prior["verdict"] != "PASS_LIMITED":
            return None
        original_case = pin(Path(link["case"]),link["sha"])
        case = parse(original_case)
        result = parse((Path(link["run"])/"result.json").read_bytes())
        outcome = parse((Path(link["run"])/"outcome.json").read_bytes())
        key = history_key(case)
        evidence = history_evidence(Path(link["history"]),key)
        if history_status(evidence)!="complete" or not exact(evidence["result"],result):
            return None
        claim = parse((Path(link["history"])/(key+".claim")).read_bytes())
        if Path(claim["run"]).resolve()!=Path(link["origin"]).resolve():
            return None
        terminal = evidence["terminal"]
        if (terminal["journal_sha"] != digest((Path(link["run"])/"journal.jsonl").read_bytes())
                or terminal["outcome_sha"] != digest(encoded(outcome))):
            return None
        item = case["premise"].splitlines()[0].split("|")[3]
        if (case["format"]!="custody/1" or case["question"]!="condition" or not result["closure"]
                or result["mode"]!="FULL_START" or result["j"]!="satisfied"
                or case["scope"]!=[doc["actor"],doc["place"],doc["day"]] or item!=doc["obj"]):
            return None
        receipt.update(case=case,expected_case=link["sha"],case_bytes=original_case.hex(),
                       terminal=terminal,verification=prior,result=result,outcome=outcome,
                       journal_sha=digest((Path(link["run"])/"journal.jsonl").read_bytes()),
                       history_key=key)
        return {"condition":outcome["condition"],"scope":case["scope"],"item":item,"operation":"custody_and_presentation"}
    except (KeyError,OSError,TypeError,IndexError,ValueError):
        return None


class Broker:
    def __init__(self,pre,rows,case,procedure):
        self.pre,self.rows,self.case,self.procedure = pre,rows,case,procedure
        self.mode = r9_audit.admission_mode(pre)
        self.next = ("pre",None)
        self.wire = []
        self.result = None

    def after_pre(self):
        if self.mode in ("candidate","full","observe"):
            return ("register",self.mode)
        return ("later",None) if self.mode=="fact" else ("finish",None)

    def respond(self, raw):
        op,arg = parse(raw)
        allowed = self.next is not None and op == self.next[0] and (op=="finish" or exact(arg,self.next[1]))
        value = None
        if allowed:
            if op=="pre":
                self.next,value = ("decision",self.mode),self.pre
            elif op=="decision":
                self.next = self.after_pre()
            elif op=="register":
                self.next = ({"full":"body","candidate":"probe","observe":"later"}[arg],None)
                value = self.procedure
            elif op=="probe":
                value = select(self.rows,self.case["probe"])
                self.next = ("inspection",r9_audit.probe_status(self.pre,value))
            elif op=="inspection":
                self.next = ("register","full") if arg=="material" else ("finish",None)
            elif op=="body":
                value,self.next = self.rows,("finish",None)
            elif op=="later":
                value,self.next = dict(rows=self.rows,coverage=self.case["coverage"]),("finish",None)
            else:
                self.result,self.next = arg,None
        reply = encoded({"ok":allowed,"data":value})+b"\n"
        self.wire.append({"request":raw.hex(),"reply":reply.hex()})
        return reply


def checked_return(broker, raw, expected_op, reply):
    op,arg = parse(raw)
    permitted = expected_op is not None and op==expected_op[0] and (op=="finish" or exact(arg,expected_op[1]))
    data = None
    if permitted:
        if op=="pre":
            data=broker.pre
        elif op=="register":
            data=broker.procedure
        elif op=="probe":
            data=select(broker.rows,broker.case["probe"])
        elif op=="body":
            data=broker.rows
        elif op=="later":
            data=dict(rows=broker.rows,coverage=broker.case["coverage"])
    require(exact(parse(reply),dict(ok=permitted,data=data)), "EXCESS_OR_WRONG_RETURN")


def dispatch(broker, loc):
    command = "import sys;sys.path.insert(0,"+repr(str(MODULE_ROOT))+");from obs.r9_worker import run;run()"
    with tempfile.TemporaryDirectory() as cwd, child(command,cwd) as process:
        try:
            with (loc/"supply.jsonl").open("xb") as trace, (loc/"grants.jsonl").open("xb") as grants:
                for _ in range(16):
                    raw=process.stdout.readline(262144)
                    if not raw:
                        diagnostics=process.stderr.read(8192)
                        write_new(loc/"child-error.txt",diagnostics)
                    require(raw.endswith(b"\n"), "CHILD_PROTOCOL")
                    expected_op=broker.next
                    reply=broker.respond(raw)
                    try:
                        checked_return(broker,raw,expected_op,reply)
                    except ValueError:
                        dump_new(loc/"rejected-return.json",dict(request=raw.hex(),attempt_sha=digest(reply),sent=False))
                        raise
                    grants.write(encoded([parse(raw)[0],digest(reply)])+b"\n")
                    grants.flush()
                    os.fsync(grants.fileno())
                    process.stdin.write(reply)
                    process.stdin.flush()
                    trace.write(encoded(broker.wire[-1])+b"\n")
                    trace.flush()
                    os.fsync(trace.fileno())
                    if broker.next is None:
                        break
                require(broker.next is None, "CHILD_BUDGET")
                process.stdin.close()
                require(process.wait(timeout=15)==0,"CHILD_EXIT")
        finally:
            if process.poll() is None:
                process.kill()


def execute(case_path, expected, material_path, norm, authority, branch, seq, out, *, r8=None, guard=None):
    """Managers pin the manifest independently and select the ledger/branch/ordinal out of band."""
    out,authority,norm = Path(out),Path(authority),Path(norm)
    loc = r9_audit.slot(authority,branch,seq)
    require(authority.is_dir(), "AUTHORITY_UNAVAILABLE")
    loc.parent.mkdir(exist_ok=True)
    # Claim the sequence before reading any work. Never erase an interrupted claim.
    out.mkdir(parents=True,exist_ok=False)
    loc.mkdir(exist_ok=False)
    stage = "policy"
    try:
        norm_lines,index_lines = checked_policy(norm)
        procedure = (b"".join(norm_lines[4120:4317]+norm_lines[2267:2304]+norm_lines[2621:2643])
                     +b"".join(index_lines[20549:20580]+index_lines[20703:20726]+index_lines[21030:21059])).decode("utf8")
        stage = "history"
        parent,root,previous,scope,beat = r9_audit.load_chain(authority,branch,seq-1)
        stage = "admission"
        case_raw = pin(Path(case_path),expected)
        case = parse(case_raw)
        require(exact(case["chain"],[branch,seq,root,parent]), "MANIFEST_PARENT")
        raw = pin(Path(material_path),case["sha"])
        rows = checked_case(case,raw,seq)
        doc = case["request"]
        require(not seq or (base_scope(doc)==scope and case["coverage"]["beat"]>beat), "SCOPE_OR_ORDER")
        r8_receipt={}
        cause = accepted_cause(r8,norm,doc,r8_receipt)
        snap = dict(case=case,expected=expected,case_raw=case_raw.hex(),raw=raw.hex(),cause=cause,previous=previous,r8_receipt=r8_receipt,
                    parent=parent,root=root,procedure=procedure)
        dump_new(loc/"admission.json",snap)
        pre = projection(case,rows,cause,previous)
        broker = Broker(pre,rows,case,procedure)
        stage = "dispatch"
        with guard_file(guard) if guard is not None else nullcontext():
            dispatch(broker,loc)
        stage = "audit"
        dump_new(loc/"wire.json",broker.wire)
        require(exact(broker.result,r9_audit.expected_product(pre,rows,case)), "RETURN")
        r9_audit.check_wire(pre,rows,case,broker.result,broker.wire,procedure)
        saved = dict(branch=branch,seq=seq,parent=parent,root=root,result=broker.result)
        audit_delivery = r9_audit.delivery_report(pre,rows,case,broker.result)
        dump_new(loc/"routed-audit.json",audit_delivery)
        stage = "save"
        dump_new(out/"run.json",saved)
        stage = "delivery"
        terminal = dict(branch=branch,seq=seq,root=root,parent=parent,admission=digest(encoded(snap)),
                        product=digest(encoded(broker.result)),wire=digest(encoded(broker.wire)),
                        source_version=case["sha"],original_prediction=(previous or {}).get("prediction"),
                        observation=broker.result["observation"],before=(previous or {}).get("state"),
                        saved=digest(encoded(saved)),assessment=digest(encoded(audit_delivery)),delivery=broker.result["delivery"],
                        state=r9_audit.carry(broker.result,previous))
        dump_new(loc/"terminal.json",terminal)
        return saved
    except (OSError,ValueError,TypeError,IndexError,KeyError,subprocess.SubprocessError) as exc:
        # Preserve the acquisition stage and partial evidence, without retroactive completion.
        retained = digest((out/"run.json").read_bytes()) if (out/"run.json").exists() else None
        conflict = stage=="history" and isinstance(exc,ValueError) or str(exc) in ("MANIFEST_PARENT","SCOPE_OR_ORDER")
        failure = dict(retained_run=retained,verdict="VIOLATION" if conflict else "UNCONFIRMED",branch=branch,seq=seq,stage=stage,error=type(exc).__name__,reason=str(exc),
                       expected=expected,closed=False)
        dump_new(loc/"failure.json",failure)
        if not (out/"run.json").exists():
            dump_new(out/"run.json",failure)
        return failure


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("run","audit"))
    for key in ("authority","branch","out"):
        parser.add_argument("--"+key,required=True)
    parser.add_argument("--seq",required=True,type=int)
    for key in ("case","expected","material","norm","r8","guard"):
        parser.add_argument("--"+key)
    a=parser.parse_args()
    if a.mode=="audit":
        result=r9_audit.inspect_run(a.authority,a.branch,a.seq,a.out)
    else:
        if not all((a.case,a.expected,a.material,a.norm)):
            parser.error("run requires --case --expected --material --norm")
        link=parse(Path(a.r8).read_bytes()) if a.r8 else None
        result=execute(a.case,a.expected,a.material,a.norm,a.authority,a.branch,a.seq,a.out,r8=link,guard=a.guard)
    print(json.dumps(result,ensure_ascii=True))


if __name__=="__main__":
    main()
