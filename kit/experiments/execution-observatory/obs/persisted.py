"""Read a sealed acceptance proof using an independently supplied digest and explicit locations."""
from dataclasses import dataclass
import json
import os
from pathlib import Path, PureWindowsPath
import re
import subprocess
import tempfile

from .auditor import audit
from .events import encoded, read_json, write_json
from .legacy_profile import GATE, GATE_PATH
from .provenance import REVISION
from .relocation import SourceSpec
from .source_loader import ROOT, sha


@dataclass(frozen=True)
class Proof:
    manifest: str
    expected: str
    execution: str
    target: str
    mapping: str


class Rejected(ValueError):
    def __init__(self, reason, code=4):
        super().__init__(reason)
        self.code = code


def require(condition, reason, code=4):
    if not condition:
        raise Rejected(reason, code)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "DUPLICATE_KEY")
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique)


def overlaps(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


def tree(path, copy_to=None):
    hashes = {}
    def raise_error(error):
        raise error
    for base, dirs, names in os.walk(path, onerror=raise_error):
        for name in dirs + names:
            item = Path(base, name)
            require(not item.is_symlink() and not os.path.isjunction(item), "PATH_OUTSIDE_ROOT")
        for name in names:
            item = Path(base, name)
            relative = item.relative_to(path)
            raw = item.read_bytes()
            hashes[relative.as_posix()] = sha(raw)
            if copy_to is not None:
                destination = copy_to / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(raw)
    return sha(encoded(hashes))


class Inputs:
    def __init__(self):
        self.files = {}
        self.runs = {}

    def read(self, path, expected=None, reason="MEMBER_DIGEST_MISMATCH"):
        raw = path.read_bytes()
        digest = sha(raw)
        require(expected is None or digest == expected, reason)
        self.files[path] = digest
        return parse(raw)

    def unchanged(self):
        require(all(sha(p.read_bytes()) == digest for p,digest in self.files.items())
                and all(tree(p) == digest for p,digest in self.runs.items()), "INPUT_CHANGED")

    def locations(self, proof, target, output, sources):
        path = Path(proof.mapping).resolve(strict=True)
        config = self.read(path)
        roots = {}
        for key, value in config["roots"].items():
            require(isinstance(value,str) and Path(value).is_absolute(), "ROOT_INVALID")
            root = Path(value).resolve(strict=True)
            require(root.is_dir() and not any(overlaps(root,r) for r in roots.values()), "AMBIGUOUS_ROOT")
            roots[key] = root
        paths = {}
        physical = set()
        for row in config["locations"]:
            name, component = row["id"], row["relative"]
            require(isinstance(name,str) and name not in paths, "AMBIGUOUS_ID")
            require(isinstance(component,str) and component and not PureWindowsPath(component).anchor and
                    ".." not in PureWindowsPath(component).parts and ":" not in component, "PATH_OUTSIDE_ROOT")
            root = roots[row["root"]]
            location = root
            for element in Path(component).parts:
                location = location / element
                require(not location.is_symlink() and not os.path.isjunction(location), "PATH_OUTSIDE_ROOT")
            location = location.resolve(strict=True)
            require(location.is_relative_to(root), "PATH_OUTSIDE_ROOT")
            info = location.stat()
            key = (info.st_dev, info.st_ino)
            require(key not in physical, "AMBIGUOUS_LOCATION")
            physical.add(key)
            paths[name] = location
        require(proof.target in paths and paths[proof.target] == target.resolve(strict=True), "RUN_BINDING_MISMATCH")
        if output is not None:
            protected = [*roots.values(), path, Path(proof.manifest).resolve(),
                         Path(sources.root or Path(sources.mapping).parent).resolve()]
            require(not output.exists() and all(not overlaps(output,p) for p in protected), "OUTPUT_COLLISION", 2)
        return paths


def linked_trace(inputs, paths, final, execution, source_id, snapshot):
    ledger = inputs.read(paths["ledger"], final["ledger_sha256"], "LEDGER_DIGEST_MISMATCH")
    require(ledger["schema"] == "fixed-execution/1" and ledger["execution_id"] == execution
            and ledger["revision"] == REVISION and ledger["gate_sha256"] == GATE, "LEDGER_BINDING")
    names = {"launch.json","child-observations.json","historical-result.json"}
    require(set(ledger["records"]) == names, "LEDGER_MEMBERS")
    records = {name:inputs.read(paths[name],ledger["records"][name]) for name in names}
    launch, child, result = (records[n] for n in ("launch.json","child-observations.json","historical-result.json"))
    require(launch["execution_id"] == child["execution_id"] == execution and
            launch["revision"] == child["revision"] == result["revision"] == REVISION and
            child["entry_sha256"] == launch["entry_sha256"] and result["execution_kind"] == "NEW_EXECUTION"
            and result["successful"] is True and result["newly_executed_tests"] == result["success"] == 103
            and result["source_sha256"] == launch["sources"] and launch["sources"][GATE_PATH] == GATE, "LAUNCH_IDENTITY")
    root = PureWindowsPath(child["git_work_tree"])
    for mod in ("obs.controller","obs.gate"):
        loaded = child["loaded"][mod]
        key = "experiments/execution-observatory/"+mod.replace(".","/")+".py"
        require(loaded["path"] == key and loaded["sha256"] == launch["sources"][key]
                and PureWindowsPath(loaded["origin"]) == root/key, "LOAD_IDENTITY")
    row = final["members"][source_id]
    name = source_id.split("/")[1]
    manifest = read_json(snapshot/"manifest.json")
    gate = read_json(snapshot/"evidence/work/external_gate.json")
    require(ledger["runs"][row["at_generation"]] == row["fingerprint"] and
            manifest["git_commit"] == launch["checkout"] and manifest["run_id"] == name == row["run_id"]
            and child["runs"][name] == [["controller","call"],["gate","call"],["gate","returned",sha(encoded(gate))],
            ["controller","returned",row["at_generation"]],["saved",sha((snapshot/"manifest.json").read_bytes())]],
            "RUN_BINDING_MISMATCH")
    return {"kind":"OBSERVED_PINNED_EXECUTION","execution_id":execution,"revision":REVISION,
            "ledger_sha256":final["ledger_sha256"]}


def validate_members(final):
    members = final["members"]
    originals = {"original/frozen-A","original/frozen-B"}
    require(originals <= members.keys(), "ORIGINAL_MISSING")
    targets = set()
    for key,row in members.items():
        require(key in originals or re.fullmatch(r"synthetic/[0-9a-f]{32}",key), "AMBIGUOUS_ID")
        require(isinstance(row["at_generation"],str) and row["at_generation"] not in targets,
                "AMBIGUOUS_ID")
        targets.add(row["at_generation"])
        if key in originals:
            require("source_id" not in row and row["run_id"] == key.split("/")[1], "RUN_BINDING_MISMATCH")
        else:
            require(row["source_id"] == "original/frozen-A" and row["scenario"] in ("AU03","AU04"),
                    "ISSUANCE_BINDING_MISMATCH")


def proof_check(directory, output, revision, sources, proof, derivation, scratch, result):
    provenance = result["proof_verification"]
    state = result["execution_state"]
    require(isinstance(proof,Proof) and all(isinstance(v,(str,Path)) and str(v).strip()
            for v in (proof.manifest,proof.expected,proof.execution,proof.target,proof.mapping))
            and revision == REVISION and derivation is None and isinstance(sources,SourceSpec)
            and (sources.root is None) != (sources.mapping is None), "PROOF_CONFIGURATION", 2)
    require(isinstance(proof.expected,str) and re.fullmatch("[a-f0-9]{64}",proof.expected), "ANCHOR_INVALID",2)
    inputs = Inputs()
    manifest_path = Path(proof.manifest).resolve()
    raw_manifest = manifest_path.read_bytes()
    measured = sha(raw_manifest)
    provenance["measured_manifest_sha256"] = measured
    require(measured == proof.expected, "ANCHOR_MISMATCH")
    inputs.files[manifest_path] = measured
    final = parse(raw_manifest)
    require(final["schema"] == "execution-proof/1" and final["execution_id"] == proof.execution
            and final["revision"] == revision, "EXECUTION_BINDING_MISMATCH")
    validate_members(final)
    require(proof.target in final["members"], "NOT_ISSUED")
    if output is not None:
        output = Path(output).resolve()
    row = final["members"][proof.target]
    source_id = row.get("source_id",proof.target)
    provenance["source_id"] = source_id
    run_ids = dict.fromkeys([source_id, proof.target])
    provenance["generation_locations"] = {
        key: final["members"][key]["at_generation"] for key in run_ids
    }
    paths = inputs.locations(proof,directory,output,sources)
    provenance["resolved_locations"] = {key: str(path) for key, path in paths.items()}
    for key in run_ids:
        location = paths[key]
        require(location.is_dir(), "RUN_BINDING_MISMATCH")
        dest = scratch / ("source" if key == source_id else "target")
        digest = tree(location,dest)
        inputs.runs[location] = digest
        member = final["members"][key]
        require(digest == member["fingerprint"] and read_json(dest/"manifest.json")["run_id"] == member["run_id"],
                "RUN_BINDING_MISMATCH")
    source = scratch/"source"
    identity = linked_trace(inputs,paths,final,proof.execution,source_id,source)
    target = source
    if source_id != proof.target:
        from .synthetic_replay import METHODS, HELPER_SHA, TEST_SHA
        target = scratch/"target"
        record = inputs.read(paths["derivation/"+proof.target],row["record_sha256"],"DERIVATION_DIGEST_MISMATCH")
        parent = final["members"][source_id]
        require(record["source_identity"] == identity and record["source"] == parent["at_generation"]
                and record["source_sha256"] == parent["fingerprint"] and record["target"] == row["at_generation"]
                and record["target_sha256"] == row["fingerprint"] and record["scenario"] == row["scenario"]
                and record["generator"] == "supply_evidence_cases.rebuild" and record["generator_sha256"] == HELPER_SHA
                and record["mutator"] == METHODS[row["scenario"]] and record["reviewed_test_sha256"] == TEST_SHA,
                "ISSUANCE_BINDING_MISMATCH")
        identity = {"kind":"SYNTHETIC_INPUT_COMPARISON","historically_generated":False,"source_identity":identity,
                    "derivation_sha256":row["record_sha256"]}
    result.update(audit(target,sources=sources))
    integrity = result["integrity"]["status"] == "PASS"
    if integrity and source != target:
        parent_integrity = audit(source,sources=sources)["integrity"]
        result["source_integrity"] = parent_integrity
        integrity = parent_integrity["status"] == "PASS"
    if not integrity:
        code, diagnostic = 3, "INTEGRITY_NOT_VERIFIED"
        replay = {"status":"NOT_EVALUATED","scope":"NONE","reason_code":diagnostic}
    else:
        from .evaluation import _compare
        raw = subprocess.check_output(["git","-C",str(ROOT),"show",REVISION+":"+GATE_PATH])
        require(sha(raw) == GATE, "GATE_IDENTITY")
        saved = read_json(target/"evidence/work/external_gate.json")
        state["gate_observation"] = "RETURN_UNCONFIRMED"
        replay = _compare(target,raw,saved,identity,{"scope":"GATE_ONLY","requested_revision":REVISION,
                          "full_environment":"UNCONFIRMED","status":"UNCONFIRMED"})
        code = {"PASS":0,"FAIL":5,"UNCONFIRMED":4}[replay["status"]]
        diagnostic = replay["reason_code"]
    compared = "actual_output" in replay
    if compared:
        # The fixed comparator exposes actual_output only after external_gate returned.
        state["gate_observation"] = "RETURNED"
        state["observed_comparison"] = replay["status"]
    else:
        state["gate_observation"] = "NOT_CALLED"
    replay.update(compared=compared, proof_verification=provenance, execution_state=state)
    result.update(historical_replay=replay, exit_code=code, compared=compared,
                  diagnostic=diagnostic, reason_code=replay["reason_code"], execution_id=proof.execution,
                  target_id=proof.target, expected_sha256=proof.expected)
    try:
        inputs.unchanged()
    except Exception as exc:
        state["input_check"] = "FAILED"
        state["assessment_validity"] = "UNCONFIRMED"
        # Keep the comparison and both audit axes as observations of the snapshot.
        return fail_result(result, 6, "INPUT_CHANGED", exc)
    state["input_check"] = "PASSED"
    state["assessment_validity"] = "INPUTS_VERIFIED"
    if output is not None:
        try:
            state["storage_operation"] = "CREATE_DIRECTORY"
            output.mkdir(parents=True, exist_ok=False)
            state["storage_operation"] = "WRITE_ASSESSMENT"
            # This value reaches the destination only after write_json atomically replaces it.
            state["result_storage"] = "SAVED"
            write_json(output/"assessment.json", result)
        except Exception as exc:
            state["result_storage"] = "FAILED"
            return fail_result(result, 6, type(exc).__name__, exc)
    return result


def initial_result(proof=None, directory=None, sources=None):
    def supplied(value):
        return str(value) if isinstance(value, (str, Path)) else None

    provenance = {
        "method": "EXTERNALLY_ANCHORED_FINAL_MANIFEST",
        "expected_manifest_sha256": supplied(getattr(proof, "expected", None)),
        "measured_manifest_sha256": None,
        "execution_id": supplied(getattr(proof, "execution", None)),
        "target_id": supplied(getattr(proof, "target", None)),
        "source_id": None, "generation_locations": {}, "resolved_locations": {},
        "supplied": {
            "manifest": supplied(getattr(proof, "manifest", None)),
            "map": supplied(getattr(proof, "mapping", None)), "target": supplied(directory),
            "source_root": supplied(getattr(sources, "root", None)),
            "source_map": supplied(getattr(sources, "mapping", None)),
        },
    }
    state = {"gate_observation": "NOT_CALLED", "observed_comparison": None,
             "input_check": "NOT_CHECKED", "assessment_validity": "UNCONFIRMED", "result_storage": "NOT_ATTEMPTED",
             "storage_operation": None}
    return {"compared": False, "integrity": {"status": "NOT_EVALUATED"},
            "normative_assessment": {"status": "NOT_EVALUATED"},
            "proof_verification": provenance, "execution_state": state,
            "historical_replay": {"scope": "GATE_ONLY", "status": "UNCONFIRMED",
                                  "compared": False, "proof_verification": provenance,
                                  "execution_state": state}}


def fail_result(result, code, detail, exception=None):
    reason = {2: "INVALID_PROOF_CONFIGURATION", 4: "HISTORICAL_CODE_IDENTITY_UNCONFIRMED",
              6: "PROOF_EXECUTION_ERROR"}[code]
    result.update(exit_code=code, reason_code=reason, diagnostic=detail)
    state = result["execution_state"]
    if exception is not None:
        state["exception_type"] = type(exception).__name__
    replay = result["historical_replay"]
    if not result["compared"]:
        replay.update(reason_code=reason, diagnostic=detail)
    elif state["input_check"] == "FAILED":
        replay.update(status="UNCONFIRMED", reason_code=reason, diagnostic=detail)
    return result


def failure(code, detail):
    return fail_result(initial_result(), code, detail)


def assess_proof(directory, output, revision, sources, proof, derivation):
    result = initial_result(proof, directory, sources)
    try:
        with tempfile.TemporaryDirectory(prefix="epv-") as temp:
            return proof_check(Path(directory), output, revision, sources, proof, derivation,
                               Path(temp), result)
    except Rejected as exc:
        return fail_result(result, exc.code, str(exc))
    except (FileNotFoundError, KeyError) as exc:
        return fail_result(result, 4, "MISSING_MEMBER:"+str(exc))
    except (ValueError, TypeError, IndexError) as exc:
        return fail_result(result, 4, "INVALID_RECORD:"+type(exc).__name__)
    except Exception as exc:
        return fail_result(result, 6, type(exc).__name__+":"+str(exc), exc)
