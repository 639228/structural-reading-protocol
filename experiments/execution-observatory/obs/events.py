"""Durable append-only chains and content-addressed evidence references."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from .source_loader import sha


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def read_json(path):
    return json.loads(Path(path).read_bytes())


def write_json(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_bytes(encoded(value))
    temp.replace(path)


def read_chain(path):
    return [json.loads(line) for line in Path(path).read_bytes().splitlines() if line]


class EvidenceStore:
    def __init__(self, directory):
        self.path = Path(directory)
        self.path.mkdir(parents=True, exist_ok=False)
        self.run_id = self.path.name
        for name in ("events.jsonl", "audit_route.jsonl"):
            (self.path / name).touch()
        self.chains = {"events.jsonl": [], "audit_route.jsonl": []}

    def save(self, category, name, data):
        raw = data if isinstance(data, bytes) else encoded(data)
        relative = f"evidence/{category}/{name}"
        path = self.path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        return {"path": relative, "sha256": sha(raw), "size_bytes": len(raw)}

    def append(self, kind, actor="controller", refs=(), route=False, **fields):
        name = "audit_route.jsonl" if route else "events.jsonl"
        chain = self.chains[name]
        item = {"seq": len(chain) + 1, "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "run_id": self.run_id, "audit_unit_id": self.run_id + ":output-1",
                "actor": actor, "type": kind, "evidence_refs": list(refs),
                "prev_hash": chain[-1]["event_hash"] if chain else "0" * 64, **fields}
        item["event_hash"] = sha(encoded(item))
        with (self.path / name).open("ab") as stream:
            stream.write(encoded(item) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        chain.append(item)
        return item


def safe_evidence(directory, ref):
    root = Path(directory).resolve()
    path = (root / ref["path"]).resolve()
    if not path.is_relative_to(root / "evidence"):
        raise ValueError("Evidence path escapes evidence directory")
    return path
