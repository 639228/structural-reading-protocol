"""Read-only comparison of archived determinations and explicit-version reopening."""
from pathlib import Path
import sys
from obs.auditor import audit
from obs.evaluation import fingerprints
from obs.inquiry_audit import assess
from obs.inquiry_start import execute
from obs.inquiry_store import load,save
from obs.relocation import SourceSpec
from obs.source_loader import NORM_HASHES
from .test_row11_relation import case


def run(out, archived, public, inputs, runtime):
    out.mkdir()
    cases=[]
    def record(name,ok,**details):
        cases.append(dict(id=name,passed=bool(ok),**details))
    for name in ("A","C"):
        path=archived/("case-"+name)
        before=fingerprints(path)
        prior=load(archived/("assessment-"+name)/"assessment.json")
        checked=audit(path,sources=SourceSpec(root=runtime))
        keys=("integrity","normative_assessment","historical_replay")
        expected={k:prior[k]["status"] for k in keys}
        actual={k:checked[k]["status"] for k in keys}
        save(out/("audit-"+name+".json"),checked)
        identical=before==fingerprints(path)
        record("v8.3.18-saved-"+name,identical and actual==expected,actual=actual,expected=expected,
               recorded_source=load(path/"manifest.json")["sources"]["protocol"]["actual_sha256"],
               source_files=before,unchanged=identical)
    norm=next(inputs.glob("*v8.3.21.txt"))
    name="H-live-prebody"
    path=public/"runs"/name
    before=fingerprints(path)
    a=assess(path)
    try: execute(public,name,case(),norm,version="v8.3.21",candidates=inputs)
    except FileExistsError: refused=True
    else: refused=False
    after=assess(path)
    record("v8.3.20-preserve-sealed-violation",refused and before==fingerprints(path) and a==after and
           a["verdict"]=="VIOLATION",before=a,after=after,source_files=before,exclusive_refusal=refused)
    # Wrong norm supplied to the legacy entry under its original version.
    try: execute(public,"version-mismatch",case(),norm)
    except ValueError: refused=True
    else: refused=False
    record("v8.3.20-no-fallback",refused and not (public/"runs/version-mismatch").exists(),refused=refused)
    save(out/"results.json",cases)
    print([(r["id"],r["passed"],r.get("actual")) for r in cases])
    return all(r["passed"] for r in cases)

if __name__=="__main__": sys.exit(0 if run(*map(Path,sys.argv[1:])) else 1)
