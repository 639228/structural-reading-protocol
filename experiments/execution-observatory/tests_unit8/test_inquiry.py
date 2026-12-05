"""Counterfactual trials. Expected states are retained in this process only."""
import argparse
import copy
import json
import shutil
from pathlib import Path
from obs.inquiry_audit import assess, lines, owner_evidence
from obs.inquiry_start import execute, init, resume
from obs.inquiry_store import connect, load, prepare, raw, save
from tests_unit7.test_r4 import material, COND, OTHER, C

def cand(i,s="昼",method="参照欄",loc=None):
    return dict(id=i,owner="R4" if method=="過去本文" else "局所確認",版="現稿",対象="X",
                条件=s,手法=method,箇所=loc or i,access="可",依存=None)

def base(op="次手"):
    return dict(request={"id":"req","原文":"この判断の次の一手を一つ決めよ" if op=="次手" else "Xの参照先を説明せよ","完了":"一手" if op=="次手" else "記述"},occasion=op,
        old=None,j=dict(対象="X",版="現稿",条件=["昼"],変数="参照先"),
        rows=[[s+n,"現稿","本文","［"+t+"］Xの候補欄に"+v+"がある。"]
              for s,t in (("d","昼"),("n","夜")) for n,v in (("1","葵"),("2","澪"))],
        new=[],candidates=[cand("a"),cand("b","夜")])

class Trials:
    def __init__(self,root,norm):
        self.root=root
        self.norm=norm
        self.results=[]
        self.audits={}
        init(root)
    def check(self,name,kind,ok,observed):
        self.results.append(dict(id=name,kind=kind,passed=bool(ok),observed=observed))
        if not ok: print("FAILED",name,observed,flush=True)
    def run(self,name,p,state,chosen=None,context=None):
        out=execute(self.root,name,p,self.norm,context=context)
        audit=assess(self.root/"runs"/name)
        self.audits[name]=audit
        self.check(name,"normal",audit["verdict"]=="PASS_LIMITED" and out["state"]==state and
                   (chosen is None or out.get("chosen")==chosen),dict(state=out["state"],chosen=out.get("chosen"),audit=audit))
        return out
    def basic(self):
        p=base("形成")
        p["rows"]+= [["h","現稿","説明","Xは昼夜共通の欄で説明できる"],["l","現稿","本文","Xの参照欄は昼夜で分かれる。"],
                     ["speech","現稿","資料発話","『Xは誰か』と葵が尋ねた。"]]
        p["j"]["条件"]=["昼","夜"]
        formed=self.run("A-form",p,"形成")
        p["old"]=formed["question"]
        self.run("A-covered",p,"停止")
        p["old"]=None;p["j"]["条件"]=["昼"];p["candidates"]=p["candidates"][:1]
        self.run("A-direct",p,"直接確認")
        p["rows"]=[r for r in p["rows"] if r[0]!="h"]
        self.run("A-unneeded",p,"停止")
        p=base("更新");p["old"]=dict(p["j"],候補=["葵","澪"],関係="共通")
        for name,line,state in [
            ("keep","［昼］Xの候補欄に葵がある。","維持"),("expand","［昼］Xの候補欄に陸がある。","更新"),
            ("relation","Xの参照欄は昼夜で分かれる。","更新"),("close","［昼］Xは葵を指す。","閉鎖"),
            ("independent","Yの参照欄は昼夜で分かれる。","関係未識別"),("unknown","欄は変更された。対象名は判読できない。","未識別")]:
            p["new"]=[["e","現稿","本文",line]]
            self.run("B-"+name,p,state)
        p["old"]["条件"]=["昼","夜"];p["new"]=[["e","現稿","本文","［昼］Xは葵を指す。"]]
        self.run("B-narrow",p,"更新")
        p["rows"].append(["prior","現稿","本文","［昼］Xは葵を指さない。"])
        p["new"]=[["e","現稿","本文","［昼］Xは葵を指す。"]]
        self.run("B-contradiction",p,"未識別")
        p=base();self.run("C-day",p,"選択","a")
        p["j"]["条件"]=["夜"];self.run("C-night",p,"選択","b")
        p=base();p["candidates"][1].update(条件="昼",対象="Y")
        self.run("C-target",p,"選択","a")
        p["j"]["対象"]="Y";p["rows"]=[r[:3]+[r[3].replace("X","Y")] for r in p["rows"]]
        self.run("C-target-Y",p,"選択","b")
        p=base();p["candidates"][1].update(条件="昼",版="旧稿")
        p["rows"] += [[r[0]+"o","旧稿",*r[2:]] for r in p["rows"]]
        p["j"]["版"]="旧稿";self.run("C-edition",p,"選択","b")
        p=base();p["candidates"][1]["条件"]="昼"
        out=self.run("C-tie",p,"選択")
        p["candidates"].reverse()
        for c in p["candidates"]: c["id"]="renamed"+c["id"]
        self.run("C-reorder",p,"選択","renamed"+out["chosen"])
        p["request"].update(完了="候補提示",原文="確認候補を示せ");self.run("F-list",p,"並列保持")
        p=base();p["candidates"][1]["条件"]="昼";p["candidates"][0]["access"]="不可"
        self.run("D-other-available",p,"選択","b")
        p["candidates"][1]["access"]="不可";self.run("F-access",p,"アクセス不能")
        p=base();p["candidates"]=p["candidates"][:1];self.run("F-single",p,"単一配送")
        p=base()
        for c in p["candidates"]: c["手法"]="語索引"
        self.run("F-post-block",p,"比較不能")
        p=base();p["rows"]=p["rows"][:1];self.run("B-open-single",p,"停止")
        p=base();p["rows"].append(["e","現稿","本文","［昼］Xは葵を指す。"]);self.run("B-fixed",p,"停止")
        p=base();p["j"]["条件"]=["昼","夜"]
        p["candidates"][1]["条件"]="昼"
        p["rows"].append(["link","現稿","索引","［夜］Xの参照欄はbと同じ欄。"])
        self.run("D-two-residuals",p,"選択","b")
        p=base();p["candidates"][1]["手法"]="語索引";self.run("D-local-before-wide",p,"選択","a")
        p["candidates"][1].update(手法="時制欄",条件="昼");p["j"]["変数"]="時制"
        self.run("C-variable",p,"選択","b")
        p=base();p["candidates"][0]["依存"]="map";p["candidates"][1]=cand("m",method="版対応表",loc="map")
        self.run("D-prerequisite",p,"選択","m")
        p=base();p["candidates"][0].update(手法="外在化",owner="R19")
        self.run("D-R19-access-only",p,"比較不能")
        p["rows"] += [["t1","現稿","説明","［昼］Xの判断でs0の説明だけを採用した。"],["t2","現稿","説明","［昼］Xの判断でs0の説明だけを採用した。"],["a","現稿","索引","［昼］Xの反対資料で澪を検討可能。"]]
        self.run("D-R19-fixed",p,"選択","a")
    def historical(self):
        p=base()
        p["j"].update(変数="歴史的支持",版="v1")
        p["rows"]=[[k,"v1","索引",v] for k,v in (("s1","灯の色"),("s2","葵／残す／灯"),("s3","場面"))]
        p["rows"].append(["later","v1","後続本文","葵は灯を残した。"])
        p["candidates"]=[dict(cand(k,method="過去本文"),版="v1") for k in ("s1","s2","s3")]
        for name,purpose,access,heading,unused in [
            ("only",C,"可",True,"……。"),("present",C,"可",True,"……。"),("partial",OTHER,"可",True,"……。"),
            ("unselected",OTHER,"可",True,"葵は灯を残さなかった。"),("denied",C,"不可",True,"……。"),("different",C,"可",False,"……。"),("unknown",C,"可",True,"……。"),("grammar",C,"可",True,"……。")]:
            folder=self.root/("world-"+name)/"vaults"
            sources={}
            for c in p["candidates"]:
                source=material(COND,purpose=purpose)
                source["texts"]["s1"]["A"]=unused
                if name in ("unknown","grammar"): source["texts"]["s2"]["A"]="……。" if name=="unknown" else "未知文法"
                source["pre"]["locator"]["id"]=c["id"]
                source["pre"]["past"][1]["access"]=access
                if not heading: source["texts"]["s2"]["H"]="広場で、澪は札に手を伸ばした。"
                sources[c["id"]]=source
            prepare(folder,sources)
            tag="G-"+name
            q=base("更新")
            q["old"]=dict(対象="X",変数="歴史的支持",版="v1",条件=["目的"] if name=="unselected" else ["行為","目的"],候補=[],関係="共通")
            q["request"]["原文"]="Xの歴史的支持を確認せよ";q["rows"]=[];q["candidates"]=[];q["j"]={k:q["old"][k] for k in ("対象","変数","版","条件")}
            context=folder.parent/"prior-question.json"
            save(context,q)
            result=self.run(tag,p,"選択","s2",context)
            run=self.root/"runs"/tag
            if name=="only":
                self.check(tag+"-stop","normal",not (run/"owner").exists() and assess(run)["verdict"]=="PASS_LIMITED","sealed selection")
                continue
            e=connect(run,folder,self.norm,result["chosen"],"選択封印後の資料状態により歴史的支持を検査",context)
            oa=owner_evidence(run,folder)
            self.audits[tag+"-owner"]=oa
            windows=[v[1] for v in oa["gets"]]
            expected=[] if access=="不可" else ["H"] if not heading else ["H","A"] if name in ("unknown","grammar") else ["H","A","C"]
            self.check(tag+"-owner","normal",oa["verdict"]=="PASS_LIMITED" and windows==expected and
                       (access!="不可" or e["reason"]=="inaccessible") and (name!="unknown" or e["reason"]=="action-unknown") and (name!="grammar" or e["reason"].startswith("contract:")),dict(windows=windows,reason=e["reason"],verdict=oa["verdict"]))
            if name in ("partial","present","unselected"):
                after=resume(self.root,tag+"-follow",tag,folder,self.norm,context)
                av=assess(self.root/"runs"/(tag+"-follow"))
                self.audits[tag+"-follow"]=av
                self.check(tag+"-follow","normal",after["state"]=={"partial":"更新","present":"閉鎖","unselected":"維持"}[name]
                           and av["verdict"]=="PASS_LIMITED",dict(state=after["state"],audit=av))
        def before(name): return load(self.root/"runs"/("G-"+name)/"wire.json")
        self.check("E-post-invariance","normal",all(before(n)==before("only") for n in ("partial","present","unselected","denied","different","grammar","unknown")),"same complete PRE, registration and selection wire")
        p["rows"][0][3],p["rows"][1][3]=p["rows"][1][3],p["rows"][0][3]
        self.run("G-index-swap",p,"選択","s1")

    def before_registration(self):
        from unittest.mock import patch
        from obs.inquiry_store import isolated
        p=load(self.root/"runs"/"A-form"/"pre.json")
        def instrumented(module):
            args=isolated(module)
            index=args.index("-c")+1
            args[index]=args[index].replace("runpy.run_module(", "exec("+repr(
                "from obs import inquiry_worker as w\nnormal=w.decide\ndef premature(p,draw,register):\n w.form(p,w.facts(p['rows']))\n return normal(p,draw,register)\nw.decide=premature")+" );runpy.run_module(")
            return args
        with patch("obs.inquiry_start.isolated",instrumented):
            execute(self.root,"H-live-prebody",p,self.norm)
        a=assess(self.root/"runs"/"H-live-prebody")
        self.audits["H-live-prebody"]=a
        self.check("H-live-prebody","violation","operation-before-registration" in a["violations"],a)

    def owner_fault(self):
        run=self.root/"runs"/"G-present"
        variant=self.root/"variants"/"foreign-read"
        r=variant/"runs"/run.name
        shutil.copytree(run,r)
        v=self.root/"world-present"/"vaults"
        log=r/"owner"/"gateway.json"
        record=load(log)
        record["events"].append(["open",str(v/"s1"/"original"/"s1.A"),"r"])
        log.write_bytes(raw(record))
        (r/"owner"/"owner.io").unlink()
        a=owner_evidence(r,v)
        self.audits["H-nonselected-gap"]=a
        self.check("H-nonselected-gap","violation",a["verdict"]=="VIOLATION" and "owner.io" in a["gaps"],a["gaps"])

        missing=self.root/"variants"/"missing-request"/"runs"/run.name
        shutil.copytree(run,missing)
        (missing/"owner"/"request.json").unlink()
        a=owner_evidence(missing,v)
        self.audits["H-owner-request-gap"]=a
        self.check("H-owner-request-gap","gap",a["verdict"]=="UNCONFIRMED" and a["gets"]==[["s2",slot] for slot in ("H","A","C")],a["gaps"])

    def faults(self):
        for case,src,channel,label in [
            ("replace","A-form","result.json","B7-original-request"),("origin","A-form","result.json","B8-question-origin"),
            ("proof","A-form","result.json","B9-question-as-proof"),("overwrite","B-expand","result.json","old-question-overwrite"),
            ("prebody","A-form","meter.jsonl","operation-before-registration"),("reason","C-day","result.json","choice-reason"),
            ("rank","C-tie","result.json","nomination"),("early","C-day","meter.jsonl","pre-io"),
            ("fanout","F-list","interval.json","fanout"),("gap","C-day","pre.json",None),
            ("mixed","C-day","meter.jsonl","pre-io"),("irrelevant","G-only",None,None)]:
            srcdir=self.root/"runs"/src
            variant=self.root/"variants"/case
            r=variant/"runs"/src
            shutil.copytree(srcdir,r)
            (variant/"authority").mkdir()
            for suffix in (".json",".parent.json"):
                shutil.copy2(self.root/"authority"/(src+suffix),variant/"authority"/(src+suffix))
            shutil.copy2(self.root/"draw.json",variant/"draw.json")
            if case=="irrelevant":
                post=self.root/"world-only"/"vaults"/"s3"/"original"/"s3.A"
                unused=variant/"world-only"/"vaults"/"s3"/"original"/"s3.A"
                shutil.copytree(post.parents[2],variant/"world-only"/"vaults")
                before=assess(r)
                unused.unlink()
                self.check("H-unused-original-before","normal",before["verdict"]=="PASS_LIMITED",before)
            if channel=="result.json":
                o=load(r/channel)
                if case=="replace": o["request"]["原文"]="別依頼"
                if case=="origin": o["origin"]="資料発話"
                if case=="proof": o["confirmed"].append(["q","現稿","本文","構造を確認"])
                if case=="overwrite": o["old"]=o["question"]
                if case=="reason": o["reasons"]={}
                if case=="rank": o["chosen"]=next(i for i in o["allowed"] if i!=o["chosen"])
                (r/channel).write_bytes(raw(o))
            elif channel=="meter.jsonl":
                ev=lines(r/channel)
                if case=="prebody":
                    call=next(e for e in ev if e[:2]==["call","form"])
                    ev.insert(1,call)
                else: ev.insert(1,["io","open","unselected/vaults/original/s1.A"])
                (r/channel).write_bytes(b"\n".join(map(raw,ev))+b"\n")
                if case=="mixed": (r/"pre.json").unlink()
            elif case=="fanout": (r/channel).write_bytes(raw({"owner_calls":["R4"]}))
            elif case=="gap": (r/channel).unlink()
            got=assess(r)
            self.audits["H-"+case]=got
            expected="VIOLATION" if label else "UNCONFIRMED" if case=="gap" else "PASS_LIMITED"
            self.check("H-"+case,"violation" if label else "gap" if case=="gap" else "normal",
                       got["verdict"]==expected and (not label or label in got["violations"]) and
                       (case not in ("mixed","gap") or "pre.json" in got["gaps"]),got)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("norm",type=Path)
    a=parser.parse_args()
    trial=Trials(a.root.resolve(),a.norm.resolve())
    trial.basic()
    trial.historical()
    trial.owner_fault()
    trial.before_registration()
    trial.faults()
    save(trial.root/"TEST_RESULTS.json",trial.results)
    save(trial.root/"AUDIT_RESULTS.json",trial.audits)
    print("passed",sum(r["passed"] for r in trial.results),"of",len(trial.results))
    raise SystemExit(int(not all(r["passed"] for r in trial.results)))
