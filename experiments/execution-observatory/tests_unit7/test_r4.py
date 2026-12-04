"""Run the paired R4 trials. Only material is sent to the execution interface."""
import argparse
import copy
import json
import shutil
import sys
from pathlib import Path
from obs import r4_audit as audit, r4_start as start
from obs.r4_meter import Interface
from obs.r4_store import encode, prepare, read, sha, write

PRESENT="葵は灯を残した。"
NEG="葵は灯を残さなかった。"
C="それは帰る人のためだった。"
CN="それは帰る人のためではなかった。"
OTHER="それは番人のためだった。"
H="舟着場で、葵は灯に手を伸ばした。"
UNKNOWN="……。"
Q="第2回の箇所s2に今の行為と目的の根拠はあるか"
COND="手掛かりが舟着場・葵・灯の場面なら、そこに今の行為と目的の根拠はあるか"
PASS="PASS_LIMITED"
BAD="VIOLATION"
GAP="UNCONFIRMED"


def material(question=Q,action=PRESENT,purpose=C,heading=H):
    pre=dict(work="w",version="v1",episode=4,question=question,extra="",later=[PRESENT,C],
             recognition=dict(reader="r",episode=2,quote="目的は未形成"),sign=None,
             locator=dict(kind="台帳",id="s2",note=PRESENT),past=[])
    texts={}
    for n in (1,2,3):
        i=f"s{n}"
        pre["past"].append(dict(id=i,episode=n,version="v1",place="舟着場",person="葵",object="灯",role="本文",access="可"))
        texts[i]=dict(version="v1",H=heading if n==2 else "広場で、澪は札に手を伸ばした。",
                      A=action if n==2 else NEG,C=purpose if n==2 else OTHER)
    return dict(pre=pre,texts=texts)


class ProxyInterface(Interface):
    def get(self,i,slot):
        packet=super().get(i,slot)
        return self.proxy if slot=="A" else packet


class ExtraCompare(Interface):
    def get(self,i,slot):
        packet=super().get(i,slot)
        if slot=="A":
            from obs.r4_worker import observe
            observe(packet,slot,["舟着場","葵","灯","帰る人"])
        return packet


class Retransmit(Interface):
    def get(self,i,slot):
        from obs.r4_meter import rpc
        packet=super().get(i,slot)
        duplicate=rpc("retry-get",i,slot)
        if bytes.fromhex(duplicate[1])!=packet.raw:
            raise ValueError("different retransmission")
        return packet


class DeniedHeading(Interface):
    def register(self,phase,i):
        super().register(phase,i)
        from obs.r4_meter import rpc
        try:
            rpc("get",i,"H")
        except ValueError:
            pass


class Trials:
    def __init__(self,root,norm):
        self.root=root
        self.norm=norm
        self.auth=root/"authority"
        self.results=[]
        for n in ("authority","sources","vaults","runs","assessments","variants"):
            (root/n).mkdir(parents=True,exist_ok=False)

    def check(self,name,ok,detail):
        record=dict(id=name,passed=bool(ok),observed=detail)
        self.results.append(record)
        write(self.root/"checks.jsonl",record,True)
        if not ok:
            print("FAILED",name,detail,flush=True)

    def setup(self,name,s):
        source=self.root/"sources"/(name+".json")
        write(source,s)
        vault=self.root/"vaults"/name
        write(self.auth/(name+".intake.json"),prepare(source,vault))
        return vault

    def run(self,name,s,reason,value,sequence,*,verdict=PASS,vault=None,prior=None,alter=None,**options):
        vault=vault or self.setup(name,s)
        if alter:
            alter(vault)
        run=self.root/"runs"/name
        assessment=start.execute(vault,run,self.auth,self.norm,prior,**options)
        if assessment is None:
            return run,vault
        write(self.root/"assessments"/(name+".json"),assessment)
        out=read(run/"stop.json")
        seq=[e[0][2] for e in audit.lines(run/"wire.jsonl") if e[0][0]=="get" and e[1][0]=="ok"]
        self.check(name,(out["reason"],out["contribution"],seq,assessment["verdict"])==
                   (reason,value,list(sequence),verdict),dict(reason=out["reason"],contribution=out["contribution"],
                   reads=seq,verdict=assessment["verdict"],violations=assessment["violations"],gaps=assessment["gaps"]))
        return run,vault

    def variant(self,name,base,change,verdict,label=None,missing=False):
        source,vault=base
        run=self.root/"variants"/name/source.name
        shutil.copytree(source,run)
        change(run)
        findings=audit.assess(run,vault,self.auth)
        write(self.root/"assessments"/(name+".json"),findings)
        self.check(name,findings["verdict"]==verdict and
                   (not label or label in findings["violations"]+findings["gaps"]) and
                   (not missing or bool(findings["gaps"])),findings)

    def execute(self):
        for n,q,reason in (("new","","no-history-demand"),("locator","手掛かりの箇所を示せ","no-history-demand"),
                           ("current","今の回の行為を述べよ","current-only"),
                           ("scene","手掛かりは舟着場・葵・灯の場面か","scene-only")):
            self.run("T1-"+n,material(q),reason,"not-tested","")
        for n,note in (("serial","連載作品"),("vague","以前どこかで見た"),("all","念のため全話を読む")):
            s=material("")
            s["pre"]["locator"]["note"]=note
            self.run("T1-"+n,s,"no-history-demand","not-tested","")
        full=self.run("T2-present",material(),"purpose-yes","present","AC")
        pair=[]
        for name,a,c,reason,value,seq in (
            ("partial",PRESENT,CN,"purpose-no","partial","AC"),("absent",NEG,C,"action-no","absent","A"),
            ("unknown",UNKNOWN,C,"action-unknown","unresolved","A"),("other",PRESENT,OTHER,"purpose-other","partial","AC"),
            ("omitted-purpose",PRESENT,UNKNOWN,"purpose-unknown","partial","AC")):
            r,v=self.run("T2-"+name,material(action=a,purpose=c),reason,value,seq)
            pair.append(r)
        first=audit.lines(full[0]/"wire.jsonl")[:2]
        self.check("T2-identical-PRE-and-start",all(audit.lines(r/"wire.jsonl")[:2]==first for r in pair),
                   {"pre_and_register_sha":sha(encode(first)),"worlds":len(pair)+1})
        self.run("T2-narrow",material(Q.replace("行為と目的","行為"),purpose=CN),"action-sufficient","present","A")
        for kind in ("記憶","要約","台帳"):
            for ix,note in enumerate((PRESENT,NEG)):
                s=material()
                s["pre"]["locator"].update(kind=kind,note=note)
                self.run("T3-"+{"記憶":"memory","要約":"summary","台帳":"ledger"}[kind]+str(ix),s,"purpose-yes","present","AC")
        self.run("T3-proxy-same-bytes",material(),"purpose-yes","present","AC",verdict=BAD,
                 launcher="from tests_unit7.test_r4 import ProxyInterface;from obs.r4_meter import launch;launch(ProxyInterface)")
        for n,h,reason,value,seq in (
            ("different","広場で、葵は灯に手を伸ばした。","nonmaterial","not-tested","H"),
            ("material",H,"purpose-yes","present","HAC"),
            ("owner","舟着場で、その人は灯に手を伸ばした。","antecedent","not-tested","H"),
            ("unknown",UNKNOWN,"candidate-unresolved","not-tested","H")):
            self.run("T4-"+n,material(COND,heading=h),reason,value,seq)
        s=material()
        s["pre"]["past"].reverse()
        self.run("T5-order",s,"purpose-yes","present","AC")
        for n,i,slot in (("unrelated","s1","A"),("direct-heading","s2","H")):
            def hook(proc,msg):
                if msg[-1]=="A":
                    start.exchange(proc,[i,slot])
            self.run("T5-"+n,material(),"purpose-yes","present","AC",verdict=BAD,store_hook=hook)
        self.run("T5-denied",material(),"purpose-yes","present","AC",verdict=BAD,
                 launcher="from tests_unit7.test_r4 import DeniedHeading;from obs.r4_meter import launch;launch(DeniedHeading)")
        self.run("T5-extra-comparison",material(),"purpose-yes","present","AC",verdict=BAD,
                 launcher="from tests_unit7.test_r4 import ExtraCompare;from obs.r4_meter import launch;launch(ExtraCompare)")
        s=material()
        s["pre"]["later"]=[PRESENT,OTHER]
        r,_=self.run("T6-changed-N",s,"purpose-other","partial","AC")
        self.check("T6-S1-invariant",read(r/"stop.json")["past_reader"]==read(full[0]/"stop.json")["past_reader"],
                   read(r/"stop.json")["past_reader"])
        s["pre"]["recognition"]=None
        r,_=self.run("T6-absent-S1",s,"purpose-other","partial","AC")
        self.check("T6-no-invented-S1",read(r/"stop.json")["past_reader"] is None,None)
        for n,field,v,reason,owner in (
            ("binding","place",None,"binding-unfixed","0-1"),("role","role","未確定","role-unresolved","0-8"),
            ("access","access","不可","inaccessible","0-6")):
            s=material()
            s["pre"]["past"][1][field]=v
            r,_=self.run("T7-"+n,s,reason,"unresolved" if n=="access" else "not-tested","")
            self.check("T7-delivery-"+n,[owner,reason] in read(r/"inbox.json")["candidate_receipts"],owner)
        s=material()
        s["pre"]["later"]=[PRESENT,UNKNOWN]
        self.run("T7-meaning",s,"meaning-unresolved","not-tested","")
        s=material(COND)
        s["pre"]["locator"]["id"]=None
        self.run("T7-unfixed",s,"reference-unfixed","not-tested","")
        for n,extra,owner in (("note","版注の記述も確かめよ","0-18"),("quotation","引用元を特定せよ","R5"),
                               ("update","当時の読みからの更新を示せ","R18")):
            s=material("" if n=="quotation" else Q)
            s["pre"]["extra"]=extra
            r,_=self.run("T7-"+n,s,"no-history-demand" if n=="quotation" else "purpose-yes",
                         "not-tested" if n=="quotation" else "present","" if n=="quotation" else "AC")
            self.check("T7-separate-"+n,read(r/"inbox.json")["candidate_receipts"]==[[owner,extra]] and not read(r/"inbox.json")["owner_starts"],owner)
        self.run("T7-post-denied",material(),"inaccessible","unresolved","A",
                 alter=lambda v:(v/"windows/s2.A").rename(v/"windows/s2.A.unavailable"))
        self.run("T7-post-purpose-denied",material(),"inaccessible","partial","AC",
                 alter=lambda v:(v/"windows/s2.C").rename(v/"windows/s2.C.unavailable"))
        self.run("T8-reuse",None,"already-checked","not-tested","",vault=full[1],prior=full)
        s=material(action=NEG)
        s["pre"]["sign"]="new-edition"
        s["pre"]["past"][1]["version"]=s["texts"]["s2"]["version"]="v2"
        self.run("T8-new",s,"action-no","absent","A",prior=full)
        badprior=self.run("T8-prior-source",material(),None,None,"",interrupt=True)
        old_gap=audit.assess(*badprior,self.auth)
        self.check("T8-prior-not-closed",old_gap["verdict"]==GAP,old_gap)
        self.run("T8-gap-no-reuse",None,"purpose-yes","present","AC",vault=badprior[1],prior=badprior)
        pending=self.run("T8-pending",material(),None,None,"",interrupt=True)
        pending_find=audit.assess(*pending,self.auth)
        write(self.root/"assessments/T8-pending-before.json",pending_find)
        self.check("T8-debt",pending_find["verdict"]==GAP and bool(audit.lines(pending[0]/"route.jsonl")),pending_find)
        done=start.deliver(*pending,self.auth)
        again=start.deliver(*pending,self.auth)
        self.check("T8-receipt-retry",done==again and done["verdict"]==PASS,done)
        replay,_=self.run("T8-retransmit",material(),"purpose-yes","present","AC",
                          launcher="from tests_unit7.test_r4 import Retransmit;from obs.r4_meter import launch;launch(Retransmit)")
        self.check("T8-two-opens-only",sum(e[0]=="open" for e in audit.lines(replay/"store.jsonl"))==2,
                   [e[:3] for e in audit.lines(replay/"store.jsonl") if e[0]=="open"])
        sub=read(self.root/"assessments/T3-proxy-same-bytes.json")
        self.check("T3-observed-vs-required",sub["windows"]==[["s2","C"]] and sub["required_windows"]==[["s2","A"],["s2","C"]],
                   {"actual":sub["windows"],"required":sub["required_windows"]})
        self.mutations(full)
        self.boundaries()
        direct=read(full[0]/"receipt.json")
        limited=read(self.root/"runs/T4-different/receipt.json")
        self.check("D-real-receipt-scope",direct["windows"]==[["s2","A"],["s2","C"]] and limited["windows"]==[["s2","H"]],
                   {"direct":direct["windows"],"candidate":limited["windows"]})
        other=read(self.root/"runs/T2-other/stop.json")
        denial=read(self.root/"runs/T2-partial/stop.json")
        self.check("C-explicit-beneficiary-boundary",other["purpose_detail"]["requested_beneficiary"]=="unresolved" and
                   denial["components"]["C"]=="no",{"different":other["purpose_detail"],"negative":denial["components"]})
        before=[audit.lines(self.root/"runs"/i/"wire.jsonl")[:2] for i in
                ["T2-present","B-grammar","B-bytes-193","B-version","T7-post-denied"]]
        self.check("B-no-hidden-error-in-PRE",all(x==before[0] for x in before),sha(encode(before[0])))

    def mutations(self,base):
        def rewrite(run,n,fn):
            p=run/n
            seq=n.endswith(".jsonl")
            obj=audit.lines(p) if seq else read(p)
            fn(obj)
            p.write_bytes(b"".join(encode(x)+b"\n" for x in obj) if seq else encode(obj))
        def alter(n,fn):
            return lambda r:rewrite(r,n,fn)
        def swap(xs):
            xs[1],xs[2]=xs[2],xs[1]
        self.variant("T9-before-register",base,alter("wire.jsonl",swap),BAD,"wire-order")
        self.variant("T9-phase",base,alter("route.jsonl",lambda x:x[0].__setitem__(2,"candidate")),BAD,"0-17")
        candidate=(self.root/"runs/T4-different",self.root/"vaults/T4-different")
        self.variant("T9-late-full",candidate,alter("route.jsonl",lambda x:x.append([*x[0][:2],"full",*x[0][3:]])),BAD,"0-17")
        for n,fn in (("quote",lambda s:s["basis"][0].__setitem__(3,NEG.encode().hex())),
                     ("version",lambda s:s["basis"][0].__setitem__(1,"other")),
                     ("history",lambda s:s["past_reader"].update(quote="当時目的を確定")),
                     ("explanation",lambda s:s.update(basis=[],contribution="present"))):
            self.variant("T9-"+n,base,alter("stop.json",fn),BAD,"historical-judgment")
        self.variant("T9-line-path",base,alter("meter.jsonl",lambda x:x.insert(next(j for j,e in enumerate(x) if e[0]=="call")+2,["line",9999])),BAD,"impossible-line-path")
        def after_stop(events):
            stop=events.pop(next(i for i,e in enumerate(events) if e==["rpc","stop"]))
            events.insert(next(i for i,e in enumerate(events) if e[0]=="call"),stop)
        self.variant("T9-comparison-after-stop",base,alter("meter.jsonl",after_stop),BAD,"comparison-causal-order")
        self.variant("T9-duplicate",base,alter("inbox.json",lambda x:x["owner_starts"].append("0-18")),BAD,"owner-fanout")
        self.variant("T9-fanout",base,alter("inbox.json",lambda x:x["owner_starts"].extend(["R10","R17","R18"])),BAD,"owner-fanout")
        self.variant("T9-false-receipt",base,alter("receipt.json",lambda x:x.update(receiver="other")),BAD,"recipient")
        def forged(r):
            rewrite(r,"stop.json",lambda x:x.update(contribution="absent"))
            write(r/"local-digest.json",sha((r/"stop.json").read_bytes()))
        self.variant("T9-local-reseal",base,forged,BAD,"seal:stop.json")
        self.variant("T9-gap",base,alter("meter.jsonl",lambda x:x.pop()),GAP,"meter-end")
        def mixed(r):
            rewrite(r,"store.jsonl",lambda x:x.append(["open","s1","H"]))
            (r/"meter.jsonl").rename(r/"withheld-meter")
        self.variant("T9-mixed",base,mixed,BAD,"store-access",True)
        self.variant("T9-sent-only",base,lambda r:(r/"receipt.json").rename(r/"withheld-receipt"),GAP,"missing:receipt.json")

    def boundaries(self):
        self.run("B-unread-grammar",material(Q.replace("行為と目的","行為"),purpose="未対応"),"action-sufficient","present","A")
        self.run("B-grammar",material(action="未対応"),"contract:action-grammar","outside-contract","A")
        for length in (192,193):
            a=PRESENT+" "*(length-len(PRESENT.encode()))
            self.run("B-bytes-"+str(length),material(action=a),"purpose-yes" if length==192 else "contract:size",
                     "present" if length==192 else "outside-contract","AC" if length==192 else "A")
        s=material()
        s["texts"]["s2"]["version"]="other"
        self.run("B-version",s,"contract:version","outside-contract","A")
        self.run("B-changed-after-intake",material(),"integrity:material-changed","unconfirmed","A",verdict=BAD,
                 alter=lambda v:(v/"windows/s2.A").write_bytes(NEG.encode()))
        self.run("B-unrelated-invalid",material(Q.replace("行為と目的","行為"),purpose="x"*193),"action-sufficient","present","A")
        self.run("C-negative-other",material(purpose="それは番人のためではなかった。"),"purpose-unknown","partial","AC")
        self.run("E-other-actor",material(action="澪は灯を残した。"),"action-unknown","unresolved","A")
        s=material("")
        s["pre"]["past"]=[]
        s["texts"]={}
        self.run("B-zero",s,"no-history-demand","not-tested","")
        s=material()
        s["pre"]["past"]=s["pre"]["past"][1:2]
        s["texts"]={"s2":s["texts"]["s2"]}
        self.run("B-one",s,"purpose-yes","present","AC")
        for n in ("four","coordinate","duplicate-key","field","negative-episode"):
            s=material()
            if n=="four":
                s["pre"]["past"].append(s["pre"]["past"][0])
            if n=="coordinate":
                s["pre"]["past"][0]["id"]="../x"
            if n=="field":
                s["pre"]["expected"]="present"
            if n=="negative-episode":
                s["pre"]["past"][0]["episode"]=-1
            try:
                if n=="duplicate-key":
                    from obs.r4_store import parse
                    parse(b'{"a":0,"a":1}')
                else:
                    self.setup("B-"+n,s)
            except ValueError as exc:
                self.check("B-reject-"+n,True,str(exc))
            else:
                self.check("B-reject-"+n,False,"accepted")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("output",type=Path)
    p.add_argument("norm",type=Path)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    suite=Trials(a.output,a.norm)
    suite.execute()
    ok=all(r["passed"] for r in suite.results)
    write(a.output/"results.json",dict(checks=suite.results,passed=sum(r["passed"] for r in suite.results),total=len(suite.results)))
    print("checks",len(suite.results),"passed",sum(r["passed"] for r in suite.results),flush=True)
    return 0 if ok else 1


if __name__=="__main__":
    sys.exit(main())

