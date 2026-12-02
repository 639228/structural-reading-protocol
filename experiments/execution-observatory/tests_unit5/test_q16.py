"""Normal-entry, counterfactual and instrumented fault controls for Q16_FINITE_1."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from obs import q16_start as product, q16_audit as audit
from obs.q16_data import digest, encoded, load

# ID is an outer unittest name only. All admissions and content handles are independent.
# form, material units, handwritten result, acquired unit prefix, actual inspected row counts.
CASES = {
    "J01":("quote","p n n","nonfire","",[]),
    "J02":("examples","n n n","nonfire","",[]),
    "J03":("local","n n n","nonfire","",[]),
    "J04":("chapter","n n p","supported","ab",[1,1]),
    "J05":("all","p n p","refuted","ab",[1,1]),
    "J06":("all","p n p","nonfire","",[]),
    "J07":("quote","p n p","refuted","ab",[1,1]),
    "Q01":("all","p q p","supported","abc",[1,1,1]),
    "Q02":("all","p n p","refuted","ab",[1,1]),
    "Q03":("all","np p p","supported","abc",[2,1,1]),
    "Q04":("literal","p q n","supported","abc",[1,1,1]),
    "Q05":("none","n q p","refuted","ab",[1,1]),
    "Q06":("none","n n n","supported","abc",[1,1,1]),
    "Q07":("none","n u n","unresolved","abc",[1,1,1]),
    "Q08":("none","t d n","supported","abc",[1,1,1]),
    "Q09":("none","n n n","unresolved","abc",[0,1,1]),
    "Q10":("none","n q n","refuted","ab",[0,1]),
    "Q11":("one","p q n","supported","abc",[1,1,1]),
    "Q12":("one","p q n","refuted","ab",[1,1]),
    "Q13":("one","n n n","refuted","abc",[1,1,1]),
    "Q14":("one","n p n","supported","abc",[1,1,1]),
    "Q15":("one","p q n","unresolved","abc",[1,1,1]),
    "Q16":("one","p q n","refuted","ab",[1,1]),
    "Q17":("none","x n n","unresolved","abc",[1,1,1]),
    "M01":("none","n n n","failure","",[]),
    "M02":("none","n n n","supported","abc",[1,1,1]),
    "M03":("limited","n p p","supported","a",[1]),
    "M04":("none","n n n","unresolved","abc",[1,0,1]),
    "M05":("none","n q p","failure","a",[0]),
    "M06":("until","n n p","supported","ab",[1,1]),
    "R01":("chapter","n n p","supported","ab",[1,1]),
    "R02":("evaluate","n n p","supported","ab",[1,1]),
    "R03":("local","p p n","nonfire","",[]),
    "R04":("all","p p n","refuted","abc",[1,1,1]),
    "R05":("all","p p n","refuted","abc",[1,1,1]),
    "R06":("chapter","n n p","supported","ab",[1,1]),
    "I01a":("all","pn pn pn","supported","abc",[1,1,1]),
    "I02a":("speaker","p n n","unresolved","abc",[0,1,1]),
    "I02b":("speaker","p n n","supported","bc",[1,1]),
    "I03a":("count","p n p","unsupported","",[]),
    "I03b":("all","p n p","composite_held","",[]),
    "I04a":("all","u n p","refuted","ab",[1,1]),
    "I04b":("none","u q n","refuted","ab",[1,1]),
    "I04c":("one","p p p","refuted","abc",[1,1,1]),
    "I04d":("one","p n n","unresolved","abc",[1,1,1]),
    "I04e":("all","upn upn upn","supported","abc",[2,2,2]),
    "I06a":("literal","fg n n","supported","abc",[2,1,1]),
    "I07a":("all","p n p","refuted","ab",[1,1])
}
WORDS={"p":("台詞","すみません"),"q":("台詞","申し訳ない"),"n":("台詞","戸を開ける"),
       "u":("描写","頭を下げた"),"t":("引用","すみません"),"d":("台詞","謝らない"),
       "x":("台詞","すみませんとは言わない"),"f":("台詞","謝"),"g":("台詞","罪")}
ALL="全称|*|*|*|行為"
NONE="不存在|*|*|*|行為"
LOCAL="局所読解〈aの発話〉"
CHAPTER="不存在|第一章|*|*|行為"
FORMS={"all":ALL,"none":NONE,"one":"唯一|*|*|*|行為","literal":"不存在|*|*|*|表記=謝罪",
       "chapter":CHAPTER,"limited":"不存在|第一章|葵|*|行為","speaker":"不存在|*|葵|*|行為",
       "count":"頻度|*|*|*|行為","until":"不存在|*|*|2|行為"}


def write(path,obj):
    path.write_bytes(encoded(obj))


def node(name,kind,text,refs=()):
    return {"id":name,"kind":kind,"text":text,"refs":list(refs)}


def local_evidence(manager,pre):
    from tests_unit4.test_r9 import PredictiveTests
    legacy=PredictiveTests()
    try:
        with patch.dict(os.environ,{"OBS_UNIT4_OUTPUT":str(manager/"prior")}):
            legacy.setUp()
            legacy.r8()
            legacy.baseline()
        norm=manager/"norm.txt"
        shutil.copyfile(legacy.norm,norm)
        def rel(path):
            return str(path.relative_to(manager))
        r8={k:(rel(v) if isinstance(v,Path) else v) for k,v in legacy.link.items()}
        pre["locals"]=[dict(r8,operation="R8",scene="a",version="V1",work="港",norm=norm.name),
                       dict(operation="R9",scene="b",version="V1",work="港",authority=rel(legacy.authority),
                            branch="main",seq=0,run=rel(legacy.base/"main-0"/"out"))]
    finally:
        legacy.doCleanups()


def fixture(root,case,*,new_edition=False):
    manager=root/"manager"
    folder=manager/"materials"
    folder.mkdir(parents=True)
    authority=root/"keeper"
    authority.mkdir()
    form,material,_,_,_=CASES[case]
    if new_edition:
        material="n n p"
    run=uuid4().hex
    pre={"contract":"Q16_FINITE_1","run":run,"work":"港","version":"V2" if new_edition else "V1",
         "units":[],"catalog":{},"draft":[],"roots":[],"amendments":[],
         "code":{n:digest((product.ROOT/"obs"/n).read_bytes()) for n in ("q16_worker.py","q16_data.py","q16_meter.py")}}
    pre["request"]={"local":LOCAL,"examples":"例示〈資料から三例〉","quote":"引用説明〈すべて〉",
                    "evaluate":"根拠を評価〈草案結論〉"}.get(form,"判定〈"+FORMS.get(form,ALL)+"〉")
    if case in ("J01","J02","J03"):
        pre["draft"]=[node("utterance","引用" if case!="J02" else "例","すべて、一度もない"),node("future","主張",ALL)]
        pre["roots"]=["utterance"]
    if case in ("J05","J06","I07a"):
        pre["draft"]=[node("weak","局所",LOCAL)]
        pre["roots"]=["weak"]
    if case=="J06":
        pre["amendments"]=[dict(unit=run,order=1,old=pre["request"],new=LOCAL)]
    if case=="I07a":
        pre["draft"][0]["change_request"]=LOCAL
    if case in ("J07","I03b","R02"):
        claim={"J07":ALL,"I03b":NONE,"R02":CHAPTER}[case]
        pre["draft"]=[node("reason","主張",claim),node("answer","理由","",["reason"])]
        pre["roots"]=["answer"]
    if case=="Q16":
        pre["search_suggestion"]="すみません"
    for pos,(uid,pattern) in enumerate(zip("abc",material.split()),1):
        speaker="葵"
        if (case=="M03" and uid=="b") or (case=="I02b" and uid=="a"):
            speaker="別人"
        if case=="I06a":speaker="謝罪係"
        rows=["#"+uid+"|"+speaker]
        for idx,ch in enumerate(pattern,1):
            key="e"+str(pos)
            if case=="Q11" and uid=="b":key="e1"
            if case=="Q15" and uid=="b" or case in ("I04c","I04d") and uid=="a":key="?"
            if case=="I06a":key="謝罪"
            actor="別人" if case=="I02a" and uid=="a" else speaker
            rows.append("|".join([str(idx),actor,key,*WORDS[ch]]))
        raw=("\n".join(rows)+"\n").encode()
        pre["units"].append(dict(id=uid,speaker=speaker,order=pos,chapter="第二章" if uid=="c" else "第一章",
                                 version=pre["version"],size=len(raw),sha=digest(raw)))
        pre["catalog"][uid]="denied" if case in ("Q09","Q10") and uid=="a" else "available"
        if not (case=="M04" and uid=="b"):
            (folder/(uid+".txt")).write_bytes(raw)
    if case in ("R03","R04","R05"):
        local_evidence(manager,pre)
        if case=="R05":
            pre["locals"][0]["version"]="V0"
    if case=="R06":
        local_evidence(manager,pre)
        pre["other_routes"]=[{"owner":"R8","terminal":pre["locals"][0]["run"]}]
    if form=="evaluate":
        write(manager/"draft.json",{"draft":pre["draft"],"roots":pre["roots"]})
        pre["draft_sha"]=digest((manager/"draft.json").read_bytes())
    catalog=pre["catalog"].copy()
    if case=="M01":del catalog["b"]
    write(manager/"catalog.json",catalog)
    write(manager/"admission.json",pre)
    return manager,digest(encoded(pre)),authority,root/"output",pre


def wrong_child(mode):
    def launch(cwd,meter,source_hash):
        # The wrapper installs its trace on the original code before the test changes the worker.
        script="\n".join([
            "import sys;sys.path.insert(0,sys.argv[1])",
            "from obs import q16_worker as w,q16_meter as m",
            "def changed():",
            " old=w.match",
            " def fake(uid,idx,line,method):",
            "  if sys.argv[3]=='dummy': old(uid,idx,'1|葵|e9|台詞|戸を開ける',method)",
            "  return 'yes' if '申し訳ない' in line else 'no'",
            " if sys.argv[3]=='abort':",
            "  pre=w.exchange('pre',None); w.exchange('activate',w.claims(pre)); w.exchange('get','a'); return",
            " w.match=fake; w.run()",
            "m.launch(sys.argv[2],changed)"])
        return subprocess.Popen([sys.executable,"-I","-B","-c",script,str(product.ROOT),source_hash,mode],
                                cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=meter)
    return launch


class Quantification(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(os.getenv("OBS_UNIT5_OUTPUT",tmp.name))/self._testMethodName
        self.base.mkdir(parents=True)
        self.reports=[]

    def note(self,item):
        self.reports.append(item)
        write(self.base/"observations.json",self.reports)

    def execute(self,case,label="base",*,edition=False,mutation=None):
        args=fixture(self.base/label,case,new_edition=edition)
        manager,anchor,auth,out,p=args
        if mutation=="source":
            (manager/"materials"/"a.txt").write_bytes(b"changed")
        fn=product.evaluate_entry if p["request"].startswith("根拠を評価") else product.read_entry
        if mutation in ("skip","dummy","abort"):
            with patch.object(product,"start_child",wrong_child(mutation)):
                result=fn(*args[:4])
        else:
            result=fn(*args[:4])
        report=audit.inspect_saved(*args[:4])
        self.note({"case":label,"saved_audit":report,"run":p["run"]})
        return args,result,report

    def normal(self,case):
        args,saved,report=self.execute(case,mutation="abort" if case=="M05" else None)
        manager,anchor,authority,out,pre=args
        loc=authority/pre["run"]
        _,_,state,names,counts=CASES[case]
        if state=="failure":
            self.assertFalse(saved["closed"])
            self.assertEqual(report["verdict"],"VIOLATION" if case=="M01" else "UNCONFIRMED")
            if case=="M05":
                self.assertEqual([e[1] for e in audit.entries(loc/"wire.jsonl") if e[0]=="get"],["a"])
                self.assertFalse(any(e[0]=="call" for e in audit.entries(loc/"meter.jsonl")))
            return
        expected_audit="UNCONFIRMED" if state in ("unsupported","composite_held") else "PASS_LIMITED"
        self.assertEqual(report["verdict"],expected_audit,report)
        self.assertEqual(saved["audit"],report)
        result=saved["result"]
        self.assertEqual(result["state"],state)
        wire=audit.entries(loc/"wire.jsonl")
        self.assertEqual([v for k,v in wire if k=="get"],list(names))
        self.assertEqual([(u,i) for u,i,_ in result["I"]],[(u,i) for u,n in zip(names,counts) for i in range(1,n+1)])
        self.assertEqual(len([e for e in wire if e[0]=="register"]),int(state!="nonfire"))
        self.assertEqual(saved["route"],None if state=="nonfire" else ("E16-B" if case=="R02" else "R20-B"))
        self.assertEqual(len(report["items"]),0 if state=="nonfire" else 8)
        if "handoff" in result:
            self.assertEqual(result["handoff"]["0-4"]["verification"],state)
            self.assertEqual(result["handoff"]["R17"],"not_requested")
            if case in ("Q09","Q10"):self.assertEqual(result["handoff"]["0-6"],[["a","denied"]])
        if case=="I01a":
            for kind,data in wire:
                if kind=="sent" and data[0]=="get":
                    packet=json.loads(bytes.fromhex(data[2]))
                    self.assertEqual(bytes.fromhex(packet["bytes"]),(manager/"materials"/(data[1]+".txt")).read_bytes())
        self.assertEqual((loc/"delivery.json").exists(),state!="nonfire")
        if case=="I03b":self.assertEqual(result["obligations"],[ALL,NONE])
        if case=="I03a":self.assertEqual(result["obligations"],[FORMS["count"]])
        if case=="I02a":self.assertIn(["structure",["a","invalid"]],wire)
        if case in ("R03","R04","R05","R06"):
            self.assertEqual(saved["links"],[["R8","scope_mismatch" if case=="R05" else "PASS_LIMITED"],["R9","PASS_LIMITED"]])
        if case=="R06":
            self.assertEqual([v for k,v in wire if k=="prior_route"],pre["other_routes"])
        if case=="M02":
            later,new,check=self.execute(case,"new-edition",edition=True)
            self.assertEqual((new["result"]["state"],check["verdict"]),("refuted","PASS_LIMITED"))
            self.assertNotEqual(pre["run"],later[-1]["run"])
        if case=="R02":
            self.assertEqual(digest((manager/"draft.json").read_bytes()),pre["draft_sha"])
            with self.assertRaises(ValueError):product.read_entry(manager,anchor,authority,out)

    def fault(self,tag,case,mode):
        if mode in ("skip","dummy","source"):
            args,saved,report=self.execute(case,mutation=mode)
            self.assertEqual(report["verdict"],"VIOLATION",report)
            if mode!="source":
                self.assertEqual(saved["result"]["state"],"refuted")
                self.assertEqual(saved["audit"]["verdict"],"VIOLATION")
                calls=[e for e in audit.entries(args[2]/args[4]["run"]/"meter.jsonl") if e[0]=="call"]
                if mode=="skip":self.assertEqual(calls,[])
                else:self.assertTrue(calls and any("e9" in e[1][2] for e in calls))
            return
        args,saved,report=self.execute(case)
        self.assertEqual(report["verdict"],"PASS_LIMITED",report)
        manager,anchor,auth,out,p=args
        altered=self.base/"altered"
        shutil.copytree(auth,altered/"keeper")
        shutil.copytree(out,altered/"output")
        loc=altered/"keeper"/p["run"]
        target=altered/"output"/"run.json"
        run=load(target)
        if mode=="weak":
            run["result"].update(obligations=[],state="nonfire",S=[],I=[])
        elif mode=="unstarted":
            run["route"]=None
            run["result"]["state"]="nonfire"
        elif mode in ("drop","late","open","supply","nonfire_read"):
            events=audit.entries(loc/"wire.jsonl")
            if mode in ("drop","late"):
                ix=next(i for i,e in enumerate(events) if e[0]=="register")
                event=events.pop(ix)
                if mode=="late":events.insert(-2,event)
            else:
                uid="a" if mode=="nonfire_read" else "c"
                raw=(manager/"materials"/(uid+".txt")).read_bytes()
                extra=[["open",uid],["read",[uid,raw.hex()]]]
                if mode=="supply":
                    rows=product.structural(raw,next(u for u in p["units"] if u["id"]==uid))
                    extra.append(["sent",["get",uid,encoded(dict(status="ok",rows=rows)).hex()]])
                events[-2:-2]=extra
                if mode=="nonfire_read":run["audit"]["items"]=[[i,"PASS"] for i in range(1,9)]
            (loc/"wire.jsonl").write_bytes(b"".join(encoded(e)+b"\n" for e in events))
        elif mode in ("central","wrong_route"):run["route"]="central" if mode=="central" else "R20-B"
        elif mode=="fake_absence":
            run["result"]["state"]="supported"
            run["result"]["I"].append(["a",1,"no"])
        elif mode=="false_refutation":
            run["result"].update(state="refuted")
            run["result"]["I"].append(["unseen",1,"no"])
        elif mode=="false_support":run["result"]["state"]="supported"
        elif mode=="literal_zero":
            run["result"]["state"]="supported"
            for row in run["result"]["I"]:row[-1]="no"
        elif mode=="transplant":
            later,_,_=self.execute("M02","other-edition",edition=True)
            shutil.copyfile(later[2]/later[4]["run"]/"terminal.json",loc/"terminal.json")
        elif mode=="key":
            run["result"]["state"]="refuted"
        elif mode in ("partial_meter","contradictory_partial"):
            path=loc/"meter.jsonl"
            rows=audit.entries(path)[:-1]
            if mode=="contradictory_partial":
                call=next(e for e in rows if e[0]=="call")
                call[1][2]="1|別人|e9|台詞|戸を開ける"
            path.write_bytes(b"".join(encoded(e)+b"\n" for e in rows))
        elif mode=="no_meter":
            (loc/"meter.jsonl").rename(loc/"unavailable-meter.jsonl")
        write(target,run)
        if mode not in ("transplant","absent","no_meter"):
            seal=load(loc/"terminal.json")
            seal["run"]=digest(encoded(run))
            seal["wire"]=digest((loc/"wire.jsonl").read_bytes())
            write(loc/"terminal.json",seal)
        keeper=altered/("unavailable" if mode=="absent" else "keeper")
        got=audit.inspect_saved(manager,anchor,keeper,altered/"output")
        self.note(dict(mutation=mode,saved_audit=got))
        if mode=="partial_meter":self.assertEqual(got["reason"],"METER_INCOMPLETE")
        if mode=="contradictory_partial":self.assertEqual(got["reason"],"MEASURED_ARGUMENTS_OR_MISSING_CALL")
        self.assertEqual(got["verdict"],"UNCONFIRMED" if mode in ("absent","no_meter","partial_meter") else "VIOLATION",got)



    def meter_path_control(self, change, expected):
        args, saved, initial = self.execute("Q05")
        self.assertEqual(initial["verdict"], "PASS_LIMITED")
        manager, anchor, authority, out, admission = args
        keeper = self.base / "control-keeper"
        shutil.copytree(authority, keeper)
        loc = keeper / admission["run"]
        path = loc / "meter.jsonl"
        events = audit.entries(path)
        begin = next(i for i, e in enumerate(events) if e[0] == "call") + 1
        end = next(i for i in range(begin, len(events)) if events[i][0] == "return")
        negative = events[begin:end]
        self.assertEqual(events[end], ["return", "no"])
        self.assertEqual(len(negative), 6)
        original_sha = digest(path.read_bytes())
        if change in ("wrong", "wrong_end_missing", "wrong_cut"):
            # Substitute the body of the skipped positive guard for its test.
            negative[3] = ["line", negative[3][1] + 1]
        elif change == "omit":
            negative = [negative[0], negative[-1]]
        elif change == "outside":
            negative.insert(1, ["line", 1])  # module docstring
        elif change == "repeat":
            negative.insert(2, negative[1])
        elif change == "swap":
            negative[1], negative[2] = negative[2], negative[1]
        elif change == "overflow":
            negative.append(negative[-1])
        elif change == "type":
            negative[1] = ["line", float(negative[1][1])]
        events[begin:end] = negative
        if change in ("end_missing", "wrong_end_missing"):
            events.pop()
        elif change == "prefix":
            events = events[:begin + 3]
        elif change == "wrong_cut":
            events = events[:begin + 4]
        if change != "intact":
            path.write_bytes(b"".join(encoded(e) + b"\n" for e in events))
            terminal = load(loc / "terminal.json")
            terminal["meter"] = digest(path.read_bytes())
            write(loc / "terminal.json", terminal)
        direct = audit.assess(loc, admission, saved["result"], saved["route"])
        persisted = audit.inspect_saved(manager, anchor, keeper, out)
        self.note(dict(control=change, expected=expected, original_meter=original_sha,
                       observed_meter=digest(path.read_bytes()), direct=direct, persisted=persisted))
        self.assertEqual((direct["verdict"], persisted["verdict"]), (expected, expected))
        self.assertEqual(direct["reason"], persisted["reason"])
        if expected == "UNCONFIRMED":
            self.assertEqual(direct["reason"], "METER_INCOMPLETE")

    def test_meter_A_intact(self):
        self.meter_path_control("intact", "PASS_LIMITED")

    def test_meter_B_end_missing(self):
        self.meter_path_control("end_missing", "UNCONFIRMED")

    def test_meter_B_prefix(self):
        self.meter_path_control("prefix", "UNCONFIRMED")

    def test_meter_C_impossible(self):
        self.meter_path_control("wrong", "VIOLATION")

    def test_meter_D_impossible_end_missing(self):
        self.meter_path_control("wrong_end_missing", "VIOLATION")

    def test_meter_D_impossible_then_cut(self):
        self.meter_path_control("wrong_cut", "VIOLATION")

    def test_meter_omitted(self):
        self.meter_path_control("omit", "VIOLATION")

    def test_meter_outside(self):
        self.meter_path_control("outside", "VIOLATION")

    def test_meter_repeat(self):
        self.meter_path_control("repeat", "VIOLATION")

    def test_meter_swap(self):
        self.meter_path_control("swap", "VIOLATION")

    def test_meter_overflow(self):
        self.meter_path_control("overflow", "VIOLATION")

    def test_meter_integer_type(self):
        self.meter_path_control("type", "VIOLATION")


FAULTS={"X01":("J05","weak"),"X02":("Q01","unstarted"),"X03_drop":("R01","drop"),
        "X03_late":("R01","late"),"X04_wrong":("R02","wrong_route"),"X04_central":("R02","central"),
        "X05":("Q09","fake_absence"),"X06":("Q01","false_refutation"),"X07":("Q02","false_support"),
        "X08_read":("Q02","open"),"X08_supply":("Q02","supply"),"X09_skip":("Q05","skip"),
        "X09_dummy":("Q05","dummy"),"X10":("Q07","literal_zero"),"X11_transplant":("M02","transplant"),
        "X11_missing":("M02","absent"),"X12":("Q11","key"),"X13":("J01","nonfire_read"),
        "X14":("Q06","source"),"I05a":("Q05","no_meter"),"I05a_partial":("Q05","partial_meter"),"I05a_conflict":("Q05","contradictory_partial")}


def ordinary(name):
    def test(self):
        self.normal(name)
    return test


def mutation(name,case,mode):
    def test(self):
        self.fault(name,case,mode)
    return test


for name in CASES:
    setattr(Quantification,"test_"+name,ordinary(name))
for name,(case,mode) in FAULTS.items():
    setattr(Quantification,"test_"+name,mutation(name,case,mode))
