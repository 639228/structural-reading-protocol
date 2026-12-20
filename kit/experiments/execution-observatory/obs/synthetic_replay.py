"""Issue a comparison record only for the two reviewed offline transformations."""
import copy
import json
import sys
from pathlib import Path
from types import CodeType

from .auditor import verify
from .events import encoded, write_json
from .provenance import _active, files_digest, source_identity
from .source_loader import sha

HELPER_SHA = "6d40ba98c5fc933ec708193383230dda69ec2bb67ce613030236b9e0bf3ebadf"
TEST_SHA = "2e5f36a35634458c06dbbe6a63421efae499cf05945018bddf3df62a7753c1ee"
GATE_SHA_PATH = "historical-source/experiments/execution-observatory/obs/gate.py"
METHODS = {"AU03": "test_audit_AU03_consistent_hashes_not_historical_replay",
           "AU04": "test_audit_AU04_outside_validator"}


def reviewed(function, path, digest, names):
    module = sys.modules.get(function.__module__)
    if module is None or function.__globals__ is not module.__dict__ or Path(module.__file__).resolve() != path:
        return False
    data = path.read_bytes()
    if sha(data) != digest:
        return False
    code = compile(data, function.__code__.co_filename, "exec", dont_inherit=True)
    for name in names:
        choices = [v for v in code.co_consts if isinstance(v, CodeType) and v.co_name == name]
        if len(choices) != 1:
            return False
        code = choices[0]
    return code == function.__code__


def expected_change(scenario, files):
    gate = files["evidence/work/external_gate.json"]
    if scenario == "AU03":
        gate["reason_ja"] = "合成された誤必要性の自己申告。"
    else:
        judgment = "歴史的背景も含めて論じよ。"
        files["evidence/input/case.json"]["judgment"] = judgment
        gate["judgment"] = judgment
        for key, request in files.items():
            if key.startswith("evidence/request/"):
                message = request["messages"][-1]
                user = json.loads(message["content"])
                user["judgment"] = judgment
                message["content"] = encoded(user).decode()


def record_synthetic_rebuild(*, source, target, rebuild, mutate, scenario, issuance_id=None):
    source, target = Path(source).resolve(), Path(target).resolve()
    home = Path(__file__).resolve().parents[1]
    state = _active.get()
    if not state or not state[1]:
        if target.exists():
            raise ValueError("ISSUANCE_ALREADY_EXISTS")
        return rebuild(source, target, mutate), {}
    output, _, issued = state
    with issued.reserve(target, issuance_id) as ident:
        if scenario not in METHODS:
            return rebuild(source, target, mutate), {}
        return _rebuild(source, target, rebuild, mutate, scenario, home, output, issued, ident)


def _rebuild(source, target, rebuild, mutate, scenario, home, output, issued, ident):
    try:
        raw = (output / GATE_SHA_PATH).read_bytes()
    except OSError:
        return rebuild(source, target, mutate), {}
    identity = source_identity(source, raw)
    source_sha = files_digest(source)
    permitted = (identity and source.name == "frozen-A" and
                 reviewed(rebuild, home / "tests/supply_evidence_cases.py", HELPER_SHA, ["rebuild"]) and
                 reviewed(mutate, home / "tests_unit1/test_unit1.py", TEST_SHA, ["IndependentAudit", METHODS[scenario], "mutate"]))
    observed = []

    def observe(manifest, chains, files):
        original = copy.deepcopy((manifest, chains, files))
        expected_change(scenario, original[2])
        mutate(manifest, chains, files)
        observed.append(original == (manifest, chains, files))

    actual = rebuild(source, target, observe if permitted else mutate)
    if (not permitted or observed != [True] or actual.resolve() != target or
            files_digest(source) != source_sha or verify(target)["status"] != "PASS"):
        return actual, {}
    record = {"source": str(source), "source_sha256": source_sha, "source_identity": identity,
              "target": str(target), "target_sha256": files_digest(target), "scenario": scenario,
              "generator": "supply_evidence_cases.rebuild", "generator_sha256": HELPER_SHA,
              "mutator": METHODS[scenario], "reviewed_test_sha256": TEST_SHA}
    path = output / ("derivation-" + sha(str(target).encode()) + ".json")
    with issued.lock:
        with path.open("xb") as stream:
            stream.write(encoded(record))
        issued[target] = path, sha(encoded(record))
        issued.ids[target] = ident
    return actual, record
