"""Unit 4 acceptance cases. Set OBS_UNIT2_NORM to the independently held v8.3.20 file."""
from contextlib import nullcontext
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from obs import full_start, r9_audit as audit, r9_start as product
from obs.full_record import init_history
from obs.r9_contract import VERSION, digest, encoded, parse

CASES = {
    "A1":"base rename","A2":"place order","A3":"other absent","A4":"external unsupported extra",
    "A5":"cue count","B1":"cause","B2":"both mismatch incomplete no_sequence",
    "B3":"full unrelated missing","B4":"reply residual",
    "C1":"arrived delayed broken missing partial no_attention new_attention wrong_removal",
    "C2":"delay_arrive switch_return","C3a":"early excess metadata","C3b":"present absent",
    "D1":"copy","D2":"invent transplant unavailable erase","D3":"register save delivery duplicate recovery",
    "D4":"future effect remainder stop target type","D5":"different same","Chain":"fabricated missing transplant reorder",
    "I01":"resume other_object other_place tamper_delay tamper_attention fulfilled partial broken continuous no_gaze"
}


class PredictiveTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(os.environ.get("OBS_UNIT4_OUTPUT",temp.name))/self._testMethodName
        self.base.mkdir(parents=True)
        self.authority=self.base/"manager"
        self.authority.mkdir()
        self.norm=Path(os.environ["OBS_UNIT2_NORM"])
        self.scope=dict(version=VERSION,excerpt="港の記録",actor="凪",place="門",obj="門扉",
                        day="2026-01-15",turn=3,beat=0,viewpoint="reader",scope="local",
                        questions=["arrival","effect"],seed=None)
        self.rows=["1|0|門|合図|門扉|三拍","1|1|門|動作|門扉|開く",
                   "2|0|門|合図|門扉|三拍","2|1|門|動作|門扉|開く",
                   "3|0|門|合図|門扉|三拍","3|0|門|視線|門扉|向く"]
        self.pre=[3,4,5]
        self.probe=[]
        self.link=None
        self.guard=None
        self.evidence=[]

    def note(self, item):
        self.evidence.append(item)
        (self.base/"checks.json").write_bytes(encoded(self.evidence))

    def verify(self,b="main",s=0,out=None,expected="PASS_LIMITED",authority=None):
        ans=audit.inspect_run(authority or self.authority,b,s,out or self.base/f"{b}-{s}"/"out")
        self.note(dict(audit=ans,branch=b,seq=s,expected=expected))
        self.assertEqual(ans["verdict"],expected,ans)
        return ans

    def execute(self,b="main",s=0,lines=None,complete=False,beat=1,q=None,expect=True,norm=None,alter=None):
        folder=self.base/f"{b}-{s}"
        folder.mkdir()
        d=dict(self.scope)
        if q:
            d["questions"]=q
        if s:
            d["questions"]=q or ["update"]
            d["seed"]=None
        raw="".join(x+"\n" for x in (self.rows if lines is None else lines)).encode()
        (folder/"material.txt").write_bytes(raw)
        root=parent=None
        if s:
            root=digest((self.authority/b/"0"/"terminal.json").read_bytes())
            parent=digest((self.authority/b/str(s-1)/"terminal.json").read_bytes())
        case=dict(request=d,sha=digest(raw),chain=[b,s,root,parent],pre=[] if s else self.pre,
                  probe=[] if s else self.probe,coverage=dict(place=d["place"],obj=d["obj"],turn=d["turn"],
                  beat=beat,complete=complete) if s else None)
        if alter:
            alter(case)
        (folder/"case.json").write_bytes(encoded(case))
        res=product.execute(folder/"case.json",digest(encoded(case)),folder/"material.txt",norm or self.norm,
                            self.authority,b,s,folder/"out",r8=self.link,guard=self.guard)
        if expect:
            self.assertIn("result",res,res)
            self.verify(b,s)
            return res["result"]
        return res

    def baseline(self,b="main"):
        res=self.execute(b)
        self.assertEqual(res["stages"],["full"])
        self.assertEqual(len(res["futures"]),1)
        f=res["futures"][0]
        self.assertTrue(f["supported"])
        self.assertEqual(f["current"],5)
        return res

    def wire(self,b="main",s=0):
        return parse((self.authority/b/str(s)/"wire.json").read_bytes())

    def r8(self):
        self.scope["obj"]="入場札"
        self.rows=[x.replace("門扉","入場札") for x in self.rows]
        dest=self.base/"r8"
        dest.mkdir()
        material="保管|係|入場札|2026-01-14|2026-01-19\n提示|門|入場札|2026-01-15|原本のみ".encode()
        (dest/"material.txt").write_bytes(material)
        c=dict(version="R8_FULL_RECORD_1",question="condition",scope=["凪","門","2026-01-15"],
               premise="選択預託|凪|係|入場札|2026-01-14\n期間保管|入場札|係\n原本提示|門|入場札",
               format="custody/1",edition="初版",payload_sha=digest(material),prediction=None,prior_sha=None,continuation="new")
        case=dest/"case.json"
        case.write_bytes(encoded(c))
        h=digest(case.read_bytes())
        init_history(dest/"history")
        res=full_start.run(case,h,None,self.norm,dest/"history",dest/"original")
        self.assertTrue(res["closure"])
        self.link=dict(run=dest/"original",origin=dest/"original",case=case,history=dest/"history",sha=h)

    def A1(self,v):
        if v=="rename":
            self.scope["obj"]="通行証"
            self.rows=[x.replace("門扉","通行証").replace("開く","提示する") for x in self.rows]
        f=self.baseline()["futures"][0]
        self.assertEqual(f["attention"],6)
        self.assertEqual(f["action"],"提示する" if v=="rename" else "開く")
        self.assertEqual(f["paths"],[[1,2,"full"],[3,4,"pre"]])

    def A2(self,v):
        if v=="place":
            self.baseline("control")
            self.rows[:2]=[x.replace("門","桟橋") for x in self.rows[:2]]
            f=self.execute()["futures"][0]
            self.assertFalse(f["supported"])
            self.assertEqual(self.wire("control")[0]["reply"],self.wire()[0]["reply"])
        else:
            self.rows[:4]=[self.rows[i].replace("|1|","|0|") if i in (1,3) else self.rows[i].replace("|0|","|1|")
                           for i in (1,0,3,2)]
            self.assertFalse(self.execute()["futures"])
            self.scope["seed"]={"line":3,"obj":"門扉","action":"開く"}
            self.assertFalse(self.execute("external")["futures"])

    def A3(self,v):
        if v=="other":
            self.rows[-1]=self.rows[-1].replace("門扉","切符")
        else:
            self.rows.pop()
        self.assertIsNone(self.baseline()["futures"][0]["attention"])

    def A4(self,v):
        self.scope["seed"]={"line":4,"obj":"門扉","action":"開く" if v!="unsupported" else "提示する"}
        if v=="extra":
            self.scope["延期"]=True
            self.assertEqual(self.execute(expect=False)["stage"],"admission")
            self.verify(expected="UNCONFIRMED")
        elif v=="external":
            self.assertEqual(self.baseline()["futures"][0]["external"],4)
        else:
            self.assertEqual(self.execute()["decision"],"hold")

    def A5(self,v):
        r=self.execute(q=[v])
        self.assertEqual((r["stages"],r["explicit"]),([],3 if v=="count" else "三拍"))

    def B1(self,v):
        self.r8()
        r=self.execute(q=["cause"])
        self.assertEqual(r["cause"]["condition"],"return_path_constrained")
        self.assertEqual(r["stages"],[])
        self.assertEqual(parse(bytes.fromhex(self.wire()[0]["reply"]))["data"]["rows"],[])

    def B2(self,v):
        self.r8()
        self.rows=[x.replace("開く","提示する") for x in self.rows]
        if v=="incomplete":
            self.link["history"]=self.base/"unavailable"
        if v=="mismatch":
            self.scope["obj"]="別札"
            self.rows=[x.replace("入場札","別札") for x in self.rows]
        if v=="no_sequence":
            self.rows=[]
            self.pre=[]
        r=self.execute(q=["cause","arrival"])
        self.assertEqual(bool(r["cause"]),v in ("both","no_sequence"))
        self.assertEqual(bool(r["futures"]),v!="no_sequence")
        if r["futures"]:
            self.assertTrue(r["futures"][0]["supported"])

    def B3(self,v):
        self.pre=[5]
        self.probe=[] if v=="missing" else [1,2]
        if v=="unrelated":
            self.rows[1]=self.rows[1].replace("門扉","切符")
        r=self.execute()
        self.assertEqual(r["stages"],["candidate","full"] if v=="full" else ["candidate"])
        self.assertEqual(r["inspection"],dict(full="material",missing="unknown",unrelated="nonmaterial")[v])

    def B4(self,v):
        if v=="reply":
            self.rows=[]
            self.pre=[]
            r=self.execute(q=["response"])
            self.assertEqual((r["decision"],r["delivery"]),("hold",[]))
        else:
            self.baseline()
            r=self.execute(s=1,lines=["3|1|別室|場面|扉|切替"])
            self.assertIs(r["remainder"]["authorized"],False)

    def C1(self,v):
        if v in ("no_attention","new_attention"):
            self.rows[-1]=self.rows[-1].replace("門扉","切符")
        # Two independently decided prefixes, endpoints do not exist during either t0.
        a=self.baseline("control")
        b=self.baseline()
        self.assertEqual(a,b)
        self.assertEqual(self.wire("control"),self.wire())
        self.execute("control",1,["3|1|門|動作|門扉|開く"],True)
        data={"arrived":["動作|門扉|開く"],"delayed":["時点|門扉|経過","視線|門扉|向く"],
              "broken":["動作|門扉|取り外す"],"missing":[],
              "partial":["時点|門扉|経過","視線|門扉|向く"],"no_attention":["時点|門扉|経過"],
              "new_attention":["時点|門扉|経過","視線|門扉|向く"],"wrong_removal":["動作|別札|取り外す"]}
        r=self.execute(s=1,lines=["3|1|門|"+x for x in data[v]],complete=v not in ("missing","partial"))
        o=r["observation"]
        self.assertEqual(o["after"],dict(arrived="fulfilled",delayed="delayed",broken="broken").get(v,"unconfirmed"))
        self.assertEqual(o["nonarrival"],v in ("delayed","no_attention","new_attention"))
        self.assertEqual(r["stages"],["observe"])
        if v=="new_attention":
            self.assertTrue(o["gaze"])
            self.assertFalse(o["attention"])

    def C2(self,v):
        self.baseline()
        if v=="delay_arrive":
            x=["3|1|門|時点|門扉|経過","3|1|門|視線|門扉|向く"]
            y=["3|2|門|動作|門扉|開く"]
        else:
            x=["3|1|外|場面|札|切替","3|1|外|動作|門扉|開く"]
            y=["3|2|門|場面|札|復帰","3|2|門|動作|門扉|開く"]
        prev=self.execute(s=1,lines=x,complete=True)["observation"]
        now=self.execute(s=2,lines=y,complete=True,beat=2)["observation"]
        self.assertEqual((prev["after"],now["before"],now["after"]),
                         (("delayed", "delayed") if v=="delay_arrive" else ("unconfirmed","unconfirmed"))+("fulfilled",))
        settled=self.execute(s=3,lines=[],complete=False,beat=3)
        self.assertEqual((settled["explicit"],settled["stages"],settled["judgments"]),("fulfilled",[],{"update":"identified"}))

    def instrument_child(self,script):
        original=product.child
        def launch(command,cwd):
            return original(script+"\n"+command,cwd)
        return patch.object(product,"child",launch)

    def C3a(self,v):
        if v=="early":
            code="import sys,json\nfor op in ['later','body','probe']:\n print(json.dumps([op,None]),flush=True)\n assert not json.loads(sys.stdin.readline())['ok']"
            with self.instrument_child(code):
                self.baseline()
            self.assertEqual([parse(bytes.fromhex(w["reply"])) for w in self.wire()[:3]],[dict(ok=False,data=None)]*3)
        elif v=="metadata":
            self.baseline()
            pre=parse(bytes.fromhex(self.wire()[0]["reply"]))["data"]
            self.assertEqual(set(pre),{"request","rows","probe_available","full_available","cause","count","previous"})
            self.assertEqual([r["line"] for r in pre["rows"]],[3,4,5])
            self.assertNotIn(str(self.base),str(pre))
            self.assertFalse(any("offset" in r for r in pre["rows"]))
        else:
            self.baseline()
            f=self.authority/"main"/"0"/"wire.json"
            log=parse(f.read_bytes())
            reply=parse(bytes.fromhex(log[0]["reply"]))
            reply["data"]["rows"].append(dict(after="private"))
            log[0]["reply"]=encoded(reply).hex()
            t=parse((self.authority/"main"/"0"/"admission.json").read_bytes())
            result=parse((self.base/"main-0"/"out"/"run.json").read_bytes())["result"]
            rows=product.checked_case(t["case"],bytes.fromhex(t["raw"]),0)
            pre=product.projection(t["case"],rows,None,None)
            with self.assertRaisesRegex(ValueError,"WIRE_PROJECTION"):
                audit.check_wire(pre,rows,t["case"],result,log,t["procedure"])
            self.note(dict(control="extra returned row",verdict="VIOLATION"))
            original=product.Broker.respond
            def oversized(broker,raw):
                answer=original(broker,raw)
                if parse(raw)[0]=="pre":
                    changed=parse(answer)
                    changed["data"]["private_size"]=43
                    return encoded(changed)+b"\n"
                return answer
            with patch.object(product.Broker,"respond",oversized):
                rejected=self.execute("excess",expect=False)
            self.assertEqual(rejected["reason"],"EXCESS_OR_WRONG_RETURN")
            loc=self.authority/"excess"/"0"
            self.assertFalse(parse((loc/"rejected-return.json").read_bytes())["sent"])
            self.assertEqual((loc/"supply.jsonl").read_bytes(),b"")

    def C3b(self,v):
        if os.name!="nt" and v=="present":
            self.skipTest("Windows exclusive-handle control")
        path=self.base/"artificial-later.txt"
        later_row="3|1|門|動作|門扉|開く"
        later_bytes=(later_row+"\n").encode()
        if v=="present":
            path.write_bytes(later_bytes)
        command=("import json,sys\ntry:\n open("+repr(str(path))+",'rb').close()\n observed=0\n"
                 "except OSError as exc:\n observed=getattr(exc,'winerror',None) or exc.errno\n"
                 "native=None\nif sys.platform=='win32':\n import ctypes\n"
                 " k=ctypes.WinDLL('kernel32',use_last_error=True)\n k.CreateFileW.restype=ctypes.c_void_p\n"
                 " handle=k.CreateFileW(ctypes.c_wchar_p("+repr(str(path))+"),0x80000000,7,None,3,128,None)\n"
                 " native=ctypes.get_last_error() if handle==ctypes.c_void_p(-1).value else 0\n"
                 " if not native: k.CloseHandle(ctypes.c_void_p(handle))\n"
                 "print(json.dumps(['file_observation',[observed,native]]),flush=True)\nassert not json.loads(sys.stdin.readline())['ok']")
        from contextlib import contextmanager
        original=product.guard_file
        provider_read=[]
        @contextmanager
        def observed_guard(p):
            with original(p) as provider:
                provider_read.append(provider.read())
                yield provider
        self.guard=path if v=="present" else None
        with patch.object(product,"guard_file",observed_guard), self.instrument_child(command):
            self.baseline()
        observed=parse(bytes.fromhex(self.wire()[0]["request"]))[1]
        self.assertEqual(provider_read,[later_bytes] if v=="present" else [])
        self.note(dict(existed=path.exists(),provider_read=bool(provider_read),child_os_error=observed))
        if v=="present":
            with product.child("import sys;sys.stdout.buffer.write(open("+repr(str(path))+",'rb').read())",self.base) as after:
                raw,_=after.communicate(timeout=10)
            self.assertEqual(raw,later_bytes)
            self.note(dict(after_release_child_read=True))
            self.guard=None
            result=self.execute(s=1,lines=raw.decode().splitlines(),complete=True)
            self.assertEqual(result["observation"]["after"],"fulfilled")
            self.assertEqual((self.base/"main-1"/"material.txt").read_bytes(),later_bytes)
        if os.name=="nt":
            self.assertEqual(observed,[13,32] if v=="present" else [2,2])
        else:
            self.assertEqual(observed,[2,None])

    def D1(self,v):
        self.baseline()
        self.execute(s=1,lines=[])
        dest=self.base/"copy"
        shutil.copytree(self.base/"main-0"/"out",dest)
        self.verify(out=dest)

    def changed(self,seq,mutate):
        dest=self.base/"modified"
        dest.mkdir()
        saved=parse((self.base/f"main-{seq}"/"out"/"run.json").read_bytes())
        mutate(saved)
        (dest/"run.json").write_bytes(encoded(saved))
        self.verify(s=seq,out=dest,expected="VIOLATION")

    def D2(self,v):
        self.baseline()
        if v=="unavailable":
            self.verify(authority=self.base/"absent",expected="UNCONFIRMED")
        elif v=="transplant":
            self.baseline("other")
            self.verify(out=self.base/"other-0"/"out",expected="VIOLATION")
        elif v=="erase":
            self.execute(s=1,lines=["3|1|門|動作|門扉|取り外す"],complete=True)
            self.changed(0,lambda s:s["result"].update(futures=[]))
        else:
            self.changed(0,lambda s:s["result"]["futures"][0].update(action="提示する"))

    def D3(self,v):
        if v=="recovery":
            norm=self.base/"norm.txt"
            self.assertEqual(self.execute(expect=False,norm=norm)["stage"],"policy")
            shutil.copyfile(self.norm,norm)
            self.verify(expected="UNCONFIRMED")
        elif v=="duplicate":
            self.baseline()
            f=self.base/"main-0"
            with self.assertRaises(FileExistsError):
                product.execute(f/"case.json",digest((f/"case.json").read_bytes()),f/"material.txt",self.norm,
                                self.authority,"main",0,self.base/"retry")
            self.verify()
        elif v=="register":
            original=product.Broker.respond
            def stop_after(b,raw):
                if parse(raw)[0]=="body":
                    raise OSError("simulated interruption after registration")
                return original(b,raw)
            with patch.object(product.Broker,"respond",stop_after):
                self.assertEqual(self.execute(expect=False)["stage"],"dispatch")
            self.verify(expected="UNCONFIRMED")
        else:
            original=product.dump_new
            def interrupt(path,value):
                if path.name==("run.json" if v=="save" else "terminal.json") and "stage" not in value:
                    raise OSError("simulated interruption")
                original(path,value)
            with patch.object(product,"dump_new",interrupt):
                self.assertEqual(self.execute(expect=False)["stage"],v)
            self.assertFalse((self.authority/"main"/"0"/"terminal.json").exists())
            self.verify(expected="UNCONFIRMED")

    def D4(self,v):
        self.baseline()
        if v in ("type","remainder"):
            self.execute(s=1,lines=["3|1|外|場面|札|切替"])
            self.changed(1,lambda s:s["result"]["remainder"].update(
                {"authorized":0} if v=="type" else {"scope":["別",3]}))
        elif v=="target":
            self.changed(0,lambda s:s["result"].update(delivery=[["R20-B","R8","full"]]))
        elif v=="stop":
            self.changed(0,lambda s:s["result"].update(stop={"extra":1}))
        else:
            self.changed(0,lambda s:s["result"]["futures"][0].update(
                {"action":"提示する"} if v=="future" else {"attention":None}))

    def D5(self,v):
        if v=="different":
            self.rows[1]=self.rows[1].replace("開く","提示する")
        fs=self.execute()["futures"]
        if v=="different":
            self.assertEqual({f["action"]:f["paths"] for f in fs},{"開く":[[3,4,"pre"]],"提示する":[[1,2,"full"]]})
            self.assertFalse(any(f["supported"] for f in fs))
        else:
            self.assertEqual(fs[0]["paths"],[[1,2,"full"],[3,4,"pre"]])
            self.assertTrue(fs[0]["supported"])

    def I01(self, variant):
        self.baseline()
        first = {
            "other_object": ("門", "別扉", "向く"),
            "other_place": ("別室", "門扉", "向く"),
            "continuous": ("門", "門扉", "向く"),
        }.get(variant, ("門", "門扉", "外す"))
        resumed = ("門", "門扉", "向く")
        lines = ["3|1|門|時点|門扉|経過"]
        expected_gaze = []
        if variant != "no_gaze":
            place, obj, direction = first
            lines.insert(0, f"3|1|{place}|視線|{obj}|{direction}")
            lines.append("3|1|門|視線|門扉|向く")
            expected_gaze = [[1, *first], [3, *resumed]]
        if variant == "fulfilled":
            lines.append("3|1|門|動作|門扉|開く")
        elif variant == "broken":
            lines.append("3|1|門|動作|門扉|取り外す")

        result = self.execute(s=1, lines=lines, complete=variant != "partial")
        observation = result["observation"]
        expected_state = {
            "fulfilled": "fulfilled", "broken": "broken", "continuous": "delayed"
        }.get(variant, "unconfirmed")
        expected_update = "held" if expected_state == "unconfirmed" else "identified"
        self.assertEqual(observation["gaze"], expected_gaze)
        self.assertEqual(observation["arrived"], [4] if variant == "fulfilled" else [])
        self.assertEqual(observation["removal"], [4] if variant == "broken" else [])
        self.assertIs(observation["nonarrival"], variant not in ("partial", "fulfilled"))
        self.assertEqual(
            (observation["attention"], observation["after"], result["judgments"]["update"]),
            (variant == "continuous", expected_state, expected_update),
        )
        if variant in ("fulfilled", "broken"):
            following = self.execute(s=2, beat=2, lines=[], complete=False)
            self.assertEqual(following["explicit"], expected_state)
            self.assertEqual(following["stages"], [])
        if variant in ("tamper_delay", "tamper_attention"):
            field, value = ("after", "delayed") if variant == "tamper_delay" else ("attention", True)
            self.changed(1, lambda saved: saved["result"]["observation"].update({field: value}))

    def Chain(self,v):
        self.C2("delay_arrive")
        clone=self.base/"authority-copy"
        shutil.copytree(self.authority,clone)
        mid=clone/"main"/"1"/"terminal.json"
        if v=="missing":
            mid.unlink()
        elif v=="fabricated":
            t=parse(mid.read_bytes())
            t["state"]["state"]="fulfilled"
            mid.write_bytes(encoded(t))
        elif v=="transplant":
            self.baseline("other")
            self.execute("other",1,[],False)
            shutil.copyfile(self.authority/"other"/"1"/"terminal.json",mid)
        else:
            shutil.copyfile(clone/"main"/"2"/"terminal.json",mid)
        self.verify(s=2,authority=clone,expected="UNCONFIRMED" if v=="missing" else "VIOLATION")


def install_cases():
    def method(group,variant):
        def check(self):
            getattr(self,group)(variant)
        return check
    for group,variants in CASES.items():
        for variant in variants.split():
            setattr(PredictiveTests,"test_"+group+"_"+variant,method(group,variant))


install_cases()
