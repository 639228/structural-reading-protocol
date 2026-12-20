"""Finite reader/local event grammar; immutable source coordinates."""
from collections import Counter
from datetime import date
import re

from .events import encoded
from .full_record import digest, exact, pin, write_new
from .material_contract import keys, parse, require

VERSION = "R9_LOCAL_SEQUENCE_1"
VOCAB = {"合図": {"三拍", "一拍"}, "動作": {"開く", "提示する", "取り外す"},
         "視線": {"向く", "外す"}, "時点": {"経過"}, "場面": {"切替", "復帰"}}
QUESTIONS = {"cue", "count", "cause", "arrival", "effect", "response", "update", "fact"}


def ident(s):
    return isinstance(s, str) and re.fullmatch(r"[^\W_]\w{0,15}", s) is not None


def integer(n, low, high):
    return type(n) is int and low <= n <= high


def request(doc, step):
    keys(doc, "version excerpt place obj actor day turn beat viewpoint scope questions seed".split())
    require(doc["version"] == VERSION and doc["viewpoint"] == "reader" and doc["scope"] == "local", "SCOPE")
    require(all(ident(doc[k]) for k in ("excerpt", "place", "obj", "actor")), "ID")
    require(date.fromisoformat(doc["day"]).isoformat() == doc["day"], "DAY")
    require(integer(doc["turn"], 3, 999) and integer(doc["beat"], 0, 6), "SLOT")
    q = doc["questions"]
    require(type(q) is list and 1 <= len(q) <= 2 and len(set(q)) == len(q)
            and set(q) <= QUESTIONS, "QUESTION")
    require((len(q) == 1 or set(q) in ({"cause", "arrival"}, {"arrival", "effect"}, {"cause", "effect"}))
            and (set(q) <= {"update", "fact"} if step else not set(q) & {"update", "fact"}), "QUESTION_SCOPE")
    seed = doc["seed"]
    if seed is not None:
        keys(seed, ("line", "obj", "action"))
        require(not step and integer(seed["line"], 1, 24) and ident(seed["obj"])
                and seed["action"] in VOCAB["動作"], "SEED")


def material(raw, doc, step):
    require(len(raw) <= 8192, "BYTES")
    rows, offset = [], 0
    for number, line in enumerate(raw.splitlines(keepends=True), 1):
        fields = line.decode("utf8").removesuffix("\n").split("|")
        require(len(fields) == 6, "ROW")
        turn, beat, place, kind, obj, value = fields
        require(turn.isascii() and turn.isdecimal() and beat in "01234567" and len(beat) == 1, "TIME")
        t, b = int(turn), int(beat)
        require(str(t) == turn and ident(place) and ident(obj) and value in VOCAB.get(kind, ()), "CELL")
        require(not rows or (t, b) >= (rows[-1]["turn"], rows[-1]["beat"]), "ORDER")
        if step:
            require(t == doc["turn"] and b > doc["beat"], "LATER_SLOT")
        else:
            require(doc["turn"] - 2 <= t <= doc["turn"] and (t < doc["turn"] or b <= doc["beat"]), "PRE_SLOT")
        rows.append(dict(line=number, offset=offset, size=len(line), turn=t, beat=b, place=place,
                         kind=kind, obj=obj, value=value, raw=line.hex()))
        offset += len(line)
    counts = Counter(r["turn"] for r in rows)
    require(all(n <= 8 for n in counts.values()) and (step or not rows or len(counts) == 3), "TURN_COUNT")
    return rows


def checked_case(case, raw, step):
    keys(case, ("request", "sha", "pre", "probe", "coverage", "chain"))
    d = case["request"]
    request(d, step)
    require(digest(raw) == case["sha"], "SOURCE_SHA")
    rows = material(raw, d, step)
    for key in ("pre", "probe"):
        lines = case[key]
        require(type(lines) is list and all(integer(n, 1, len(rows)) for n in lines)
                and lines == sorted(set(lines)), "WINDOW")
    require(len(case["probe"]) <= 2 and len(case["pre"]) <= 4, "WINDOW_SIZE")
    if not step:
        require(case["coverage"] is None, "T0_COVERAGE")
        pre = [rows[n-1] for n in case["pre"]]
        current = [r for r in pre if r["turn"] == d["turn"]]
        require(len(current) <= 1 and all(r["kind"] == "合図" and r["beat"] == d["beat"]
                and r["place"] == d["place"] and r["obj"] == d["obj"] for r in current), "CURRENT_WINDOW")
        past = [r for r in pre if r["turn"] < d["turn"]]
        require(len(past) <= 2 and len({r["turn"] for r in past}) <= 1, "PRE_EXAMPLE")
        for group in (past, [rows[n-1] for n in case["probe"]]):
            require(all(r["kind"] in ("合図", "動作") and r["turn"] < d["turn"] for r in group)
                    and len({r["turn"] for r in group}) <= 1, "PAST_WINDOW")
    else:
        c = case["coverage"]
        keys(c, ("turn", "beat", "place", "obj", "complete"))
        require(not case["pre"] and not case["probe"] and type(c["complete"]) is bool
                and c["turn"] == d["turn"] and integer(c["beat"], d["beat"]+1, 7)
                and c["place"] == d["place"] and c["obj"] == d["obj"]
                and all(r["beat"] == c["beat"] for r in rows), "COVERAGE")
    return rows


def base_scope(doc):
    return {k: doc[k] for k in ("excerpt", "actor", "day", "place", "obj", "turn", "beat", "scope", "viewpoint")}


def select(rows, indices):
    # Absolute offsets encode the sizes of earlier, possibly withheld lines.
    # The supplier retains physical coordinates in the pinned original.
    return [{key:value for key,value in rows[n-1].items() if key != "offset"} for n in indices]


def projection(case, rows, r8, previous):
    doc = case["request"]
    visible = select(rows,case["pre"])
    q = set(doc["questions"])
    if not q.intersection(("arrival","effect")):
        visible = [r for r in visible if r["turn"]==doc["turn"]] if "cue" in q else []
    return dict(request=doc, rows=visible, probe_available=bool(case["probe"]) and bool(q & {"arrival","effect"}),
                full_available=bool(rows), cause=r8,
                count=sum(r["kind"] == "合図" and r["place"] == doc["place"] and r["obj"] == doc["obj"]
                          for r in rows) if "count" in doc["questions"] and rows else None, previous=previous)


def source_pair(cue, action, current):
    return (cue["kind"] == "合図" and action["kind"] == "動作" and cue["value"] == current["value"]
            and cue["turn"] == action["turn"] < current["turn"] and action["beat"] == cue["beat"]+1)


def same_site(row, doc):
    return (row["place"], row["obj"]) == (doc["place"], doc["obj"])


def dump_new(path, obj):
    write_new(path, encoded(obj))
