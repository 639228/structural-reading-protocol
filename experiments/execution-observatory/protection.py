"""Pinned baseline bytes and run-time immutability are independent requirements."""
import json
import subprocess
from pathlib import Path

from obs.source_loader import ROOT, sha

BASELINE = "f43f80ee1023b816c97cee33945e3513e3744253"
MVP_PREFIX = "experiments/execution-observatory/"


class ProtectedFiles:
    def __init__(self, repository=ROOT, worktree=None):
        self.repository = Path(repository)
        self.worktree = Path(worktree) if worktree is not None else self.repository
        # Both the path set and reference bytes come from an immutable commit,
        # never HEAD, the current index, or a newly observed working-file hash.
        legacy = json.loads(self.blob(MVP_PREFIX + "runs/protected-files.json"))
        self.paths = tuple(sorted(legacy["after_sha256"]))
        tree = subprocess.check_output([
            "git", "-C", str(self.repository), "ls-tree", "-r", "--name-only", "-z", BASELINE])
        outside = {p.decode("utf-8") for p in tree.split(b"\0")
                   if p and not p.decode("utf-8").startswith(MVP_PREFIX)}
        if len(self.paths) != 39 or set(self.paths) != outside:
            raise ValueError("Pinned baseline protection path set is invalid")
        self.expected = {path: sha(self.blob(path)) for path in self.paths}

    def blob(self, path):
        # check_output returns bytes: do not decode/re-encode normative content.
        return subprocess.check_output([
            "git", "-C", str(self.repository), "show", f"{BASELINE}:{path}"])

    def snapshot(self):
        result = {}
        for path in self.paths:
            try:
                result[path] = {"sha256": sha((self.worktree / path).read_bytes()), "error": None}
            except OSError as exc:
                result[path] = {"sha256": None, "error": type(exc).__name__}
        return result

    def evaluate(self, before, after):
        def valid(entry):
            return isinstance(entry, dict) and entry.get("error") is None and bool(entry.get("sha256"))

        def differences(snapshot):
            return [path for path in self.paths if not valid(snapshot.get(path))
                    or snapshot[path]["sha256"] != self.expected[path]]

        before_bad, after_bad = differences(before), differences(after)
        same_set = set(before) == set(after) == set(self.paths)
        changed = [path for path in self.paths
                   if not valid(before.get(path)) or not valid(after.get(path))
                   or before[path]["sha256"] != after[path]["sha256"]]
        return {
            "baseline_reference": BASELINE, "protected_file_count": len(self.paths),
            "baseline_match": {"status": "PASS" if same_set and not before_bad and not after_bad else "FAIL",
                               "before_mismatches": before_bad, "after_mismatches": after_bad,
                               "reference_kind": "PINNED_GIT_BLOB_RAW_BYTES"},
            "runtime_immutability": {"status": "PASS" if same_set and not changed else "FAIL",
                                     "changed_or_unreadable": changed},
            "path_set_matches": same_set, "expected_sha256": self.expected,
            "before": before, "after": after,
            "historical_crlf_record": f"{BASELINE}:{MVP_PREFIX}runs/protected-files.json",
        }
