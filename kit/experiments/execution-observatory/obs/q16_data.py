"""Serialization, bounded grammar and byte coordinates for Q16_FINITE_1."""
import re
from pathlib import Path

from .events import encoded
from .full_record import digest, pin, write_new
from .material_contract import parse

FORMS = {"全称", "不存在", "唯一", "頻度", "序数", "最初", "最後"}
CORE = {"全称", "不存在", "唯一"}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def load(path):
    return parse(Path(path).read_bytes())


def store(path, value):
    write_new(Path(path), encoded(value))


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value) is not None


def proposition(text):
    fields = text.split("|")
    require(len(fields) == 5 and fields[0] in FORMS, "PROPOSITION")
    form, chapter, speaker, until, method = fields
    require(chapter and speaker and (until == "*" or until.isdecimal()), "SCOPE")
    require(method == "行為" or method.startswith("表記=") and len(method) > 3, "METHOD")
    return form, chapter, speaker, until, method


def scoped(meta, fields):
    _, chapter, speaker, until, _ = fields
    return ((chapter == "*" or meta["chapter"] == chapter)
            and (speaker == "*" or meta["speaker"] == speaker)
            and (until == "*" or meta["order"] <= int(until)))


def grammar(pre):
    units = pre["units"]
    require(pre["contract"] == "Q16_FINITE_1" and 1 <= len(units) <= 64, "MANIFEST")
    seen = set()
    for ordinal, unit in enumerate(units, 1):
        name = unit["id"]
        require(identifier(name) and name not in seen and unit["order"] == ordinal, "UNIT_ID")
        require(unit["speaker"] and unit["chapter"] and unit["version"] == pre["version"], "UNIT_SCOPE")
        require(re.fullmatch("[a-f0-9]{64}", unit["sha"]) and 0 < unit["size"] <= 65536, "UNIT_PIN")
        seen.add(name)
    require(identifier(pre["run"]) and pre["work"] and pre["version"], "RUN")


def structural(raw, unit):
    lines = raw.decode("utf8").splitlines()
    require(2 <= len(lines) <= 33 and lines[0] == "#"+unit["id"]+"|"+unit["speaker"], "HEADER")
    rows = []
    for idx, line in enumerate(lines[1:], 1):
        cols = line.split("|")
        require(len(cols) == 5 and cols[0] == str(idx) and cols[1] == unit["speaker"]
                and cols[2] and cols[3] in ("台詞","引用","描写") and cols[4], "ROW")
        rows.append([unit["id"], idx, line])
    return rows


def revision(pre):
    old = pre["request"]
    current = old
    for ordinal, record in enumerate(pre.get("amendments", []), 1):
        require(record["unit"] == pre["run"] and record["order"] == ordinal
                and record["old"] == current and isinstance(record["new"], str), "CHANGE_RECEIPT")
        current = record["new"]
    return current


def draft_nodes(pre):
    nodes = {}
    for item in pre["draft"]:
        require(identifier(item["id"]) and item["id"] not in nodes
                and item["kind"] in ("主張","理由","引用","例","局所")
                and all(ref in nodes for ref in item["refs"]), "DRAFT")
        nodes[item["id"]] = item
    require(all(x in nodes for x in pre["roots"]), "ROOT")
    return nodes
