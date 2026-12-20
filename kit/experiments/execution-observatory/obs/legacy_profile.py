"""Owner-reviewed legacy record/run pairs. Digests are independent of the input."""
import json
from pathlib import Path
import subprocess

from .provenance import REVISION, files_digest
from .source_loader import ROOT, sha

FIRST = "2096a4ec3617e07809740977d13ce4845cf40d1d"
BASE = "1913291d0197929a0b9657a066ef7358f7d69fde"
GATE = "23444165754fa1125aeeb87a5d68711f6b4814eb800c1008db9de815014bfd9f"
P = "063823e2e6509cbb05e631ab4e2ccfb25dc661d0224bc0f93fa1c64a1938c0d9"
H1 = "de29d690da4c5f0a0b8734a93a2e03e478a2ed6eb8e90c85a0d0a673f4155734"
H2 = "59cc6059622aa882a6ead239fa7fdec7968a7cbc017c7cb6c79feaced4ef64ea"
H1_PATH = "experiments/execution-observatory/runs/unit1-check-20261125T054201-ef8003d4/historical-result.json"
GATE_PATH = "experiments/execution-observatory/obs/gate.py"
RUNS = {
    "case-A": ("508e4bdfba297195cc7e56accbe598fd7a03841ec6f43fb6e2c43575290e3f17", "FIRST_API", (P,)),
    "frozen-A": ("c20f7a7bd96713048a2b919c70244c7c840baf9a08b5cbdec3382a651c4ed876", "FIXED_TEST", (H1,H2)),
    "frozen-B": ("372b5e3eafca8382930e164d05140f7cccbafbae8bcb87663bd8d4f4fb70591a", "FIXED_TEST", (H1,H2)),
    "test_audit_AU03_consistent_hashes_not_historical_replay":
        ("19196ec74ed52af1b320dba60cb0713c747abb0026fa0e4c379f199c047ed538", "LEGACY_SYNTHETIC", (H1,H2)),
    "test_audit_AU04_outside_validator":
        ("c14d33734926821d5a48e520d3ebc6d332e10f3f1157ab4d46f333b77d47f137", "LEGACY_SYNTHETIC", (H1,H2)),
}


def identity(directory, raw):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    row = RUNS.get(manifest.get("run_id"))
    if not row or sha(raw) != GATE:
        return None
    expected, role, allowed = row
    first = role == "FIRST_API"
    checkout = FIRST if first else REVISION
    if manifest.get("git_commit") != checkout or files_digest(directory) != expected:
        return None
    path = directory.parent / "preflight.json" if first else directory.parent.parent / "historical-result.json"
    try:
        data = path.read_bytes()
    except OSError:
        return None
    digest = sha(data)
    if digest not in allowed:
        return None
    record = json.loads(data)
    details = {}
    if first:
        if (record["head"] != FIRST or record["tracked_clean"] is not True or
                record["existing_files_before"][GATE_PATH] != GATE):
            return None
    else:
        if (record["revision"] != REVISION or record["successful"] is not True or
                record["source_sha256"][GATE_PATH] != GATE or record["run"] != 103 or
                record["success"] != 103 or record["returncode"] != 0):
            return None
        if digest == H2:
            origin = subprocess.run(["git", "-C", str(ROOT), "show", BASE + ":" + H1_PATH], capture_output=True)
            if (origin.returncode or sha(origin.stdout) != H1 or record["source_result_sha256"] != H1 or
                    record["reuse_kind"] != "PREVIOUS_MEASURED_RESULT_NOT_REEXECUTED"):
                return None
            details.update(reuse_kind=record["reuse_kind"], source_result_sha256=H1, newly_executed_tests=0)
        if role == "LEGACY_SYNTHETIC":
            details["historically_generated"] = False
    return {"kind": "SAVED_PREFLIGHT_RAW_HASH" if first else "PINNED_TEST_SOURCE_RECORD",
            "path": str(path), "sha256": digest, "recorded_commit": checkout,
            "role": role, "run_sha256": expected, **details}
