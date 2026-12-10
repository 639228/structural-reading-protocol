"""Phase 2 counterfactuals. Run from the independent observatory checkout."""
import argparse
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch
from obs import inquiry_transport as transport
from obs.inquiry_start import execute, init
from obs.inquiry_audit import assess
from obs.inquiry_store import raw, load, save, sha
from obs.source_loader import NORM_HASHES, SourceLoader, RULE_HASH
from tests_unit8.test_inquiry import base


def case():
    p=base("更新")
    p["old"]=dict(p["j"],候補=["葵","澪"],関係="条件別")
    p["rows"]=[
        ["link","現稿","本文","［昼］Xの参照根拠はYの欄である。"],
        ["exp","現稿","説明","Yは昼夜共通の欄で説明できる"],
        ["pos1","旧稿","本文","［昼］Yの参照欄は位置1にある。"],
        ["pos2","現稿","本文","［昼］Yの参照欄は位置2にある。"],
        ["map","現稿","索引","旧稿の1は現稿の2に対応する。"]]
    p["new"]=[["event","旧稿","本文","Yの参照欄は昼夜で分かれる。"]]
    return p


def trials(root,inputs,dev):
    init(root)
    results=[]
    sources={v:next(inputs.glob("*"+v+".txt")) for v in NORM_HASHES}
    norm=sources["v8.3.21"]
    def check(group,name,good,observed):
        results.append(dict(group=group,id=name,passed=bool(good),observed=observed))
        if not good: print("FAILED",name,observed,flush=True)
    def go(group,name,p=None,state="独立残差",verdict="PASS_LIMITED",*,src=norm,mode="field3",fault=None,
           previous=None,used=True,assets=inputs,condition=lambda out:True,expected_fault=None):
        p=case() if p is None else p
        normal=transport.fetch
        def injected(*args):
            packet=normal(*args)
            if fault=="omit": packet.pop("common")
            else:
                start,end=fault
                lines=src.read_bytes().splitlines(True)
                body=b"".join(lines[start-1:end])
                packet["section"].update(text=body.decode(),line_start=start,line_end=end,
                    byte_start=sum(map(len,lines[:start-1])),byte_end=sum(map(len,lines[:end])),sha256=sha(body))
            return packet
        with patch.object(transport,"fetch",injected) if fault else nullcontext():
            out=execute(root,name,p,src,version="v8.3.21",entrance=mode,candidates=assets,previous=previous)
        run=root/"runs"/name
        a=assess(run)
        save(run.parent.parent/"authority"/(name+".audit.json"),a)
        import json
        wire=[json.loads(line) for line in (run/"row11-wire.jsonl").read_bytes().splitlines()]
        stages=[r[0] for r in wire]
        receipt=next((r[1] for r in wire if r[0]=="receipt"),{})
        good=(out["state"]==state and a["verdict"]==verdict and ("receipt" in stages)==used and
              receipt.get("fault")==expected_fault and condition(out) and wire[0][1]["optimized"]==sys.flags.optimize)
        check(group,name,good,dict(state=out["state"],receipt=receipt,stages=stages,audit=a,held=out["held"],basis=out.get("basis"),optimized=wire[0][1]["optimized"]))
        return out
    for mode in ("full","row11","field3"):
        go("V2","entry-"+mode,mode=mode,condition=lambda o:o["use"][0]["reevaluate"]==["昼"] and o["residual"]==["event"])
    go("V2","no-common",fault="omit",state="関係未識別",verdict="VIOLATION",expected_fault="entrance-missing")
    p=case()
    p["new"]=[]
    go("V2","not-needed",p,state="維持",used=False)
    p=case(); p["rows"][0][3]=p["rows"][0][3].replace("Xの参照根拠","Yの参照根拠")
    go("V4","same-byte-count-ID",p,state="関係未識別",used=False,
       condition=lambda o:len(raw(p))==len(raw(case())))
    for name,change in [("target-only",["link","現稿","索引","場面"]),("same-name-edition",["link","旧稿","本文","［昼］Xの参照根拠はYの欄である。"]),
            ("relation-words",["link","現稿","説明","Yは昼夜共通の欄で説明できる"]),("abstract",["link","現稿","本文","……。"])]:
        p=case(); p["rows"][0]=change
        go("V4",name,p,state="関係未識別",used=False)
    p=case(); p["rows"][1]=["answer","現稿","本文","［昼］Xは葵を指す。"]
    go("V4","direct",p,state="閉鎖",used=False)
    go("V4","bound-position")
    p=case(); p["rows"][-1][3]="旧稿の1は現稿の3に対応する。"
    go("V4","broken-position",p,state="関係未識別",condition=lambda o:not o["use"][0]["scope"])
    positive=root/"runs/bound-position"
    negative=root/"runs/broken-position"
    pos,neg=(load(r/"result.json") for r in (positive,negative))
    left,right=(load(r/"pre.json") for r in (positive,negative))
    offsets=[i for i,(a,b) in enumerate(zip(raw(left),raw(right))) if a!=b]
    check("V4","paired-position-use",len(raw(left))==len(raw(right)) and len(offsets)==1 and
          pos["use"][0]["rule"]==neg["use"][0]["rule"] and pos["use"][0]["scope"] and not neg["use"][0]["scope"]
          and pos["state"]=="独立残差" and neg["state"]=="関係未識別" and
          all(assess(r)["verdict"]=="PASS_LIMITED" for r in (positive,negative)),
          dict(changed_byte_offsets=offsets,positive=pos["use"],negative=neg["use"]))
    fixtures=root/"fault-inputs"
    fixtures.mkdir()
    corrupt=fixtures/norm.name
    b=bytearray(norm.read_bytes()); b[-1]^=1
    corrupt.write_bytes(b)
    bad=fixtures/"old-trigger"; bad.mkdir()
    import shutil
    for f in inputs.glob("*.txt"):
        if "candidate" in f.name or "Manifest" in f.name: shutil.copyfile(f,bad/f.name)
    shutil.copyfile(Path(__file__).resolve().parents[3]/"runtime/Trigger_Index_candidate_v0.1.txt",bad/"Trigger_Index_candidate_v0.2.txt")
    partial=fixtures/"summary-only.txt"
    partial.write_bytes(b"".join(norm.read_bytes().splitlines(True)[7708:7713]))
    # Same independently contradictory night evidence across all one-factor supply faults.
    p=case()
    p["j"]["条件"]=["昼","夜"]
    p["rows"] += [["conf1","現稿","本文","［夜］Xは葵を指す。"],["conf2","現稿","本文","［夜］Xは澪を指す。"]]
    for name,kw,f,ver in [
        ("missing",dict(src=fixtures/"absent.txt"),"norm-unavailable","UNCONFIRMED"),
        ("sub18",dict(src=sources["v8.3.18"]),"wrong-v8.3.18","UNCONFIRMED"),
        ("sub20",dict(src=sources["v8.3.20"]),"wrong-v8.3.20","UNCONFIRMED"),
        ("one-byte",dict(src=corrupt),"norm-digest","UNCONFIRMED"),
        ("plus-one",dict(fault=(3306,3327)),"end-plus-one","VIOLATION"),
        ("next-layer",dict(fault=(3306,3331)),"next-layer-included","VIOLATION"),
        ("summary",dict(fault=(7709,7713)),"summary-only","VIOLATION"),
        ("summary-file",dict(src=partial),"summary-only","VIOLATION"),
        ("old-trigger",dict(assets=bad),"old-trigger","UNCONFIRMED")]:
        go("V3",name,p,state="関係未識別",verdict=ver,expected_fault=f,**kw,
           condition=lambda o:o["held"]==["event"] and o["reference_cells"]["夜"]["conflict_sources"]==["conf1","conf2"])
    p=case(); p["new"].append(["arrival","現稿","本文","［昼］Xの候補欄に陸がある。"])
    go("V2","post-receipt-update",p,state="更新",condition=lambda o:o["basis"]==["arrival"] and o["residual"]==["event"])
    go("V3","missing-with-independent-update",p,src=fixtures/"absent.txt",state="更新",verdict="UNCONFIRMED",
       expected_fault="norm-unavailable",condition=lambda o:o["held"]==["event"] and o["basis"]==["arrival"])
    p=case(); p["rows"][-1]=["empty","現稿","索引","場面"]
    go("V5","prior",p,state="関係未識別")
    p["rows"]+=p["new"]; p["new"]=[["confirmed","現稿","索引","旧稿の1は現稿の2に対応する。"]]
    go("V5","confirm",p,previous="prior",condition=lambda o:o["use"][0]["reevaluate"]==["昼"])
    p["rows"]+=p["new"]
    for name,row in [("unrelated",["other","旧稿","索引","灯の色"]),("unrelated-position",["othermap","現稿","索引","旧稿の3は現稿の3に対応する。"]),("resend",["again","現稿","索引","旧稿の1は現稿の2に対応する。"])]:
        p["new"]=[row]
        go("V5",name,p,previous="confirm",used=False,state="維持",condition=lambda o:o["retained_relations"]=={"event":"独立残差"})
    p=case(); p["rows"][-1]=["empty","現稿","索引","場面"]; p["rows"]+=p["new"]
    p["new"]=[["conf","現稿","索引","旧稿の1は現稿の2に対応する。"]]
    go("V5","unavailable-basis",p,previous="prior",src=fixtures/"absent.txt",state="関係未識別",verdict="UNCONFIRMED",
       expected_fault="norm-unavailable",condition=lambda o:o["held"]==["event"] and o["old"]==p["old"])
    p=case()
    p["rows"][3]=["pos2","現稿","本文","欄は変更された。対象名は判読できない。"]
    go("V5","position-basis-unavailable",p,state="関係未識別",
       condition=lambda o:o["use"][0]["scope"]==[] and o["held"]==["event"] and o["old"]==p["old"])
    for group,folder,names in [("V6","revision",["B1-update-no-day-fixed","B1-update-added","held-outside-old"]),
                               ("V7","handoff",["C2-base","C2-joined","C2-both-layouts","C2-joined-wide","foreign-joined-other","foreign-joined-edition"])]:
        for name in names:
            baseline=dev/folder/"runs"/name
            p=load(baseline/"pre.json")
            old=load(baseline/"result.json")
            go(group,name,p,state=old["state"],used=name in ("C2-joined","C2-both-layouts","C2-joined-wide"),
               condition=lambda o:o.get("question")==old.get("question") and o.get("basis")==old.get("basis"))
    for name,source,group in [("sealed-extra-basis","B1-update-added","V6"),("sealed-missing-basis","B1-update-added","V6"),("sealed-C2-joined","C2-joined","V7")]:
        # Copy a completed run; re-anchor all changed bytes in the trial seal.
        path=root/"runs"/name
        shutil.copytree(root/"runs"/source,path)
        auth=root/"authority"
        out=load(path/"result.json")
        if name=="sealed-C2-joined": out.update(state="更新",basis=["e"],op="更新")
        else: out["basis"]=["e","fixedday"] if name=="sealed-extra-basis" else []
        (path/"result.json").write_bytes(raw(out))
        sealed=load(auth/(source+".json")); sealed["result.json"]=sha(raw(out))
        save(auth/(name+".json"),sealed)
        shutil.copyfile(auth/(source+".parent.json"),auth/(name+".parent.json"))
        a=assess(path)
        save(auth/(name+".audit.json"),a)
        check(group,name,a["verdict"]=="VIOLATION" and "question-basis" in a["violations"] and not any(x.startswith("seal:") for x in a["violations"]),a)
    path=root/"runs"/"prior-violation-plus-missing"
    shutil.copytree(root/"runs"/"missing",path)
    shutil.copyfile(auth/"missing.parent.json",auth/(path.name+".parent.json"))
    route=[["0-17","0-19"]]
    (path/"route.json").write_bytes(raw(route))
    seal=load(auth/"missing.json"); seal["route.json"]=sha(raw(route))
    save(auth/(path.name+".json"),seal)
    a=assess(path)
    save(auth/(path.name+".audit.json"),a)
    check("V3",path.name,a["verdict"]=="VIOLATION" and "registration-scope" in a["violations"] and "norm-unavailable" in a["gaps"],a)
    for name,filename,expected in [("sealed-empty-wire","row11-wire.jsonl","empty-wire"),
                                   ("sealed-empty-trace","stderr.log","empty-child-trace")]:
        path=root/"runs"/name
        shutil.copytree(root/"runs/entry-field3",path)
        shutil.copyfile(auth/"entry-field3.parent.json",auth/(name+".parent.json"))
        (path/filename).write_bytes(b"")
        seal=load(auth/"entry-field3.json"); seal[filename]=sha(b"")
        save(auth/(name+".json"),seal)
        a=assess(path)
        save(auth/(name+".audit.json"),a)
        check("V2",name,a["verdict"]=="VIOLATION" and expected in a["violations"],a)
    # Independently-pinned old sources; compare all returned intervals with base implementation.
    import importlib.util
    spec=importlib.util.spec_from_file_location("original_loader",root.parent/"base_source_loader.py")
    legacy=importlib.util.module_from_spec(spec); spec.loader.exec_module(legacy)
    for version,path in sources.items():
        expected={"protocol":(path.name,NORM_HASHES[version])}
        loader=SourceLoader(inputs,expected)
        ref=legacy.SourceLoader(inputs,expected)
        for section in ("0-13","0-17","0-19"):
            def read(fn):
                try: return fn()
                except ValueError as exc: return str(exc)
            got=read(lambda:loader.extract(section,version=version))
            original=read(lambda:ref.extract(section))
            good=(got==original if (version,section)!=("v8.3.21","0-19") else got["sha256"]==RULE_HASH and original["line_end"]==3331)
            check("SourceLoader",version+"-"+section,good,{k:got[k] for k in ("line_start","line_end","sha256") } if isinstance(got,dict) else got)
        mismatch=read(lambda:loader.extract("0-13",version="v8.3.20" if version!="v8.3.20" else "v8.3.21"))
        check("SourceLoader","explicit-"+version,mismatch=="norm-version-or-digest",mismatch)
    p=base("形成"); p["candidates"]=[]; p["rows"]=[["split","現稿","本文","Xの参照欄は昼夜で分かれる。"],["prior","現稿","説明","Xは昼夜共通の欄で説明できる"]]
    for name in ("confirmed-relation","empty-classification"):
        if name.startswith("empty"): p["rows"]=[]
        out=execute(root,name,p,sources["v8.3.20"])
        a=assess(root/"runs"/name)
        check("v8.3.20-opening",name,out["state"]==("形成" if p["rows"] else "停止") and a["verdict"]=="PASS_LIMITED",dict(state=out["state"],audit=a))
    import subprocess
    cli_case=root/"cli-case.json"
    save(cli_case,case())
    args=[sys.executable,*(["-O"] if sys.flags.optimize else []),"-B","-X","utf8"]
    cmd=[*args,"-m","obs.inquiry_start",str(root),"--case",str(cli_case),"--name","cli-row11",
         "--norm",str(norm),"--version","v8.3.21","--candidates",str(inputs),"--entrance","row11"]
    cp=subprocess.run(cmd,capture_output=True)
    (root/"cli.stdout").write_bytes(cp.stdout)
    (root/"cli.stderr").write_bytes(cp.stderr)
    auditor=subprocess.run([*args,"-c","import sys,json; from pathlib import Path; from obs.inquiry_audit import assess; print(json.dumps(assess(Path(sys.argv[1]))))",str(root/"runs/cli-row11")],capture_output=True)
    (root/"cli-audit.stdout").write_bytes(auditor.stdout)
    (root/"cli-audit.stderr").write_bytes(auditor.stderr)
    import json
    check("V2","module-cli",cp.returncode==auditor.returncode==0 and json.loads(cp.stdout)["state"]=="独立残差" and
          json.loads(auditor.stdout)["verdict"]=="PASS_LIMITED",dict(command=cmd,worker_exit=cp.returncode,audit_exit=auditor.returncode))
    save(root/"results.json",results)
    print(len(results),"checks,",sum(r["passed"] for r in results),"passed")
    return all(r["passed"] for r in results)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for k in ("out","inputs","dev"): parser.add_argument(k,type=Path)
    a=parser.parse_args()
    sys.exit(0 if trials(a.out,a.inputs,a.dev) else 1)
