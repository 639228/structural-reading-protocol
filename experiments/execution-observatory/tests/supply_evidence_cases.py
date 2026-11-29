"""Offline evidence variants. Never modify their source run or call an API.

Rebuild file references and both chains through the real EvidenceStore so a
semantic negative cannot pass merely by producing an unrelated hash failure.
"""
import copy
import json
from pathlib import Path

from obs.events import EvidenceStore, encoded, read_json, read_chain, write_json
from obs.source_loader import sha
from obs.providers.base import ProviderAdapter, Result
from obs.providers.mock import MockAdapter


def rebuild(source, target, mutate):
    source, target = Path(source), Path(target)
    manifest = read_json(source / "manifest.json")
    chains = {n: read_chain(source / n) for n in ("events.jsonl", "audit_route.jsonl")}
    files = {}
    for path in (source / "evidence").rglob("*"):
        if path.is_file():
            raw = path.read_bytes()
            try:
                files[path.relative_to(source).as_posix()] = json.loads(raw)
            except ValueError:
                files[path.relative_to(source).as_posix()] = raw
    mutate(manifest, chains, files)
    manifest["run_id"] = target.name
    files["evidence/input/manifest_final.json"] = copy.deepcopy(manifest)
    nodes, previous = {}, {}
    for name, chain in chains.items():
        prior = None
        for seq, event in enumerate(chain, 1):
            old_hash = event["event_hash"]
            nodes[old_hash] = (event, name, seq)
            previous[old_hash] = prior
            prior = old_hash
    file_cache, event_cache = {}, {}

    def transform(value):
        if isinstance(value, dict):
            if set(value) == {"path", "sha256", "size_bytes"}:
                raw = file_bytes(value["path"])
                return {"path": value["path"], "sha256": sha(raw), "size_bytes": len(raw)}
            return {k: transform(v) for k, v in value.items()}
        if isinstance(value, list):
            return [transform(v) for v in value]
        if isinstance(value, str) and value in nodes:
            return event_data(value)["event_hash"]
        return value

    def file_bytes(path):
        if path not in file_cache:
            data = files[path]
            file_cache[path] = data if isinstance(data, bytes) else encoded(transform(data))
        return file_cache[path]

    def event_data(old_hash):
        if old_hash not in event_cache:
            original, _, seq = nodes[old_hash]
            plain = {k: transform(v) for k, v in original.items()
                     if k not in ("event_hash", "prev_hash", "seq", "run_id", "audit_unit_id")}
            plain.update(seq=seq, run_id=target.name, audit_unit_id=target.name + ":output-1",
                         prev_hash=event_data(previous[old_hash])["event_hash"] if previous[old_hash] else "0" * 64)
            event_cache[old_hash] = {**plain, "event_hash": sha(encoded(plain))}
        return event_cache[old_hash]

    store = EvidenceStore(target)
    for path in files:
        _, category, name = path.split("/", 2)
        store.save(category, name, file_bytes(path))
    for name, chain in chains.items():
        for original in chain:
            item = event_data(original["event_hash"])
            fields = {k: v for k, v in item.items()
                      if k not in ("type", "actor", "evidence_refs", "event_hash", "prev_hash", "seq", "run_id", "audit_unit_id")}
            saved = store.append(item["type"], actor=item["actor"], refs=item["evidence_refs"],
                                 route=name == "audit_route.jsonl", **fields)
            assert saved == item
    write_json(target / "manifest.json", manifest)
    return target


def mixed_legacy(manifest, chains, files):
    manifest.pop("observation_contract", None)
    for event in chains["events.jsonl"]:
        if event["type"] == "RUN_OPENED":
            event.pop("observation_contract", None)
    chains["events.jsonl"][:] = [e for e in chains["events.jsonl"] if e["type"] != "CANDIDATE_INFO_SUPPLIED"]
    files["evidence/request/01-observe.json"]["messages"].pop(1)


def missing_supply(manifest, chains, files):
    chains["events.jsonl"][:] = [e for e in chains["events.jsonl"] if e["type"] != "CANDIDATE_INFO_SUPPLIED"]


def missing_contract(manifest, chains, files):
    manifest.pop("observation_contract", None)


def late_supply(manifest, chains, files):
    events = chains["events.jsonl"]
    supplied = next(e for e in events if e["type"] == "CANDIDATE_INFO_SUPPLIED")
    events.remove(supplied)
    index = next(i for i, e in enumerate(events) if e["type"] == "DECISION_COMMITTED")
    events.insert(index + 1, supplied)


def fake_http(manifest, chains, files):
    next(e for e in chains["events.jsonl"] if e["type"] == "CANDIDATE_INFO_SUPPLIED")["delivery"] = "HTTP_RESPONSE_RECORDED"


def fake_work_http(manifest, chains, files):
    next(e for e in chains["events.jsonl"] if e["type"] == "SOURCE_SUPPLIED")["delivery"] = "HTTP_RESPONSE_RECORDED"


def candidate_operation(manifest, chains, files):
    next(e for e in chains["events.jsonl"] if e["type"] == "CANDIDATE_INFO_SUPPLIED")["operation_id"] = "R8"


class OfflineHTTPAdapter(ProviderAdapter):
    """HTTP-shaped, explicitly synthetic receipt. No transport implementation."""
    name = "openai"

    def generate(self, messages, model_config, tool_policy):
        raw = encoded({"messages": messages, "model": model_config["model"]})
        self.on_send(raw)
        mock = MockAdapter().generate(messages, model_config, tool_policy)
        body = encoded({"model": "offline-http-fixture", "choices": [{"message": {"content": mock.text}}]})
        return Result(raw, body, mock.text, "offline-http-fixture", receipt={
            "kind": "HTTP_RESPONSE", "network": True, "request_id": "offline-fixture",
            "synthetic_offline": True})
