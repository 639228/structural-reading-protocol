"""Continuation tests for a change in the conditions of the current judgment."""
import sys
from copy import deepcopy
from pathlib import Path

from obs.inquiry_start import init
from obs.inquiry_store import load, raw, save, sha
from tests_unit8.test_row11_r2 import JOIN, SPLIT, bridge, measure
from tests_unit8.test_row11_r3 import ASIDE, HELD, LIVE, own

DAY = ["昼"]
NIGHT = ["夜"]
BOTH = DAY + NIGHT
DAY_PATH = ("direct", LIVE)
NIGHT_PATH = ("direct", LIVE)


def change_copy(run, out):
    protocol = load(run/"protocol.json")
    protocol["previous"]["j_conditions"] = BOTH
    (run/"protocol.json").write_bytes(raw(protocol))
    return ["protocol.json"]


def run(root, inputs):
    init(root)
    records = {}

    def trial(name, p, *, state, paths=None, joint=False, prior=None, mode="field3",
              forced=False, damage=None, local=False):
        r = measure(root, inputs, name, p, mode, prior, forced, damage)
        out, audit = r["result"], r["audit"]
        packet = paths is not None or joint
        uses = out["use"]
        checks = {
            "optimization": r["optimized"] == sys.flags.optimize,
            "delivery": r["packet"] == packet and bool(r["screen"]) == packet,
            "receipt_and_use": (bool(r["receipt"]) == packet and bool(uses) == packet
                                and ("judge" in r["calls"]) == packet),
            "state": out["state"] == state,
            "old_question": out["old"] == p["old"],
            "audit": audit["verdict"] == ("VIOLATION" if forced or damage else "PASS_LIMITED"),
            "intact_evidence": not any(e.startswith(("invalid-evidence:", "seal:")) for e in audit["violations"]),
        }
        if forced:
            checks["missing"] = "missing-delivery" in audit["violations"] and not out.get("relations") and not out.get("residual")
        if damage:
            checks["sealed_j_mismatch"] = "previous-j-binding" in audit["violations"]
        if local:
            checks["local_night"] = out["reference_cells"]["夜"]["state"] == "確定"
        if prior:
            folder = root/"runs"/prior
            prev = r["previous"]
            old = records[prior]["result"]
            old_relations = {**old.get("retained_relations", {}), **old.get("relations", {})}
            old_scopes = {**old.get("retained_scopes", {}),
                          **{u["event"]: u["scope"] for u in old["use"] if u["event"] in old_relations}}
            checks["original_j"] = (prev["pre_sha256"] == sha((folder/"pre.json").read_bytes())
                                    == load(root/"authority"/(prior+".json"))["pre.json"]
                                    and (prev["j_conditions"] == load(folder/"pre.json")["j"]["条件"]) == (damage is None))
            checks["history"] = (prev["name"] == prior and prev["sha256"] == sha((folder/"result.json").read_bytes())
                                 and prev["relations"] == old_relations and prev["scopes"] == old_scopes
                                 and p["rows"] == old["confirmed"])
            kept = {k:v for k,v in old_relations.items() if k not in out.get("relations", {})}
            checks["retained"] = (out.get("retained_relations", {}) == kept and out.get("retained_scopes", {})
                                  == {k:v for k,v in old_scopes.items() if k in kept})
        if packet:
            receipt = r["receipt"] or {}
            checks["body_before_judgment"] = (receipt.get("sha256") == "c33da28539b5b196232c16221a9ebea652c47b80e305cfbe3c68af7fd4da69a9"
                and receipt.get("bytes") == 1308 and r["stages"][:4] == ["pre","screen","receipt","judgment"])
        if joint:
            checks["shared_conflict"] = (len(uses) == 1 and uses[0]["relation"] == "共通欄矛盾"
                and uses[0]["reevaluate"] == DAY and [s["condition"] for s in uses[0]["scope"]] == DAY
                and {v["id"] for v in uses[0]["scope"][0]["basis"]} == {"join","day1","day2"}
                and not out.get("relations"))
        if paths is not None:
            spans = uses[0]["scope"] if uses else []
            checks["paths"] = ({s["condition"]:(s["path"],s["relation"]) for s in spans} == paths
                               and len(spans) == len(paths) and out.get("relations") == {"event":state})
            coordinates = {row[0]:dict(id=row[0], edition=row[1], time=time, sha256=sha(raw(row)))
                           for time, rows in (("PRE",p["rows"]),("incoming",p["new"])) for row in rows}
            for span in spans:
                ids = {"event","exp","map"}
                prefix = "night" if span["condition"] == "夜" else ""
                ids.update(prefix+k for k in ("link","pos1","pos2"))
                if span["path"] == "bridge":
                    ids.add("join")
                    if "split" in coordinates:
                        ids.add("split")
                if prefix and "own" in coordinates:
                    ids.add("own")
                checks["basis_"+span["condition"]] = (len(ids) == len(span["basis"]) and
                    all(coordinates[i] in span["basis"] for i in ids))
        if state == HELD and not packet:
            checks["conservative"] = out.get("relations") == {"event":HELD} and not out.get("retained_scopes")
        r.update(checks=checks, passed=all(checks.values()))
        records[name] = r
        if not r["passed"]:
            print("FAILED",name,checks,audit,flush=True)
        return name

    def follow(name, prior, conditions, additions=None, **kw):
        p = deepcopy(records[prior]["input"])
        p["j"]["条件"] = conditions
        p["rows"] = records[prior]["result"]["confirmed"]
        p["new"] = [ASIDE] if additions is None else additions
        return trial(name, p, prior=prior, **kw)

    day = {"昼":DAY_PATH}
    both = {**day, "夜":NIGHT_PATH}
    night = {"夜":NIGHT_PATH}
    initial = bridge(True)
    initial["rows"].remove(JOIN)
    prior = trial("day", initial, state=LIVE, paths=day)
    for label, conditions, expected in (("expand", BOTH, both), ("shift", NIGHT, night)):
        for mode in ("full","row11","field3"):
            follow(label+"-"+mode, prior, conditions, mode=mode, state=LIVE, paths=expected)
        follow(label+"-empty", prior, conditions, [], state=LIVE, paths=expected)
    follow("same-j", prior, DAY, state="維持")
    for label, omit, extra in (
        ("no-link", "nightlink", None),
        ("missing-night-position", "nightpos2", None),
        ("missing-night-index", None, None),
        ("local-fixed", None, ["night_answer","現稿","本文","［夜］Xは澪を指す。"]),
    ):
        p = deepcopy(initial)
        p["rows"] = [r for r in p["rows"] if r[0] != omit]
        if label == "missing-night-index":
            for row in p["rows"]:
                if row[0] == "nightpos2":
                    row[3] = row[3].replace("位置2","位置3")
        if extra:
            p["rows"].append(extra)
        first = trial(label+"-day",p,state=LIVE,paths=day)
        follow(label,first,BOTH,state="維持",local=bool(extra))

    for label, split in (("shrink",True),("shrink-clear",False)):
        p = bridge(True) if split else deepcopy(initial)
        if split:
            p["rows"].append(SPLIT)
        p["j"]["条件"] = BOTH
        first = trial(label+"-both",p,state=LIVE,paths=both)
        follow(label,first,DAY,state=LIVE if split else "維持",
               paths={**day,"夜":("bridge",HELD)} if split else None)
    for label, extra in (("bridge-sufficient",[]),("bridge-held",[SPLIT]),("bridge-own",[SPLIT,own("夜")])):
        p = bridge(True)
        p["rows"].extend(extra)
        first = trial(label+"-day",p,state=LIVE,paths={**day,"夜":("bridge",HELD if extra else LIVE)})
        follow(label,first,BOTH,state=LIVE if extra else "維持",
               paths={**day,"夜":("direct",HELD if len(extra)==2 else LIVE)} if extra else None)

    p = bridge()
    p["rows"].remove(JOIN)
    first = trial("conservative-day",p,state=HELD)
    for label, j in (("expand", BOTH), ("shift", NIGHT)):
        follow("conservative-"+label,first,j,state=LIVE,paths=night)

    p = deepcopy(initial)
    p["rows"] = [JOIN, ["day1","現稿","本文","［昼］Xは葵を指す。"], ["day2","現稿","本文","［昼］Xは澪を指す。"],
                 ["night","現稿","本文","［夜］Xは澪を指す。"]]
    p["new"] = []
    first = trial("joint-day",p,state="未識別")
    for label, j in (("expand", BOTH),("shift", NIGHT)):
        follow("joint-"+label,first,j,state="未識別",joint=True)
    follow("joint-unchanged","joint-expand",BOTH,[["aside2",*ASIDE[1:]]],state="未識別")
    follow("missing-delivery",prior,BOTH,state="維持",forced=True)
    follow("resealed-j",prior,BOTH,state=LIVE,paths=both,damage=change_copy)
    save(root/"results.json",list(records.values()))
    print(len(records),"runs,",sum(r["passed"] for r in records.values()),"passed")
    return all(r["passed"] for r in records.values())


if __name__ == "__main__":
    sys.exit(0 if run(*map(Path,sys.argv[1:])) else 1)
