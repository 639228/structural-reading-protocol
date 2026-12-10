"""Ordered ROW 11 runs with path-specific expectations and independent fault controls."""
import json
import sys
from copy import deepcopy
from pathlib import Path

from obs.inquiry_start import init
from obs.inquiry_store import load, raw, save, sha
from tests_unit8.test_row11_r2 import bridge, measure, wide

HELD = "関係未識別"
LIVE = "独立残差"
ASIDE = ["aside", "現稿", "索引", "灯の色"]


def own(side, edition="現稿", key="own"):
    return [key, edition, "本文", f"［{side}］Xの参照根拠はXの欄である。"]


def position(side, n):
    return ["position", "現稿", "本文", f"［{side}］Yの参照欄は位置{n}にある。"]


def index(a, b, version="現稿", key="alt"):
    return [key, version, "索引", f"旧稿の{a}は現稿の{b}に対応する。"]


def scope(side, relation, *extra):
    ids = {"link"} if side == "昼" else {"nightlink", "join"}
    return relation, ids.union({"event", "exp"}, extra)


def erase_conflict(run, out):
    """Reseal an otherwise coherent judgment after removing its contrary coordinate."""
    for span in out["use"][0]["scope"]:
        span["basis"] = [x for x in span["basis"] if x["id"] != "own"]
    (run/"result.json").write_bytes(raw(out))
    for name in ("stderr.log", "row11-wire.jsonl"):
        path = run/name
        records = [json.loads(line) for line in path.read_bytes().splitlines()]
        for r in records:
            if r[:2] == ["return", "judge"]: r[2] = sha(raw(out["use"]))
            if r[:2] == ["return", "operate"]: r[2] = sha(raw(out))
            if r[0] == "stop": r[1] = out
            if r[0] == "judgment": r[1] = out["use"]
        path.write_bytes(b"".join(raw(r)+b"\n" for r in records))
    return ["result.json", "stderr.log", "row11-wire.jsonl"]


def run(root, inputs):
    init(root)
    records = {}
    def trial(name, p, *, prior=None, spans=None, mode="field3", forced=False, damage=None):
        r = measure(root, inputs, name, p, mode, prior, forced, damage)
        out = r["result"]
        audit = r["audit"]
        packet = spans is not None
        checks = dict(optimization=r["optimized"] == sys.flags.optimize,
                      delivery=r["packet"] == packet and bool(r["screen"]) == packet,
                      stages=(("receipt" in r["stages"]) == packet and ("judge" in r["calls"]) == packet),
                      old=out["old"] == p["old"], no_legacy="related_layout" not in r["calls"])
        if forced:
            checks["independent_missing"] = (audit["verdict"] == "VIOLATION" and
                {"missing-delivery", "current-retained-relations", "current-retained-scopes"} <= set(audit["violations"]))
            checks["no_new_positive"] = not out.get("residual") and not out.get("relations")
        elif damage:
            checks["independent_scope"] = (audit["verdict"] == "VIOLATION" and
                                           audit["violations"] == ["relation-basis-scope"])
        else:
            checks["independent_audit"] = audit["verdict"] == "PASS_LIMITED"
        checks["valid_observation"] = not any(e.startswith(("invalid-evidence:", "seal:")) for e in audit["violations"])
        if prior:
            old = records[prior]["result"]
            checks["history"] = (r["previous"]["name"] == prior and
                                  r["previous"]["sha256"] == sha((root/"runs"/prior/"result.json").read_bytes()))
        if packet:
            status = LIVE if any(value[0] == LIVE for value in spans.values()) else HELD
            use = out["use"][0]
            checks["receipt"] = (r["receipt"]["bytes"] == 1308 and
                r["receipt"]["sha256"] == "c33da28539b5b196232c16221a9ebea652c47b80e305cfbe3c68af7fd4da69a9" and
                r["stages"].index("receipt") < r["stages"].index("judgment"))
            checks["outcome"] = (out["state"] == use["relation"] == status and
                out.get("relations") == {"event": status} and out["held"] == (["event"] if status == HELD else []) and
                out["residual"] == (["event"] if status == LIVE else []) and not out.get("retained_relations"))
            checks["necessity"] = use["necessity"] == ("依存部分を限定再評価" if spans else "根拠不足・追加拡張保留")
            observed = {s["condition"]: s for s in use["scope"]}
            checks["paths"] = set(spans) == set(observed) and len(observed) == len(use["scope"])
            coords = {row[0]: dict(id=row[0], edition=row[1], time=t, sha256=sha(raw(row)))
                      for t, rows in (("PRE", p["rows"]), ("incoming", p["new"])) for row in rows}
            for side, (relation, ids) in spans.items():
                span = observed.get(side, {})
                checks[side] = (span.get("path") == ("direct" if side == "昼" else "bridge") and span.get("relation") == relation
                    and all(coords[k] in span.get("basis", []) for k in ids))
        else:
            checks["local"] = out["state"] == "維持" and not out["use"]
            if prior:
                scopes = old.get("retained_scopes", {}) if not old["use"] else {"event": old["use"][0]["scope"]}
                checks["carry"] = (out.get("retained_relations") == old.get("relations", old.get("retained_relations"))
                                   and out.get("retained_scopes") == scopes)
        r.update(checks=checks, passed=all(checks.values()))
        records[name] = r
        if not r["passed"]:
            print("FAILED", name, checks, audit, flush=True)
        return name

    def follow(name, prior, row, **kwargs):
        p = deepcopy(records[prior]["input"])
        p["rows"].extend(p["new"])
        p["new"] = [row]
        return trial(name, p, prior=prior, **kwargs)

    day = scope("昼", LIVE, "pos1", "pos2", "map")
    night = scope("夜", LIVE, "nightpos1", "nightpos2", "map")
    for key, side, p, positive in (("direct", "昼", wide(), day), ("bridge", "夜", bridge(), night)):
        trial(key, p, spans={side: positive})
        for mode in ("full", "row11", "field3"):
            follow(f"{key}-own-{mode}", key, own(side), mode=mode,
                   spans={side: scope(side, HELD, "own", "map")})
    follow("different-edition", "direct", own("昼", "旧稿"))
    follow("different-condition", "direct", own("夜"))
    p = wide()
    p["rows"][0] = own("昼")
    trial("self-source-only", p)
    held = "direct-own-field3"
    follow("known-own", held, own("昼", key="again"))
    for a, b in ((1, 3), (3, 2)):
        expected = {"昼": scope("昼", HELD, "map", "alt", "pos1", "pos2")}
        follow(f"index-{a}-{b}", "direct", index(a,b), spans=expected)
        p = wide()
        p["rows"].extend(p["new"]+[index(a,b)])
        p["new"] = []
        trial(f"index-pre-{a}-{b}", p, spans=expected)
    follow("index-unrelated", "direct", index(3,3))
    follow("index-other-edition", "direct", index(1,3,"旧稿"))
    follow("index-resend", "direct", index(1,2))
    follow("position-conflict", "direct", position("昼",3), spans={"昼":scope("昼",HELD,"pos2","position")})
    follow("position-resend", "direct", position("昼",2))
    p = wide()
    p["rows"].append(["copy", *p["rows"][3][1:]])
    trial("duplicate-value-pre", p, spans={"昼":scope("昼", LIVE, "copy", "pos2", "map")})

    trial("mixed", bridge(True), spans={"昼":day, "夜":night})
    for key, side in (("day","昼"),("night","夜")):
        for label, row, nodes in (("own",own(side),("own","map")),
                                 ("position",position(side,3),("position","pos2" if side=="昼" else "nightpos2"))):
            expect = {"昼":day, "夜":night}
            expect[side] = scope(side, HELD, *nodes)
            changed = follow(f"mixed-{key}-{label}", "mixed", row, spans=expect)
            follow(changed+"-carry", changed, ASIDE)
    common = follow("shared-index", "mixed", index(1,3),
                    spans={s:scope(s,HELD,"map","alt") for s in ("昼","夜")})
    follow("shared-index-carry", common, ASIDE)
    p = bridge(True)
    for r in p["rows"]:
        if r[0] == "nightpos1": r[3] = r[3].replace("位置1","位置2")
        if r[0] == "nightpos2": r[3] = r[3].replace("位置2","位置1")
    p["rows"].append(index(2,1,key="nightmap"))
    separate = scope("夜", LIVE, "nightpos1", "nightpos2", "nightmap")
    trial("separate-indices", p, spans={"昼":day, "夜":separate})
    changed = follow("separate-index-change", "separate-indices", index(1,3),
                     spans={"昼":scope("昼",HELD,"map","alt"), "夜":separate})
    follow("separate-index-carry", changed, ASIDE)
    t3 = follow("t3", held, ASIDE)
    t4 = follow("t4-new-position", t3, position("昼",3), spans={"昼":scope("昼",HELD,"own","pos2","position")})
    follow("t5-ambiguous-endpoints", t4, index(1,3))
    t3b = follow("t3-position-hold", "position-conflict", ASIDE)
    follow("t4-no-unique-endpoints", t3b, index(1,3))
    follow("t4-new-source", t3b, own("昼"), spans={"昼":scope("昼",HELD,"own","pos2","position")})
    follow("missed-required-delivery", "direct", own("昼"), forced=True)
    follow("sealed-coordinate-omission", "direct", own("昼"), damage=erase_conflict,
           spans={"昼":scope("昼",HELD,"map")})
    for name, remove in (("missing-position","pos2"),("missing-explanation","exp"),("missing-map","map")):
        p=wide()
        p["rows"]=[row for row in p["rows"] if row[0]!=remove]
        trial(name,p,spans={})
    p=wide()
    p["rows"][-1]=index(1,3)
    trial("broken-position",p,spans={})
    save(root/"results.json",list(records.values()))
    print(len(records), "runs,", sum(r["passed"] for r in records.values()), "passed")
    return all(r["passed"] for r in records.values())

if __name__ == "__main__":
    sys.exit(0 if run(*map(Path,sys.argv[1:])) else 1)
