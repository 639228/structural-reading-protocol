"""Execution observations for the two pinned historical fixtures, scoped to one runner."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import os
from threading import RLock
from uuid import uuid4
from pathlib import Path

from .events import encoded, read_json, write_json
from .source_loader import sha

REVISION = "e0c4225a73b153dfff383d59b6a14517e2cbf670"
PREFIX = "experiments/execution-observatory/"
_active = ContextVar("pinned_execution_session", default=None)


def files_digest(directory):
    rows = {p.relative_to(directory).as_posix(): sha(p.read_bytes())
            for p in directory.rglob("*") if p.is_file()}
    return sha(encoded(rows))


def checked_runs(output, ticket, observations, child):
    """Parent cross-check of a completed child against the parent's launch ticket."""
    snapshot = output / "historical-source"
    if (observations["execution_id"] != ticket["execution_id"] or
            observations["revision"] != REVISION or ticket["revision"] != REVISION or
            observations["entry_sha256"] != ticket["entry_sha256"] or
            sha(child.read_bytes()) != ticket["entry_sha256"]):
        raise ValueError("LAUNCH_IDENTITY")
    for key, expected in ticket["sources"].items():
        if sha((snapshot / key).read_bytes()) != expected:
            raise ValueError("DEPLOYED_SOURCE")
    modules = observations["loaded"]
    expected_modules = {}
    for key in ticket["sources"]:
        if key.startswith(PREFIX) and key.endswith(".py"):
            parts = Path(key.removeprefix(PREFIX)).with_suffix("").parts
            name = parts[-1] if parts[0] == "tests" else ".".join(parts).removesuffix(".__init__")
            expected_modules[name] = key
    required = {"obs.controller", "obs.gate", "obs.source_loader", "obs.events"} | {
        name for name in expected_modules if name.startswith("test_")}
    if not required.issubset(modules):
        raise ValueError("LOAD_MISSING")
    for name, loaded in modules.items():
        key = expected_modules[name]
        if (loaded["path"] != key or loaded["sha256"] != ticket["sources"][key] or
                Path(loaded["origin"]) != (snapshot / key).resolve()):
            raise ValueError("LOAD_IDENTITY")
    runs = {}
    for name in ("frozen-A", "frozen-B"):
        directory = (output / "historical-runs" / name).resolve()
        gate = read_json(directory / "evidence/work/external_gate.json")
        expected = [["controller", "call"], ["gate", "call"], ["gate", "returned", sha(encoded(gate))],
                    ["controller", "returned", str(directory)], ["saved", sha((directory / "manifest.json").read_bytes())]]
        if observations["runs"][name] != expected or read_json(directory / "manifest.json")["run_id"] != name:
            raise ValueError("RUN_CALL_RETURN_SAVE")
        runs[str(directory)] = files_digest(directory)
    return runs


def seal(output, ticket, child, fresh=None):
    launch = output / "launch.json"
    if read_json(launch) != ticket:
        raise ValueError("LAUNCH_CHANGED")
    trace = output / "child-observations.json"
    runs = checked_runs(output, ticket, read_json(trace), child)
    ledger = {"schema": "fixed-execution/1", "execution_id": ticket["execution_id"], "revision": REVISION,
              "gate_sha256": ticket["sources"][PREFIX + "obs/gate.py"], "runs": runs,
              "records": {p.name: sha(p.read_bytes()) for p in (launch, trace, output / "historical-result.json")}}
    write_json(output / "execution-ledger.json", ledger)
    digest = sha(encoded(ledger))
    if fresh is not None:
        fresh.bind(output, ticket["execution_id"], digest)
    return digest


@contextmanager
def session(output, ledger_sha, *, fresh=None):
    if fresh is not None:
        fresh.claim(output, ledger_sha)
    token = _active.set((output.resolve(), ledger_sha, Issued(fresh)))
    try:
        yield
    finally:
        _active.reset(token)


def source_identity(directory, raw):
    state = _active.get()
    if not state or not state[1]:
        return None
    output, digest, _ = state
    path = output / "execution-ledger.json"
    try:
        data = path.read_bytes()
        if sha(data) != digest:
            return None
        import json
        ledger = json.loads(data)
        if (ledger["gate_sha256"] != sha(raw) or ledger["runs"].get(str(directory.resolve())) != files_digest(directory)
                or any(sha((output / n).read_bytes()) != h for n, h in ledger["records"].items())):
            return None
        return {"kind": "OBSERVED_PINNED_EXECUTION", "execution_id": ledger["execution_id"],
                "ledger_sha256": digest, "revision": REVISION}
    except (OSError, KeyError, ValueError, TypeError):
        return None


def required_identity(directory, raw, derivation):
    state = _active.get()
    if derivation is not None:
        if not state or not isinstance(derivation, dict):
            return True, None
        target = directory.resolve()
        try:
            path, digest = state[2][target]
            if sha(path.read_bytes()) != digest or sha(encoded(derivation)) != digest:
                return True, None
            parent = source_identity(Path(derivation["source"]), raw)
            if (parent != derivation["source_identity"] or not parent or
                    derivation["target"] != str(target) or
                    derivation["source_sha256"] != files_digest(Path(derivation["source"])) or
                    files_digest(target) != derivation["target_sha256"]):
                return True, None
            return True, {"kind": "SYNTHETIC_INPUT_COMPARISON", "historically_generated": False,
                          "source_identity": parent, "derivation_sha256": digest}
        except (KeyError, OSError, ValueError, TypeError):
            return True, None
    if state and directory.resolve().is_relative_to(state[0]) and state[1] is not None:
        return True, source_identity(directory, raw)
    return False, None


class FreshLaunch:
    """One-use handoff from the parent that launched and checked this child."""
    def __init__(self, output):
        self.output = output.resolve()
        self.execution_id = uuid4().hex
        self.anchor = None
        self.claimed = False

    def bind(self, output, execution_id, digest):
        if self.anchor is not None or self.output != output.resolve() or self.execution_id != execution_id:
            raise ValueError("FRESH_LAUNCH_MISMATCH")
        self.anchor = digest

    def claim(self, output, digest):
        if self.claimed or not self.anchor or self.anchor != digest or self.output != output.resolve():
            raise ValueError("NO_FRESH_ISSUING_SESSION")
        self.claimed = True


class Issued(dict):
    def __init__(self, fresh=None):
        super().__init__()
        self.fresh = fresh
        self.ids = {}
        self.confirmed = {}
        self.originals_compared = set()
        self.lock = RLock()
        self.pending = set()
        self.closed = False

    @contextmanager
    def reserve(self, target, proposed):
        ident = uuid4().hex if proposed is None else proposed
        with self.lock:
            if (not isinstance(ident, str) or len(ident) != 32 or
                    any(c not in "0123456789abcdef" for c in ident)):
                raise ValueError("ISSUANCE_ID_INVALID")
            if (self.closed or target.exists() or target in self or ident in self.ids.values()
                    or any(t == target or i == ident for t,i in self.pending)):
                raise ValueError("ISSUANCE_ALREADY_EXISTS")
            self.pending.add((target, ident))
        try:
            yield ident
        finally:
            with self.lock:
                self.pending.remove((target, ident))


def confirm(directory, identity):
    state = _active.get()
    if state and identity.get("kind") == "OBSERVED_PINNED_EXECUTION":
        with state[2].lock:
            if not state[2].closed:
                state[2].originals_compared.add(directory.resolve())
    if state and identity.get("kind") == "SYNTHETIC_INPUT_COMPARISON":
        issued = state[2]
        path = directory.resolve()
        with issued.lock:
            if not issued.closed and path in issued and issued[path][1] == identity["derivation_sha256"]:
                issued.confirmed[path] = identity["derivation_sha256"]


def finish(output, receipt, trial):
    from .legacy_profile import GATE
    state = _active.get()
    if not state or state[0] != output or not state[1] or state[2].fresh is None:
        raise ValueError("NO_FRESH_ISSUING_SESSION")
    _, anchor, issued = state
    receipt = Path(receipt).resolve()
    final = output / "final-proof.json"
    if not trial or receipt.exists() or receipt.is_relative_to(output) or final.exists():
        raise ValueError("PROOF_DESTINATION")
    raw = (output / "historical-source/experiments/execution-observatory/obs/gate.py").read_bytes()
    if sha(raw) != GATE:
        raise ValueError("GATE_CHANGED")

    def gather():
        data = (output / "execution-ledger.json").read_bytes()
        ledger = json.loads(data)
        if sha(data) != anchor or ledger["revision"] != REVISION:
            raise ValueError("LEDGER_CHANGED")
        execution = ledger["execution_id"]
        if issued.fresh.execution_id != execution:
            raise ValueError("FRESH_LAUNCH_MISMATCH")
        members = {}
        for name in ("frozen-A", "frozen-B"):
            run = output / "historical-runs" / name
            _, identity = required_identity(run, raw, None)
            if not identity or identity["execution_id"] != execution or run not in issued.originals_compared:
                raise ValueError("ORIGINAL_CHANGED")
            members["original/" + name] = {"at_generation": str(run), "run_id": name,
                                           "fingerprint": ledger["runs"][str(run)]}
        if set(issued) != set(issued.ids) or len(set(issued.ids.values())) != len(issued):
            raise ValueError("ISSUANCE_REGISTRY_MISMATCH")
        scenarios = []
        for run,(path,digest) in issued.items():
            record = json.loads(path.read_bytes())
            _, identity = required_identity(run, raw, record)
            if not identity or issued.confirmed.get(run) != digest:
                raise ValueError("ISSUANCE_NOT_CONFIRMED")
            if receipt.is_relative_to(run):
                raise ValueError("PROOF_DESTINATION")
            ident = issued.ids[run]
            members["synthetic/"+ident] = {"at_generation": str(run), "run_id": record_run_id(run),
                "fingerprint": files_digest(run), "source_id": "original/frozen-A",
                "record_sha256": digest, "scenario": record["scenario"]}
            scenarios.append(record["scenario"])
        if sorted(scenarios) != ["AU03","AU04"] or issued.pending:
            raise ValueError("REQUIRED_ISSUANCES_MISSING")
        return encoded({"schema":"execution-proof/1", "execution_id":execution,
                        "revision":REVISION, "ledger_sha256":anchor, "members":members})

    with issued.lock:
        if issued.closed:
            raise ValueError("SESSION_CLOSED")
        body = gather()
        tmp = output / (".proof-"+uuid4().hex)
        try:
            tmp.write_bytes(body)
            if gather() != body:
                raise ValueError("SEAL_INPUT_CHANGED")
            # Atomic publication with no overwrite. The receipt is delivered only after publication.
            os.link(tmp, final)
        finally:
            tmp.unlink(missing_ok=True)
        issued.closed = True
        entry = {"execution_id":json.loads(body)["execution_id"], "schema":"execution-proof/1",
                 "sha256":sha(body), "collected_utc":datetime.now(timezone.utc).isoformat(),
                 "issuer":"unit1_check", "recipient":"offline-review-custodian", "trial_id":trial,
                 "issuer_pid":os.getpid()}
        try:
            with receipt.open("xb") as stream:
                try:
                    stream.write(encoded(entry))
                    stream.flush()
                    os.fsync(stream.fileno())
                except BaseException:
                    stream.close()
                    receipt.unlink()
                    raise
        except BaseException:
            final.unlink()
            raise
        return entry


def record_run_id(directory):
    return json.loads((directory / "manifest.json").read_bytes())["run_id"]
