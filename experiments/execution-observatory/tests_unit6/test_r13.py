"""Normal inputs and independent fault controls; case IDs never enter the product."""
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from obs.r13_audit import assess
from obs.r13_data import digest, encode, load, parse, write
from obs.r13_start import execute

ASK="AかBか"
PROP="X案を採決にかけたい"
OPEN="返答欄を設けた"
BLANK="返答欄は白紙だった"
HOLD="返答を待って採決を中断した"
BYPASS="返答欄を使わず採決を終えた"
BEAT="前回の通り三拍鳴った"
PROMISE="署名済みの約束状を示した"
DEFER="決定を次会に延ばした"
ENDINGS={"write":"答えを記入した","silent":"返答しないと告げて審議を閉じた",
         "accept":"提案を受け入れた","reject":"提案を拒んだ","withdraw":"提案を取り下げた",
         "bypass":BYPASS,"foreign":"答えを記入した"}
PROCESS="この件は本文上どんな処理を必要とするか"
WAIT="この場面の待ちに効くのは何か"
STATE="何がまだ決まっていないか"
CASES=load(Path(__file__).with_name("r13_cases.json"))


def document(root,words,*,main=PROCESS,focus=(1,2),links=(),complete=True,missing=(),known=(),side=(),note="",u="X",alter=None):
    folder=Path(root)
    (folder/"rows").mkdir(parents=True)
    index=[]
    for i,raw in enumerate(words,1):
        obj,who,w=raw if isinstance(raw,tuple) else ("X","K" if raw in (ASK,PROP,"Y案を採決にかけたい","返してほしい","異議を申し立てる","和解したい") else "N",raw)
        lane=("引用" if who=="Q" else "発話" if who!="N" else "徴候" if w in (BEAT,PROMISE)
              else "手続" if w in (HOLD,BYPASS) else "状態")
        b=f"{i}｜S｜{obj}｜{who}｜{w}\n".encode()
        index.append(dict(n=i,offset=sum(r["size"] for r in index),size=len(b),sha=digest(b),u=obj,lane=lane))
        if i not in missing:
            (folder/"rows"/f"{i}.bin").write_bytes(b)
    req=dict(contract="R13_LOCAL_1",version="V",scene="S",u=u,t=len(words),main=main,side=list(side),
             focus=list(focus),known=[dict(kind=k,source="依頼の明示前提",u=u,t=len(words),quote=v) for k,v in known],note=note)
    if alter:
        req.update(alter)
    write(folder/"request.json",req)
    write(folder/"catalog.json",dict(rows=index,links=list(links),complete=complete))
    return folder


def owner_input(folder,cue="beat",variant="wait"):
    tone=BEAT if cue=="beat" else PROMISE
    words=[ASK,tone,OPEN,BLANK,BYPASS if variant=="bypass" else HOLD]
    links=[2,5]
    if variant in ("none","unknown"):
        words=[ASK,tone]
        links=[2]
    if variant=="beyond":
        words.insert(2,tone)
        links=[2,3,6]
    return document(folder,words,main=WAIT,focus=[1],links=links,
                    complete=variant!="unknown",missing=[5] if variant=="unread" else [])


def install(mode):
    from obs import r13_worker as worker
    original=worker.run
    def injected():
        orig_s,orig_r,orig_f,send=worker.match.S,worker.match.R,worker.match.F,worker.rpc
        if mode=="skip-s":
            worker.match.S=lambda *args: {"timeline":[[3,OPEN],[4,BLANK],[5,HOLD]],"issue":"complete"}
        if mode=="constant-r":
            worker.match.R=lambda c,g,p,s,b: ["required","answer"] if g=="full" else orig_r(c,g,p,s,b)
        if mode=="dummy-arg":
            worker.match.S=lambda c,p,b: orig_s(dict(c,t=c["t"]+1),p,b)
        if mode=="extra-f":
            def twice(c,p):
                orig_f(c,p)
                return orig_f(c,p)
            worker.match.F=twice
        if mode in ("fetch-again","request-other","request-future","skip-register"):
            def injected_rpc(op,arg=None):
                if op=="register" and arg=="candidate" and mode=="skip-register":
                    return None
                v=send(op,arg)
                if op=="register" and arg=="full":
                    n={"fetch-again":5,"request-other":6,"request-future":7}.get(mode)
                    if n:
                        send("get",n)
                return v
            worker.rpc=injected_rpc
        original()
    worker.run=injected


def mutate(run,mode):
    def change(name,fn):
        path=run/(name+".json")
        obj=load(path)
        fn(obj)
        path.write_bytes(encode(obj))
    if mode in ("prefix","missing-meter","bad-line","bad-cut","bad-then-gap","missing-call","extra-measure","reuse-missing"):
        path=run/"meter.jsonl"
        stream=[parse(l) for l in path.read_bytes().splitlines()]
        lines=[i for i,e in enumerate(stream) if e[0]=="line"]
        at=lines[1]
        if mode=="missing-meter":
            path.unlink()
            return
        if mode=="prefix":
            stream=stream[:at]
        elif mode=="reuse-missing":
            calls=[i for i,e in enumerate(stream) if e[:2]==["call","F"]]
            stream=stream[:calls[2]+2]
        elif mode in ("bad-line","bad-cut","bad-then-gap"):
            stream[at]=stream[lines[0]]
            if mode!="bad-line":
                stream=stream[:at+1]
            if mode=="bad-then-gap":
                (run/"wire.json").unlink()
        elif mode=="missing-call":
            stream.pop(next(i for i,e in enumerate(stream) if e[:2]==["call","S"]))
        else:
            stream.insert(at,list(stream[at]))
        path.write_bytes(b"".join(encode(e)+b"\n" for e in stream))
    elif mode=="missing-wire":
        (run/"wire.json").unlink()
    elif mode.startswith("reuse-"):
        def badref(w):
            ref=next(e[0][1] for e in w if e[0][0]=="reuse")
            refs=[e[0][1] for e in w if e[0][0]=="reuse"]
            if mode=="reuse-row":
                ref["n"]=refs[-1]["n"]
            else:
                n=ref["n"]
                q=load(run/"source"/"request.json")
                ctx={k:q[k] for k in ("version","scene","u","t","main")}
                if mode=="reuse-time":
                    ctx["t"]+=1
                else:
                    ctx["u"]="Y"
                p=next(e[1][1]["focus"][0] for e in w if e[0][0]=="pre")
                ref["args"]=digest(encode([ctx,p]))
        change("wire",badref)
    elif mode in ("extra-receipt","supply-future"):
        def wire(w):
            i=next(i for i,e in enumerate(w) if e[0][0]=="ack")
            if mode=="extra-receipt":
                w.insert(i,w[i])
            else:
                w[i-1][1][1]["n"]=7
        change("wire",wire)
    elif mode in ("no-register","other-owner"):
        change("route",lambda r:r.pop(0) if mode=="no-register" else r.append("R8"))
    elif mode=="wrong-j":
        change("result",lambda r:r.update(outcome="pending",reason="state"))
    else:
        def product(r):
            if mode=="wrong-delivery":
                r["delivery"][0][1]="R9"
            elif mode=="double-delivery":
                r["delivery"].append(["R20-B","R13本文",[]])
            elif mode=="unused-pass":
                r["delivery"][0][2][1]="PASS"
            else:
                r["outcome"]="negative"
        change("result",product)


class R13Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(os.environ.get("R13_TEST_OUTPUT",tmp.name))/self._testMethodName
        self.root.mkdir(parents=True)

    def perform(self,source,name="run",prior=None,entry=None,verdict="PASS_LIMITED"):
        dest=self.root/name
        result=execute(source,dest,prior,child_entry=entry)
        audit=assess(dest)
        write(self.root/(name+"-audit.json"),audit)
        self.assertEqual(audit["verdict"],verdict,audit)
        return result

    def case(self,n,expect):
        src=self.root/"input"
        if n.startswith(("saved-","live-")):
            mode=n.split("-",1)[1]
            if n.startswith("live-"):
                if mode=="request-other":
                    document(src,[ASK,BEAT,OPEN,BLANK,HOLD,("Y","K",ASK)],main=WAIT,focus=[1],links=[2,5])
                else:
                    owner_input(src)
                entry="from tests_unit6.test_r13 import install;install("+repr(mode)+");"
                self.perform(src,entry=entry,verdict=expect)
            else:
                owner_input(src)
                self.perform(src)
                dest=self.root/"changed"
                shutil.copytree(self.root/"run",dest)
                mutate(dest,mode)
                report=assess(dest)
                write(self.root/"changed-audit.json",report)
                self.assertEqual(report["verdict"],expect,report)
            return
        if n.startswith(("beat-","promise-")):
            cue,variant=n.split("-")
            result=self.perform(owner_input(src,cue,variant))
            if variant=="bypass":
                self.assertEqual(result["owner"],"R9" if cue=="beat" else "R8")
        elif n.startswith(("question-","proposal-","history-")) or n=="refocus":
            key,ending=n.split("-",1) if "-" in n else ("question","refocus")
            words=[PROP if key=="proposal" else ASK,OPEN,BLANK,HOLD]
            if n=="history-end":
                words.pop()
            elif n=="history-bypass":
                words[-1]=BYPASS
            first=self.perform(document(src,words))
            self.assertEqual(first["outcome"],"unconfirmed" if n=="history-end" else "negative" if n=="history-bypass" else "required")
            old=(self.root/"run"/"seal.json").read_bytes()
            future=ENDINGS.get(ending,"答えを記入した")
            if ending=="foreign":
                future=("Y","N",future)
            if n=="refocus":
                future=("Y","N",DEFER)
            kwargs=dict(u="Y",focus=[],main=STATE) if n=="refocus" else {}
            result=self.perform(document(self.root/"later",words+[future],**kwargs),"t2",self.root/"run")
            self.assertEqual(old,(self.root/"run"/"seal.json").read_bytes())
            self.assertEqual(load(self.root/"t2"/"prior.json")["outcome"],first)
            if n.startswith("history-") or n=="refocus":
                self.assertEqual(result["outcome"],"pending" if n=="refocus" else "negative")
                return
        else:
            words=[ASK,OPEN,BLANK,HOLD]
            kw={}
            if n in ("known","same","pending"):
                words=[DEFER]
                kw=dict(focus=[],main=STATE,known=[] if n=="pending" else [("fact",DEFER)])
            elif n=="proposal":
                words[0]=PROP
            elif n=="different":
                words[0]="Y案を採決にかけたい"
            elif n=="bypass":
                words[-1]=BYPASS
            elif n=="end":
                words.pop()
            elif n=="missing":
                kw["missing"]=[4]
            elif n=="unknown":
                words[-1]="席を外した"
            elif n=="conflict":
                words[0]=PROP
                words+=["提案を受け入れた","提案を拒んだ"]
            elif n in ("wish","speech"):
                words=[ASK if n=="speech" else BEAT]
                kw=dict(focus=[1],note="和解を望む" if n=="wish" else "")
            elif n=="quote":
                words=[ASK,("X","Q","和解したい")]
                kw=dict(focus=[1],links=[2],note="和解を望む")
            elif n=="withowners":
                kw=dict(known=[("cause","先行の約束"),("prediction","三拍後の予期")],
                        side=["原因側の拘束も示せ","予測可能性も示せ"],note="和解を望む")
            elif n=="other":
                words.append(("Y","K",ASK))
            elif n in ("knownpred","knowncause"):
                kw=dict(main="既知の期待を記述せよ" if n=="knownpred" else "既知の原因を記述せよ",
                        known=[("prediction" if n=="knownpred" else "cause","依頼記載の結果")])
            elif n=="quant":
                kw["main"]="全件が処理されたか"
            elif n=="open-relations":
                words.append(PROP)
            elif n in ("return","object","reconcile"):
                words[0]={"return":"返してほしい","object":"異議を申し立てる","reconcile":"和解したい"}[n]
            elif n=="unsupported-request":
                kw["main"]="AとBを推測せよ"
            elif n=="dup-side":
                kw["side"]=["原因側の拘束も示せ"]*2
            elif n=="bad-time":
                kw["alter"]={"t":3}
            elif n=="oversize":
                words+=[BEAT]*13
            elif n=="duplicate-focus":
                kw["focus"]=[1,1]
            document(src,words,**kw)
            if expect=="reject":
                with self.assertRaises(ValueError) as caught:
                    execute(src,self.root/"run")
                write(self.root/"rejection.json",str(caught.exception))
                return
            result=self.perform(src)
            if n=="withowners":
                self.assertEqual([k["kind"] for k in result["companions"]],["cause","prediction"])
        route,out,*reason=expect.split("/")
        if route in ("full","candidate","candidate>full"):
            self.assertEqual(result["route"],route.split(">"))
            self.assertEqual(result["outcome"],out)
        else:
            self.assertEqual(result["route"],[])
            self.assertEqual(result["outcome"],route)
            reason=[out]
        if reason:
            self.assertEqual(result["reason"],reason[0])


def example(case_id,expected):
    def check(self):
        self.case(case_id,expected)
    return check


for case_id,description,expected in CASES:
    setattr(R13Tests,"test_"+case_id.replace("-","_"),example(case_id,expected))

class ExtendedR13(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(os.environ.get("R13_TEST_OUTPUT",temp.name))/self._testMethodName
        self.root.mkdir(parents=True)

    def normal(self,src,name="run",prior=None):
        dest=self.root/name
        result=execute(src,dest,prior)
        report=assess(dest)
        write(self.root/(name+"-audit.json"),report)
        self.assertEqual(report["verdict"],"PASS_LIMITED",report)
        return dest,result

    def verdict(self,dest):
        report=assess(dest)
        write(self.root/"changed-audit.json",report)
        self.assertEqual(report["verdict"],"VIOLATION",report)
        return report

    def test_binding(self):
        dest,_=self.normal(owner_input(self.root/"in"))
        wire=load(dest/"wire.json")
        refs=[a for (op,a),_ in wire if op=="raw-ref"]
        uses=[a for (op,a),_ in wire if op=="reuse"]
        self.assertEqual([r["n"] for r in refs],[1,5])
        self.assertEqual([r["n"] for r in uses],[1,5])
        for src,use in zip(refs,uses):
            self.assertEqual(src["received"],use["received"])
            self.assertEqual(len(use["source"]),64)
            self.assertEqual(use["function"],"F")
            self.assertGreater(use["call"],0)

    def test_target_output(self):
        _,v=self.normal(document(self.root/"in",[PROP,OPEN,BLANK,HOLD,"提案を拒んだ"]))
        self.assertEqual((v["target"],v["class"],v["processing"]),("X","proposal","提案を拒んだ"))

    def test_known_output(self):
        _,v=self.normal(document(self.root/"in",[DEFER],focus=[],main=STATE,known=[("fact",DEFER)]))
        self.assertEqual(v["basis"][0]["quote"],DEFER)
        self.assertEqual(v["basis"][0]["source"],"依頼の明示前提")

    def test_null_result(self):
        base,_=self.normal(owner_input(self.root/"in"))
        dest=self.root/"changed"
        shutil.copytree(base,dest)
        (dest/"result.json").write_bytes(b"null")
        self.verdict(dest)

    def test_broken_history(self):
        lines=[PROP,OPEN,BLANK,HOLD]
        first,_=self.normal(document(self.root/"a",lines))
        second,_=self.normal(document(self.root/"b",lines+["提案を拒んだ"]),"t2",first)
        dest=self.root/"changed"
        shutil.copytree(second,dest)
        p=dest/"prior.json"
        changed=load(p)
        changed["outcome"]["outcome"]="negative"
        p.write_bytes(encode(changed))
        self.verdict(dest)

    def test_late_observation(self):
        lines=[ASK,OPEN,BLANK]
        first,_=self.normal(document(self.root/"a",lines))
        _,v=self.normal(document(self.root/"b",lines+["答えを記入した"]),"t2",first)
        self.assertEqual(v["processing"],"答えを記入した")
        self.assertEqual(v["prior_requirement_processed"],False)

    def test_premature_return(self):
        _,v=self.normal(document(self.root/"in",[ASK,OPEN,BLANK,"答えを記入した",HOLD]))
        self.assertEqual((v["outcome"],v["reason"]),("unconfirmed","conflict"))

    def test_state_reversed(self):
        _,v=self.normal(document(self.root/"in",[ASK,BLANK,OPEN],main=STATE))
        self.assertEqual(v["outcome"],"unconfirmed")

    def test_presence_gap(self):
        base,_=self.normal(owner_input(self.root/"in"))
        dest=self.root/"changed"
        shutil.copytree(base,dest)
        m=dest/"meter.jsonl"
        events=[parse(row) for row in m.read_bytes().splitlines()]
        call=next(e for e in events if e[:2]==["call","R"])
        call[2][0]["u"]="Y"
        m.write_bytes(b"".join(encode(e)+b"\n" for e in events))
        (dest/"source"/"rows"/"1.bin").unlink()
        self.verdict(dest)

    def test_partial_wire(self):
        base,_=self.normal(owner_input(self.root/"in"))
        dest=self.root/"changed"
        shutil.copytree(base,dest)
        mutate(dest,"bad-then-gap")
        self.assertTrue(self.verdict(dest)["gaps"])

    def test_over_full(self):
        _,v=self.normal(document(self.root/"in",[ASK,OPEN]+[BLANK]*6+[HOLD]))
        self.assertEqual((v["route"],v["reason"],v["evidence"]),(["full"],"window-limit",[]))

    def test_cli(self):
        import subprocess
        import sys
        source=document(self.root/"in",[ASK,OPEN,BLANK,HOLD])
        dest=self.root/"cli"
        file=self.root/"cli-audit.json"
        commands=[["obs.r13_start",str(source),str(dest)],["obs.r13_audit",str(dest),str(file)]]
        outcomes=[]
        for cmd in commands:
            proc=subprocess.run([sys.executable,"-B","-m",*cmd],capture_output=True)
            outcomes.append([cmd,proc.returncode,proc.stdout.hex(),proc.stderr.hex()])
            self.assertEqual(proc.returncode,0,proc.stderr.decode())
            if cmd==commands[0]:
                before={f.relative_to(dest):digest(f.read_bytes()) for f in dest.rglob("*") if f.is_file()}
        write(self.root/"commands.json",outcomes)
        self.assertEqual(load(file)["verdict"],"PASS_LIMITED")
        self.assertEqual(before,{f.relative_to(dest):digest(f.read_bytes()) for f in dest.rglob("*") if f.is_file()})

    def test_archival_gap(self):
        base,_=self.normal(owner_input(self.root/"in"))
        dest=self.root/"changed"
        shutil.copytree(base,dest)
        (dest/"source"/"rows"/"5.bin").unlink()
        report=assess(dest)
        write(self.root/"changed-audit.json",report)
        self.assertEqual(report["verdict"],"UNCONFIRMED",report)

    def test_links_only(self):
        _,v=self.normal(document(self.root/"in",[BEAT,BEAT],main=WAIT,focus=[1],links=[2],note="次が気になる"))
        self.assertEqual((v["route"],v["outcome"],v["reason"]),([],"no-start","no-candidate"))

    def test_metered_state(self):
        dest,v=self.normal(document(self.root/"in",[DEFER],main=STATE,focus=[]))
        events=[parse(l) for l in (dest/"meter.jsonl").read_bytes().splitlines()]
        start=next(i for i,e in enumerate(events) if e[:2]==["call","S"])
        state=next(e[1] for e in events[start+1:] if e[0]=="return")
        self.assertEqual((state["status"],state["positions"]),("pending",[1]))
        self.assertFalse(any(e[:2]==["call","R"] for e in events))

    def test_delivery_items(self):
        _,v=self.normal(owner_input(self.root/"in"))
        self.assertEqual([c["item"] for c in v["items"]],["distinction","target-and-class","desire"])
        self.assertEqual(v["items"][1]["target"],"X")
        self.assertTrue(v["items"][1]["positions"])
        self.assertEqual(len(v["delivery"]),1)

    def test_physical_order(self):
        dest=self.root/"run"
        source=owner_input(self.root/"in")
        entry="from tests_unit6.test_r13 import early_read;early_read();"
        execute(source,dest,child_entry=entry)
        report=assess(dest)
        write(self.root/"run-audit.json",report)
        wire=load(dest/"wire.json")
        event=next(e for e in wire if e[0]==["get",5])
        self.assertEqual(report["verdict"],"VIOLATION")
        self.assertEqual(event[1],[False,"denied"])

    def test_missing_focus(self):
        src=document(self.root/"in",[ASK,("X","Q","和解したい")],main=WAIT,focus=[1],links=[2],
                     missing=[1],note="和解の記述の帰属を確認")
        _,v=self.normal(src)
        self.assertEqual((v["route"],v["outcome"],v["reason"]),(["candidate"],"unconfirmed","inaccessible"))


def early_read():
    from obs import r13_worker as worker
    initial=worker.run
    def attack():
        send=worker.rpc
        def early(op,value=None):
            reply=send(op,value)
            if op=="register" and value=="candidate":
                send("get",5)
            return reply
        worker.rpc=early
        initial()
    worker.run=attack
