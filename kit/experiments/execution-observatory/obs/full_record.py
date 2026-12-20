"""Finite input, separate custody receipts, exclusive history and local evidence."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from . import material_audit
from .events import encoded, safe_evidence
from .material_contract import INDEX_SHA, POLICY_SHA, keys, load_request, parse, require, token

VERSION = "R8_FULL_RECORD_1"


def digest(raw):
    return sha256(raw).hexdigest()


def exact(left, right):
    return encoded(left) == encoded(right)


def pin(path, expected):
    raw = path.read_bytes()
    require(digest(raw) == expected, "ANCHOR_MISMATCH")
    return raw


def write_new(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        import os
        os.fsync(stream.fileno())


def iso(value):
    require(type(value) is str and date.fromisoformat(value).isoformat() == value, "CALENDAR_DAY")
    return value


def record(raw):
    doc = parse(raw)
    keys(doc, ("version", "question", "scope", "premise", "format", "payload_sha",
               "edition", "prediction", "prior_sha", "continuation"))
    require(doc["version"] == VERSION and doc["format"] in ("custody/1", "waiver/1", "index/1", "note/1"), "GRAMMAR")
    require(doc["question"] in ("condition", "item", "relation", "relation_and_exceptions"), "J")
    scope = doc["scope"]
    require(type(scope) is list and len(scope) == 3 and all(token(v) for v in scope[:2]), "SCOPE")
    iso(scope[2])
    require(doc["continuation"] in ("new", "carry", "reentry") and token(doc["edition"]), "EDITION")
    import re
    for name in ("payload_sha", "prior_sha"):
        val = doc[name]
        require((name == "prior_sha" and val is None) or
                (type(val) is str and re.fullmatch("[0-9a-f]{64}", val)), "DIGEST")
    require((doc["format"] == "waiver/1") == (doc["prior_sha"] is not None), "PRIOR_CONTRACT")
    # Closed, pre-readable statements. No effective interval or computed relation in this grammar.
    require(type(doc["premise"]) is str and 0 < len(doc["premise"]) <= 4096, "PREMISE_TYPE")
    lines = doc["premise"].splitlines()
    forms = {"custody/1": ("選択預託", "期間保管", "原本提示"), "waiver/1": ("免除条項",),
             "index/1": ("受付索引",), "note/1": ("予測", "要求")}
    rows = [line.split("|") for line in lines]
    kinds = [row[0] for row in rows]
    if doc["format"] == "note/1":
        require(len(kinds) == 1 and kinds[0] in forms["note/1"], "STATEMENT")
    else:
        require(tuple(kinds) == forms[doc["format"]], "STATEMENT")
    for row in rows:
        if row[0] == "選択預託":
            require(len(row) == 5 and all(token(v) for v in row[1:4]), "CHOICE")
            iso(row[4])
        else:
            require(len(row) == 3 and all(token(v) for v in row[1:]), "HEADER")
    forecast = doc["prediction"]
    if forecast is not None:
        keys(forecast, ("source", "basis", "scope", "recorded", "hypothesis"))
        require(doc["format"] == "waiver/1" and forecast["source"] == "prior_period_note"
                and forecast["hypothesis"] == "waiver_applies" and exact(forecast["scope"], scope)
                and iso(forecast["recorded"]) < scope[2]
                and forecast["basis"] == "|".join(["前期免除", *scope[:2], forecast["recorded"]]), "FORECAST_ORIGIN")
    return doc


def prior_facts(base, expected, norm):
    """Inspect only independently pinned bytes, preserving the historical run name."""
    manifest = parse(pin(base / "receipt.json", expected))
    keys(manifest, ("run", "files", "catalog_sha", "norm", "index"))
    require(token(manifest["run"]) and manifest["norm"] == POLICY_SHA and manifest["index"] == INDEX_SHA
            and digest(norm.read_bytes()) == POLICY_SHA, "PRIOR_POLICY")
    root = base / "sealed"
    files = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    require(set(files) == set(manifest["files"]), "PRIOR_SET")
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        for rel, p in files.items():
            require(p.resolve() == p and (rel.startswith("inputs/") or rel.startswith(manifest["run"] + "/")), "PRIOR_PATH")
            raw = pin(p, manifest["files"][rel])
            copy = dest / rel
            copy.parent.mkdir(parents=True, exist_ok=True)
            write_new(copy, raw)
        run = dest / manifest["run"]
        anchor = manifest["catalog_sha"]
        assessment = material_audit.audit(run, anchor)
        summary = parse((run / "result.json").read_bytes())
        require(exact(summary, {"decision": "LIMITED_PROBE", "audit": assessment, "api_calls": 0, "failure": None})
                and assessment["verdict"] == "PASS_LIMITED", "PRIOR_INCOMPLETE")
        events = material_audit.checked_chain(run, "events.jsonl")
        routes = material_audit.checked_chain(run, "audit_route.jsonl")
        require([e["type"] for e in routes] == ["REGISTERED", "AUDIT_HANDOFF", "DELIVERED"]
                and routes[1]["target"] == "R8" and routes[2]["assessment"] == assessment["verdict"], "PRIOR_DELIVERY")

        def raw(e):
            return safe_evidence(run, e["evidence_refs"][0]).read_bytes()

        by_kind = {e["type"]: e for e in events}
        inputs = dest / "inputs"
        req_raw = raw(by_kind["REQUEST"])
        cat_raw = raw(by_kind["CATALOG"])
        require(req_raw == (inputs / "request.json").read_bytes() and cat_raw == pin(inputs / "catalog.json", anchor), "PRIOR_INPUT")
        req = load_request(req_raw)
        from .material_contract import load_catalog, read_window
        catalog = load_catalog(cat_raw, anchor)
        for e in events:
            if e["type"] == "READ_RETURN":
                require(raw(e) == read_window(inputs, catalog, e["field"]), "PRIOR_QUOTE")
        stop = parse(raw(by_kind["STOP"]))
        return {"run": run.name, "scope": [req["actor"], req["target"], req["day"]], "question": req["question"],
                "stop": stop, "observation": parse(raw(by_kind["RESULT_SAVED"]))}


def access_receipt(path):
    if path.resolve() != path:
        return {"kind": "indirect", "bytes": None}
    try:
        with path.open("rb") as stream:
            length = stream.seek(0, 2)
        return {"kind": "file", "bytes": length}
    except (OSError, ValueError):
        return {"kind": "unavailable", "bytes": None}


def available(path):
    try:
        if path.resolve() != path or not path.is_file():
            return False
        with path.open("rb") as stream:
            return 0 < stream.seek(0, 2) <= 8192
    except OSError:
        return False


def project(doc, access, prior):
    return {k: doc[k] for k in ("question", "scope", "premise", "format", "continuation", "prediction")} | {
        "available": access, "prior": prior}


def history_key(doc):
    # The pinned body identifies the material revision; changing only its display label creates no new work.
    fields = ("version", "scope", "question", "format", "premise", "payload_sha", "prior_sha")
    return digest(encoded({k: doc[k] for k in fields}))


def family_key(doc):
    return digest(encoded([doc[k] for k in ("version", "format", "scope", "question")]))


def earlier_operations(path, family, current):
    related = []
    for p in sorted(path.glob("*.claim")):
        claim = parse(p.read_bytes())
        if claim.get("family") != family or claim.get("key") == current:
            continue
        evidence = history_evidence(path, claim["key"])
        related.append({"key": claim["key"], "material": claim["material"], "family": family,
                        "status": history_status(evidence), "terminal": evidence["terminal"]})
    return related


def init_history(path):
    path.mkdir(exist_ok=False)
    write_new(path / "VERSION", VERSION.encode())


def history_evidence(path, key):
    evidence = {"key": key, "version": None, "claim": None, "terminal": None, "result": None, "error": False}
    try:
        evidence["version"] = (path / "VERSION").read_text("ascii")
        claim, end = (path / (key + suffix) for suffix in (".claim", ".end"))
        if claim.exists():
            owner = parse(claim.read_bytes())
            keys(owner, ("key", "run", "family", "material"))
            location = Path(owner["run"])
            require(owner["key"] == key and location.is_absolute(), "CLAIM")
            evidence["claim"] = {"key": key, "run_id": location.name}
        if end.exists():
            require(evidence["claim"] is not None, "ORPHAN_END")
            terminal = parse(end.read_bytes())
            evidence["terminal"] = terminal
            evidence["result"] = parse(pin(location / "result.json", terminal["result_sha"]))
            require(digest((location / "journal.jsonl").read_bytes()) == terminal["journal_sha"], "HISTORY_JOURNAL")
            outcome_path = location / "outcome.json"
            require((digest(outcome_path.read_bytes()) if outcome_path.exists() else None) == terminal["outcome_sha"],
                    "HISTORY_OUTCOME")
    except (OSError, ValueError, TypeError, KeyError):
        evidence["error"] = True
    return evidence


def history_receipt_path(directory, origin):
    """The caller selects the trusted ledger and original run, never the journal."""
    import os
    locator = os.path.normcase(str(Path(origin).resolve()))
    return Path(directory) / (digest(locator.encode("utf8")) + ".observation")


def observe_history(directory, out, key, family, case_sha):
    snapshot = history_evidence(directory, key)
    earlier = earlier_operations(directory, family, key)
    if snapshot["version"] == VERSION:
        # A write-once receipt of this read, before PRE, decision or claim.
        binding = {"case": case_sha, "key": key, "history": snapshot, "earlier": earlier}
        write_new(history_receipt_path(directory, out), digest(encoded(binding)).encode("ascii"))
    return snapshot, earlier


def history_status(e):
    if e["error"] or e["version"] != VERSION:
        return "unknown"
    if e["terminal"] is None:
        return "processing" if e["claim"] else "empty"
    r, terminal = e["result"], e["terminal"]
    if not isinstance(r, dict) or not isinstance(terminal, dict) or set(terminal) != {"result_sha", "sufficient", "journal_sha", "outcome_sha"}:
        return "unknown"
    sufficient = r.get("closure") is True and r.get("j") == "satisfied" and r.get("audit", {}).get("verdict") == "PASS_LIMITED"
    if digest(encoded(r)) != terminal["result_sha"] or r.get("key") != e["key"] or terminal["sufficient"] is not sufficient:
        return "unknown"
    return "complete" if sufficient else "abnormal"


class Journal:
    def __init__(self, directory):
        directory.mkdir(exist_ok=False)
        self.path = directory / "journal.jsonl"
        self.prev = "0" * 64
        self.seq = 0

    def append(self, kind, value):
        self.seq += 1
        entry = {"unit": self.path.parent.name, "seq": self.seq, "prev": self.prev, "kind": kind, "value": value}
        self.prev = digest(encoded(entry))
        with self.path.open("ab") as f:
            f.write(encoded({**entry, "hash": self.prev}) + b"\n")
            f.flush()
            import os
            os.fsync(f.fileno())
        return self.prev


def bind_probe(folder,anchor,scope):
    """Issue a prior receipt over re-audited, limited evidence. Never grant a start."""
    from .events import read_json
    from .text_evidence import stamp
    folder=Path(folder).resolve()
    root=folder/"u2"
    own=material_audit.audit(root,anchor)
    require(own["verdict"]=="PASS_LIMITED" and read_json(root/"result.json")["audit"]==own,"PRIOR_AUDIT")
    events=material_audit.checked_chain(root,"events.jsonl")
    routes=material_audit.checked_chain(root,"audit_route.jsonl")
    def obj(kind):
        row=next(e for e in events if e["type"]==kind)
        return parse(safe_evidence(root,row["evidence_refs"][0]).read_bytes())
    req=obj("REQUEST")
    require(req==read_json(folder/"request.json") and req["contract"]=="ROW28_OPEN_2"
            and req["job"]["scope"]==scope and obj("DECISION_COMMITTED")["decision"]=="LIMITED_PROBE"
            and routes[-1]["type"]=="DELIVERED" and routes[-1]["assessment"]==own["verdict"],"PRIOR_SCOPE")
    obs=obj("RESULT_SAVED")
    require(obs["surface"]=="text" and obj("STOP")["update"]["authorized"] is False,"PRIOR_OWNER")
    return dict(path=str(folder),catalog=anchor,job=stamp(req["job"]),scope=scope,raw=obs,
                question=req["job"]["question"],events=events[-1]["event_hash"],route=routes[-1]["event_hash"],
                inspection_authorized=False)
