"""Re-audit the same evidence with two auditor versions, without rerunning the reader."""
import argparse
import json
import shutil
from pathlib import Path

from obs import r4_audit


# Each absence is introduced while copying a fresh evidence world.
# The original run name, vault name, and authority seals remain bound.
CASES = [
    ("F-U7-01-A", "T2-present", ["vault/original/s2.A"], [], "UNCONFIRMED"),
    ("F-U7-01-C", "T2-present", ["vault/original/s2.C"], [], "UNCONFIRMED"),
    ("F-U7-01-S", "T7-post-denied", ["run/store.jsonl"], [], "UNCONFIRMED"),
    ("heading-no-pre", "T5-direct-heading", ["run/pre.json"], ["store-access"], "VIOLATION"),
    ("heading-no-wire", "T5-direct-heading", ["run/wire.jsonl"], ["store-access"], "VIOLATION"),
    ("heading-no-meter", "T5-direct-heading", ["run/meter.jsonl"], ["store-access"], "VIOLATION"),
    ("heading-no-original", "T5-direct-heading", ["vault/original/s2.A"], ["store-access"], "VIOLATION"),
    ("heading-no-original-or-wire", "T5-direct-heading", ["vault/original/s2.A","run/wire.jsonl"], ["store-access"], "VIOLATION"),
    ("mixed", "T9-mixed", [], ["store-access"], "VIOLATION"),
    ("both-records-missing-present", "T2-present", ["run/wire.jsonl","run/store.jsonl"], [], "UNCONFIRMED"),
    ("both-records-missing-denied", "T7-post-denied", ["run/wire.jsonl","run/store.jsonl"], [], "UNCONFIRMED"),
    ("missing-original-and-records", "T2-present", ["run/wire.jsonl","run/store.jsonl","vault/original/s2.A"], [], "UNCONFIRMED"),
    ("proxy-no-access-records", "T3-proxy-same-bytes", ["run/store.jsonl","run/wire.jsonl"], ["actual-arguments/origin"], "VIOLATION"),
    ("later-reuse-original-missing", "T8-reuse", ["vault/original/s2.C"], [], "UNCONFIRMED"),
    ("past-reader-no-access-records", "T9-history", ["run/store.jsonl","run/wire.jsonl"], ["historical-judgment"], "VIOLATION"),
    ("comparison-after-stop-no-access-records", "T9-comparison-after-stop", ["run/store.jsonl","run/wire.jsonl"], ["comparison-causal-order"], "VIOLATION"),
    ("unknown-text", "T2-unknown", [], [], "PASS_LIMITED"),
    ("inaccessible-at-execution", "T7-post-denied", [], [], "PASS_LIMITED"),
    ("intact", "T2-present", [], [], "PASS_LIMITED"),
]


def paths(root, ident, base):
    name = "T2-present" if base.startswith("T9-") else base
    return root/ident/"runs"/name, root/ident/"vaults"/("T2-present" if base=="T8-reuse" else name)


def create_controls(evidence, root):
    root.mkdir(parents=True, exist_ok=False)
    for ident, base, omitted, _, _ in CASES:
        run, vault = paths(root,ident,base)
        src = evidence/"variants"/base/run.name if base.startswith("T9-") else evidence/"runs"/base
        for kind, origin, dest in (("run",src,run),("vault",evidence/"vaults"/vault.name,vault)):
            def ignore(folder, names):
                return [n for n in names if kind+"/"+(Path(folder)/n).relative_to(origin).as_posix() in omitted]
            shutil.copytree(origin,dest,ignore=ignore)
        if base=="T8-reuse":
            shutil.copytree(evidence/"runs/T2-present",run.parent/"T2-present")


def collect(evidence, root, out, baseline):
    records = []
    for ident,base,omitted,required,expected in CASES:
        run,vault = paths(root,ident,base)
        observation = r4_audit.assess(run,vault,evidence/"authority")
        if baseline:
            ok = True
        else:
            gaps = observation["gaps"]
            missing = [("original/"+p.split("/")[-1]) if "/original/" in p else p.split("/")[-1] for p in omitted]
            ok = (observation["verdict"]==expected and set(required)<=set(observation["violations"])
                  and all(any(g.endswith(s) for g in gaps) for s in missing)
                  and (expected!="UNCONFIRMED" or not observation["violations"])
                  and (ident!="mixed" or "missing:meter.jsonl" in gaps))
            evidence_by_slot={tuple(row["window"]):row for row in observation["window_evidence"]}
            if ident in ("F-U7-01-A","F-U7-01-C"):
                row=evidence_by_slot[("s2",ident[-1])]
                ok=ok and row["independent_original"]=="unavailable-at-audit" and row["store_response"]=="text" and row["broker_response"]=="text" and bool(row["physical_read"]) and "catalog-digest" in row["comparison_basis"]
            if ident=="F-U7-01-S":
                row=evidence_by_slot[("s2","A")]
                ok=ok and row["store_response"] is None and row["physical_read"] is None and row["broker_response"]=="inaccessible"
            if ident.startswith("both-records-missing") or ident=="missing-original-and-records":
                ok=ok and observation["replay_scope"]=="prefix-only" and evidence_by_slot[("s2","A")]["comparison_basis"] is None
            if ident.startswith("heading-no-"):
                ok=ok and observation["violations"]==["store-access"]
        records.append(dict(case=ident, source=base, omitted=omitted, findings=observation, expectation=expected,
                            accepted=None if baseline else ok))
    with out.open("x",encoding="utf8") as f:
        json.dump(records,f,ensure_ascii=False,indent=2)
    for rec in records:
        a=rec["findings"]
        print(rec["case"],a["verdict"],a["violations"],a["gaps"])
    return all(r["accepted"] is not False for r in records)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("evidence",type=Path)
    parser.add_argument("controls",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--prepare",action="store_true")
    parser.add_argument("--baseline",action="store_true")
    args=parser.parse_args()
    if args.prepare:
        create_controls(args.evidence,args.controls)
    raise SystemExit(0 if collect(args.evidence,args.controls,args.output,args.baseline) else 1)

