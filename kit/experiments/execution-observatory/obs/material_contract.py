"""Declarative inputs and byte windows for the offline Unit 2 reader."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

from .source_loader import sha

VERSION = "LOCAL_RECORD_1"
POLICY_SHA = "b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07"
INDEX_SHA = "78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146"
IDENT = r"[^\W\d_]\w{0,23}"
CHOICES = (
    re.compile(rf"(?P<actor>{IDENT})は(?P<a>{IDENT})と(?P<b>{IDENT})から(?P<pick>{IDENT})を選択した。"),
    re.compile(rf"(?P<actor>{IDENT})の選択肢は(?P<a>{IDENT})・(?P<b>{IDENT})。選択は(?P<pick>{IDENT})。"),
)
QUESTIONS = {"selection", "status", "relation", "relation_and_exceptions"}
WINDOWS = ("premise", "status", "basis")


class ContractError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ContractError(message)


def keys(obj, names):
    require(isinstance(obj, dict) and set(obj) == set(names), "UNRECOGNIZED_FIELDS")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "DUPLICATE_KEY")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique)


def token(value):
    return isinstance(value, str) and re.fullmatch(IDENT, value) is not None


def load_request(raw):
    req = parse(raw)
    keys(req, ("version", "question", "actor", "target", "day", "plan"))
    require(req["version"] == VERSION, "UNSUPPORTED_VERSION")
    require(req["question"] in QUESTIONS and token(req["actor"]) and token(req["target"]), "UNSUPPORTED_J")
    require(date.fromisoformat(req["day"]).isoformat() == req["day"], "BAD_DATE")
    keys(req["plan"], ("operation", "fields"))
    expected = {"selection": ("recall", []), "status": ("transcribe", ["status"])}
    op, fields = expected.get(req["question"], ("compare", ["status", "basis"]))
    require(req["plan"] == {"operation": op, "fields": fields}, "PLAN_SCOPE")
    return req


def load_catalog(raw, anchor):
    require(sha(raw) == anchor, "CATALOG_ANCHOR")
    cat = parse(raw)
    keys(cat, ("version", "actor", "target", "day", "location", "access", "schema", "windows"))
    require(cat["version"] == VERSION and cat["location"] in ("local", "external"), "CATALOG_VERSION")
    require(cat["access"] in ("granted", "denied", "unknown"), "CATALOG_ACCESS")
    require(cat["schema"] in ("index-only", "受付状態と根拠条項/1"), "UNSUPPORTED_SCHEMA")
    require(token(cat["actor"]) and token(cat["target"]), "CATALOG_KEY")
    require(date.fromisoformat(cat["day"]).isoformat() == cat["day"], "CATALOG_DATE")
    keys(cat["windows"], WINDOWS)
    ends = {}
    for name in WINDOWS:
        win = cat["windows"][name]
        keys(win, ("offset", "length", "sha256"))
        start, length = win["offset"], win["length"]
        require(type(start) is int and type(length) is int and 0 < length <= 4096, "WINDOW_SIZE")
        source = filename(cat, name)
        require(start == ends.get(source, 0), "WINDOW_ORDER")
        require(re.fullmatch("[0-9a-f]{64}", win["sha256"]), "WINDOW_DIGEST")
        ends[source] = start + length
    return cat


def filename(cat, name):
    return "passage.txt" if name == "premise" or cat["location"] == "local" else "entry.txt"


def accessible(base, cat, fields):
    path = base / filename(cat, "status")
    if cat["access"] != "granted":
        return cat["access"]
    if path.resolve() != path or not path.is_file():
        return "denied"
    try:
        with path.open("rb") as source:
            size = source.seek(0, 2)
            if any(cat["windows"][k]["offset"] + cat["windows"][k]["length"] > size for k in fields):
                return "denied"
    except OSError:
        return "denied"
    return "granted"


def read_window(base, cat, name):
    path = base / filename(cat, name)
    require(path.resolve() == path, "INDIRECT_SOURCE")
    win = cat["windows"][name]
    with path.open("rb") as source:
        source.seek(win["offset"])
        raw = source.read(win["length"])
    require(len(raw) == win["length"] and sha(raw) == win["sha256"], "WINDOW_CHANGED")
    return raw


def parse_passage(raw):
    parts = raw.decode("utf8").splitlines()
    if len(parts) not in (1, 2):
        return None
    first_day, sep, sentence = parts[0].partition(" ")
    if not sep:
        return None
    try:
        start = date.fromisoformat(first_day)
        if first_day != start.isoformat():
            return None
        next_day = (start + timedelta(days=1)).isoformat()
    except (ValueError, OverflowError):
        return None
    for grammar in CHOICES:
        match = grammar.fullmatch(sentence)
        if match:
            break
    if not match:
        return None
    fact = match.groupdict()
    if fact["a"] == fact["b"] or fact["pick"] not in (fact["a"], fact["b"]):
        return None
    forecast = None
    if len(parts) == 2:
        cue = re.fullmatch(rf"前日の(?P<option>{IDENT})の受付は(?P<state>継続|停止)。", parts[1])
        if not cue or cue["option"] not in (fact["a"], fact["b"]):
            return None
        forecast = cue.groupdict()
    return {**fact, "next_day": next_day, "prior": forecast}


def binding(req, cat, fact):
    return bool(fact and fact["actor"] == req["actor"] == cat["actor"]
                and req["target"] in (fact["a"], fact["b"]) and req["target"] != fact["pick"]
                and fact["next_day"] == req["day"]
                and (req["target"], req["day"]) == (cat["target"], cat["day"]))


def projection(cat, access):
    # Digest, offsets, lengths and physical names of unopened cells never enter gate input.
    return {**{k: cat[k] for k in ("actor", "target", "day", "location", "schema")},
            "access": access, "basis": "externally_pinned_layout"}


def cell(raw, name, req):
    parts = raw.decode("utf8").rstrip("\r\n").split("|")
    if len(parts) != 5 or parts[:4] != [req["actor"], req["target"], req["day"], name]:
        return None
    return parts[4]


def checked_policy(path):
    raw = Path(path).read_bytes()
    require(sha(raw) == POLICY_SHA, "NORM_ANCHOR")
    index = Path(__file__).resolve().parents[3] / "runtime/Trigger_Index_candidate_v0.1.txt"
    index_raw = index.read_bytes()
    require(sha(index_raw) == INDEX_SHA, "INDEX_ANCHOR")
    return raw.splitlines(keepends=True), index_raw.splitlines(keepends=True)


def lineage(prediction):
    """Closed source graph for the admission snapshot; no arbitrary derived metadata."""
    roots = {
        "request": {"source": "REQUEST", "transform": "validated_j_and_bounded_plan"},
        "passage": {"source": "READ_RETURN/observe/premise", "transform": "utf8_exact"},
        "index": {"source": ["CATALOG", "ACCESS_CHECK"], "transform": "public_layout_projection"},
    }
    if prediction is not None:
        roots["prediction"] = {"source": "passage", "transform": "previous_day_persistence_hypothesis"}
    return roots



def probe_plan(job,cat):
    """Owner-issued coordinates and impact table. Model replies grant no access."""
    p=job["probe"]
    fields=p["fields"]
    require(job["protocol"]=="ROW28_OPEN_2" and p["kind"] in ("store","text")
            and job["index"]["id"]==cat["id"] and fields and len(fields)==len(set(fields))
            and all(f!="premise" and f in cat["windows"] for f in fields),"PLAN_BINDING")
    sizes=job["index"]["inputs"]
    require(type(sizes) is list and len(set(sizes))==len(sizes) and
            all(type(i) is int and i>0 for i in sizes),"SAMPLE_SHAPE")
    require(type(p["budget"]) is int and 0<p["budget"]<=1000000,"INPUT_BUDGET")
    require(sum(sizes)+sum(cat["windows"][f]["length"] for f in fields)<=1000000
            and len(sizes)<=128,"LOCAL_RESOURCE_BUDGET")
    if p["kind"]=="store":
        allowed={str(i) for i in sizes}
        outcomes={"text","size"}
    else:
        require(not sizes,"MIXED_SURFACE")
        allowed=set(fields)
        outcomes={"equal","different"}
        require(set(p["compare"])==allowed and all(isinstance(v,str) for v in p["compare"].values()),"COMPARATORS")
    require(set(p["impacts"])==allowed and all(set(x)==outcomes and all(type(i)is str and i.strip() for i in x.values())
            for x in p["impacts"].values()),"IMPACT_DOMAIN")
    return {"fields":fields}
