"""Finite ROW 11 controls for event identity, current scope and preserved history."""
import sys
import traceback
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path

from obs.inquiry_store import load, raw, save
from obs.inquiry_relation_audit import expected_tables
from obs.inquiry_transport import checked_history
from tests_unit8.test_row11_scope import force_screen
from tests_unit8.test_row11_r5 import (
    ASIDE, BOTH, CONFLICT, DAY, HELD, JOIN, LIVE, NIGHT, corrupt, direct,
    init, joint, measure, need, own, span,
)


def duplicate(row, name="copy"):
    return [name, *row[1:]]


def omit(p, key):
    original = next(row for row in p["rows"] if row[0] == key)
    p["rows"].remove(original)
    return original


def corrupt_current(kind):
    if kind in ("path_history", "joint_history"):
        return corrupt(kind)

    def damage(run, out):
        if kind == "stale":
            previous = load(run/"protocol.json")["previous"]
            out.update(retained_relations=previous["relations"], retained_scopes=previous["scopes"])
        elif kind in ("reused_paths", "reused_joint"):
            out[kind][0]["origin_run"] = run.name
        return corrupt("forced")(run, out)
    return damage


class Sequence:
    def __init__(self, root, inputs, entrance):
        init(root)
        self.root = root
        self.inputs = inputs
        self.entrance = entrance
        self.runs = []
        self.initial = direct()

    def step(self, conditions, expected, additions=(), *, force=None, damage=None, violations=()):
        p = deepcopy(self.initial)
        prior = self.runs[-1] if self.runs else None
        if prior:
            p.update(rows=prior["result"]["confirmed"], new=list(additions))
        p["j"]["条件"] = list(conditions)
        name = f"t{len(self.runs)+1}"
        with force_screen(force) if force is not None else nullcontext():
            run = measure(self.root, self.inputs, name, p, self.entrance, prior["id"] if prior else None,
                          damage=corrupt_current(damage) if damage else None)
        self.runs.append(run)
        out = run["result"]
        need(run["optimized"] == sys.flags.optimize and out["confirmed"] == p["rows"] + p["new"], name)
        need(run["screen"] == expected and [u["event"] for u in out["use"]] == expected, "screen/use")
        need(run["packet"] == bool(expected) == bool(run["receipt"]) == ("judge" in run["calls"]), "delivery")
        if expected:
            need(run["receipt"]["sha256"] == "c33da28539b5b196232c16221a9ebea652c47b80e305cfbe3c68af7fd4da69a9" and
                 run["receipt"]["bytes"] == 1308, "receipt")
        audit = run["audit"]
        need(audit["verdict"] == ("VIOLATION" if violations else "PASS_LIMITED"), audit)
        need(set(violations) <= set(audit["violations"]) and
             not any(s.startswith(("seal:", "invalid-evidence:")) for s in audit["violations"]), audit)
        return out


def reuse(out, original, origin, side):
    actual = span(original, side)
    need(out["reused_paths"] == [dict(event_id="event", origin_run=origin, applied_path="direct", **actual)],
         "current reuse coordinates")
    need(out["retained_relations"] == {"event":actual["relation"]}, "current relation")


def resent(seq, case):
    event = seq.initial["new"][0]
    if case == "conflict":
        seq.initial["rows"].append(own(DAY))
    a = seq.step([DAY], ["event"])
    o = seq.step([DAY], [], [ASIDE if case == "aside" else duplicate(event)])
    reuse(o, a, "t1", DAY)
    if case == "conflict":
        need(span(a, DAY)["relation"] == HELD and "own" in {b["id"] for b in span(a,DAY)["basis"]}, "competition")
    if case == "positive":
        b = seq.step([NIGHT], ["event"])
        need(span(b, NIGHT)["relation"] == LIVE, "new night path")
        reuse(seq.step([DAY], []), a, "t1", DAY)


def joined(seq, fault=None):
    seq.initial = joint()
    seq.step([DAY], [])
    original = seq.step([NIGHT], ["join"])
    seq.step([DAY], [], [duplicate(JOIN)])
    errors = {"joint_history":["previous-history-binding"], "reused_joint":["reused-joint-origin"]}
    out = seq.step([NIGHT], [], damage=fault, violations=errors.get(fault, []))
    if not fault:
        need(out["reused_joint"] == [dict(event_id="join", trigger_side=NIGHT, far_side=DAY,
             origin_run="t2", relation=CONFLICT, basis=span(original, DAY)["basis"])], "joint reuse")
        history, = seq.runs[-1]["previous"]["joint_history"]
        need([r["id"] for r in history["examined_operands"]] == ["join","day1","day2","night"], "joint coordinates")


def insufficient(seq, case):
    missing = omit(seq.initial, "link" if case == "shrink-no-link" else "pos2")
    roundtrip = case == "insufficient-roundtrip"
    if roundtrip:
        out = seq.step([DAY], ["event"])
        need(out["relations"] == {"event":HELD} and out["use"][0]["scope"] == [], "initial hold")
    origin = "t2" if roundtrip else "t1"
    night = seq.step([NIGHT] if roundtrip else BOTH, ["event"])
    stale = case == "fault-stale"
    current = seq.step([DAY], [], damage="stale" if stale else None,
                       violations=["current-retained-relations","current-retained-scopes"] if stale else [])
    if stale:
        return
    need(current["retained_relations"] == {"event":HELD} and current["retained_scopes"] == {"event":[]} and
         not current.get("reused_paths"), "empty applicability")
    expected = [dict(event_id="event", origin_run=origin, **span(night, NIGHT))]
    need(seq.runs[-1]["previous"]["path_history"] == expected, "preserved night history")
    if case == "refill":
        filled = seq.step([DAY], ["event"], [missing])
        active = span(filled, DAY)
        need(active["relation"] == LIVE and missing[0] in {b["id"] for b in active["basis"]}, "refilled")
    else:
        reuse(seq.step([NIGHT], []), night, origin, NIGHT)
    need(seq.runs[-1]["previous"]["path_history"] == expected, "no invented inspection")


def shrink(seq, case):
    if case == "shrink-held":
        seq.initial["rows"].append(own(DAY))
    if case == "local-fixed":
        seq.initial["rows"].append(["answer", "現稿", "本文", "［昼］Xは葵を指す。"])
        a = seq.step([NIGHT], ["event"])
        out = seq.step([DAY], [])
        need(not out.get("reused_paths") and out["reference_cells"][DAY]["state"] == "確定" and
             out["retained_relations"] == a["relations"] and out["retained_scopes"]["event"] == a["use"][0]["scope"],
             "fixed local cell")
        return
    a = seq.step(BOTH, ["event"])
    o = seq.step([DAY], [])
    reuse(o, a, "t1", DAY)
    wanted = a["use"][0]["scope"] if case == "shrink-clear" else [span(a, DAY)]
    need(o["retained_scopes"] == {"event":wanted}, "historical scope")


def batch(seq, case):
    event = seq.initial["new"][0]
    if case == "batch-join":
        seq.initial = joint()
        seq.initial["rows"].remove(JOIN)
        seq.initial["new"] = [JOIN, duplicate(JOIN)]
        o = seq.step([NIGHT], ["join"])
        need(o["use"][0]["relation"] == CONFLICT, "joint inspection")
        return
    seq.initial["new"].append(duplicate(event))
    if case == "batch-pending":
        omit(seq.initial, "link")
        o = seq.step([DAY], [])
        need(o["relations"] == {"event":HELD} and o["state"] == HELD, "pending representative")
    else:
        a = seq.step([DAY], ["event"])
        reuse(seq.step([DAY], [], [duplicate(event,"again"),duplicate(event,"again2")]), a, "t1", DAY)


def change(seq, case):
    event = seq.initial["new"][0]
    seq.step([DAY], ["event"])
    if case == "other-edition":
        second = duplicate(event)
        second[1] = "現稿"
        out = seq.step([DAY], ["copy"], [second])
        need(out["relations"] == {"copy":LIVE}, "separate edition")
    else:
        out = seq.step([DAY], ["event"], [duplicate(event), own(DAY)])
        need(span(out, DAY)["relation"] == HELD and "own" in {b["id"] for b in span(out, DAY)["basis"]}, "new competition")


def fault(seq, case):
    event = seq.initial["new"][0]
    seq.step([DAY], ["event"])
    if case == "fault-unnecessary":
        seq.step([DAY], ["copy"], [duplicate(event)], force=["copy"], damage="forced",
                 violations=["unnecessary-delivery","need"])
    elif case == "fault-double":
        seq.step([NIGHT], ["event","copy"], [duplicate(event)], force=["event","copy"], damage="forced",
                 violations=["need","use-coverage"])
    else:
        kind, label = ("reused_paths","reused-path-origin") if case == "fault-path-reuse" else ("path_history","previous-history-binding")
        seq.step([DAY], [], [duplicate(event)], damage=kind, violations=[label])


def table_replacement(seq, joint_table):
    # Construct a prior actual inspection under an alias and compare both table writers.
    # A forced child supplies genuine receipt, judgment and coordinates for the replacement.
    if joint_table:
        seq.initial = joint()
        seq.step([DAY], [])
        seq.step([NIGHT], ["join"])
        seq.step([DAY], [], [duplicate(JOIN)])
        # A new far-side observation requires a fresh evaluation in this direction.
        seq.step([NIGHT], ["copy"], [["day3","現稿","本文","［昼］Xは陸を指す。"]],
                 force=["copy"], damage="forced", violations=["need","use-coverage"])
    else:
        row = seq.initial["new"][0]
        seq.step([DAY], ["event"])
        seq.step([DAY], ["copy"], [duplicate(row), own(DAY)], force=["copy"], damage="forced",
                 violations=["need","use-coverage"])
    last = seq.runs[-1]
    run = seq.root/"runs"/last["id"]
    actual = checked_history(run, last["input"], last["result"])
    tables = expected_tables(run.name, load(run/"protocol.json"), last["input"], last["result"])
    need([actual["path_history"],actual["joint_history"]] == list(tables), "table agreement")
    rec, = actual["joint_history" if joint_table else "path_history"]
    need(rec["origin_run"] == run.name and rec["event_id"] == "copy" and
         "copy" in {b["id"] for b in rec["basis"]}, "latest real inspection")
    # Independently check content-based lookup with a history recorded under the other ID.
    from obs.inquiry_relation import cue, restore
    from obs.inquiry_relation_audit import evidence
    from obs.inquiry_worker import facts
    p = deepcopy(last["input"])
    p.update(rows=last["result"]["confirmed"], new=[])
    prev = dict(actual, j_conditions=p["j"]["条件"], relations={} if joint_table else {"event":HELD},
                scopes={} if joint_table else {"event":[]})
    need(cue(p, prev) == [], "alias lookup in cue")
    result = {}
    restore(p, prev, facts(p["rows"]), [], result)
    key = "reused_joint" if joint_table else "reused_paths"
    need(result[key][0]["event_id"] == "copy" and result[key][0]["origin_run"] == run.name, key)
    active, shared = {}, []
    need(evidence(p, prev["j_conditions"], *tables, active, shared) == {}, "literal alias lookup")
    need((shared if joint_table else active["event"]) == result[key], "independent origin")


def run(root, inputs):
    root.mkdir()
    cases = []
    for mode in ("full","row11","field3"):
        for case in ("conflict","positive","aside","join","insufficient-roundtrip","shrink-insufficient",
                     "shrink-no-link","refill","shrink-held","shrink-clear","local-fixed","batch-split",
                     "batch-pending","batch-join","other-edition","new-competition","fault-unnecessary",
                     "fault-double","fault-stale","fault-path-history","fault-path-reuse",
                     "fault-joint-history","fault-joint-reuse","replace-path","replace-joint"):
            name = mode+"-"+case
            seq = Sequence(root/name, inputs, mode)
            error = None
            try:
                if case in ("conflict","positive","aside"):
                    resent(seq, case)
                elif case in ("join","fault-joint-history","fault-joint-reuse"):
                    joined(seq, {"fault-joint-history":"joint_history","fault-joint-reuse":"reused_joint"}.get(case))
                elif case in ("insufficient-roundtrip","shrink-insufficient","shrink-no-link","refill","fault-stale"):
                    insufficient(seq, case)
                elif case in ("shrink-held","shrink-clear","local-fixed"):
                    shrink(seq, case)
                elif case.startswith("batch-"):
                    batch(seq, case)
                elif case in ("other-edition","new-competition"):
                    change(seq, case)
                elif case.startswith("replace-"):
                    table_replacement(seq, case == "replace-joint")
                else:
                    fault(seq, case)
            except Exception:
                error = traceback.format_exc()
                print(name, error, flush=True)
            cases.append(dict(id=name, passed=error is None, error=error, runs=seq.runs))
    save(root/"results.json", cases)
    print(sum(c["passed"] for c in cases), "/", len(cases), "scenarios")
    return all(c["passed"] for c in cases)


if __name__ == "__main__":
    sys.exit(0 if run(*map(Path,sys.argv[1:])) else 1)
