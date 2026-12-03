"""Independent measurement paths for the three pinned R13 matchers only."""
from .r13_data import digest

A,B,D="返答欄を設けた","返答欄は白紙だった","決定を次会に延ばした"
H,E="返答を待って採決を中断した","返答欄を使わず採決を終えた"
I,J="前回の通り三拍鳴った","署名済みの約束状を示した"
W,Z="答えを記入した","返答しないと告げて審議を閉じた"
V={"提案を受け入れた","提案を拒んだ","提案を取り下げた"}
TERMS=V|{W,Z}
DESC=TERMS|{A,B,D,H,E,I,J}
ASK="AかBか"
SUFFIX="案を採決にかけたい"


def fields(p):
    return bytes.fromhex(p["raw"]).decode().rstrip("\n").split("｜")


class Oracle:
    def __init__(self,model):
        self.log=[]
        self.lines=model["lines"]

    def call(self,name,args):
        self.log.append(["call",name,args])

    def steps(self,names):
        for k in names.split():
            self.log.append(["line",self.lines[k]])

    def ret(self,labels,value):
        self.steps(labels)
        self.log.append(["return",value])
        return value

    def identify(self,c,p):
        self.call("F",[c,p])
        n,scene,obj,who,w=fields(p)
        self.steps("F.bytes F.parse F.scope")
        if (p["version"],scene,obj)!=(c["version"],c["scene"],c["u"]):
            return self.ret("F.outside","outside")
        self.steps("F.position")
        if int(n)!=p["n"] or int(n)>c["t"] or digest(bytes.fromhex(p["raw"]))!=p["sha"] or len(bytes.fromhex(p["raw"]))!=p["size"]:
            return self.ret("F.invalid","invalid")
        self.steps("F.quoted")
        if who=="Q":
            return self.ret("F.quote","quote")
        self.steps("F.narrator")
        if who=="N":
            return self.ret("F.description",w if w in DESC else "unknown")
        self.steps("F.ask")
        if w==ASK:
            return self.ret("F.answer","answer")
        self.steps("F.propose")
        if w.endswith(SUFFIX):
            self.steps("F.target")
            if w==obj+SUFFIX:
                return self.ret("F.proposal","proposal")
            return self.ret("F.mismatch","target-mismatch")
        return self.ret("F.other","unsupported" if w in ("異議を申し立てる","返してほしい","和解したい") else "unknown")

    def state(self,c,packets,cover):
        self.call("S",[c,packets,cover])
        self.steps("S.start S.origins S.last")
        speakers=[]
        timeline=[]
        prior=0
        for p in packets:
            n,scene,obj,actor,w=fields(p)
            self.steps("S.loop S.parse S.order")
            if (scene,obj)!=(c["scene"],c["u"]) or not prior<int(n)<=c["t"]:
                return self.ret("S.invalid",dict(issue="invalid",timeline=timeline))
            prior=int(n)
            self.steps("S.advance S.actor")
            if actor=="N":
                self.steps("S.record")
                timeline.append([prior,w if w in DESC else "unknown"])
            else:
                self.steps("S.voice")
                if actor!="Q":
                    self.steps("S.origin")
                    speakers.append((prior,w))
        self.steps("S.loop S.positions S.words")
        words=[]
        observed=[]
        for pos,token in timeline:
            self.steps("S.scan S.word S.fact")
            words.append(token)
            if token in {B,D}:
                self.steps("S.positionfact")
                observed.append(pos)
        self.steps("S.scan S.default S.purpose")
        status="not-requested"
        if c["main"]=="何がまだ決まっていないか":
            self.steps("S.coverage")
            if cover!="complete":
                self.steps("S.gap")
                status=cover
            else:
                self.steps("S.unclear")
                if "unknown" in words:
                    self.steps("S.unresolved")
                    status="unknown"
                else:
                    self.steps("S.ends S.reopeninit")
                    past_end=False
                    for _,word in timeline:
                        self.steps("S.entries S.terminal")
                        if word in TERMS or word==E:
                            self.steps("S.addterminal")
                            past_end=True
                        else:
                            self.steps("S.reopen")
                            if past_end and word in {H,A,B,D}:
                                self.steps("S.reopened")
                    self.steps("S.entries S.pair S.conflict")
                    endings=[(i,x) for i,x in timeline if x in TERMS or x==E]
                    pair=A in words and B in words and words.index(A)<words.index(B)
                    reopened=bool(endings and any(x in {A,B,D,H} for i,x in timeline if i>endings[0][0]))
                    if len(endings)>1 or words.count(A)>1 or reopened:
                        self.steps("S.contradiction")
                        status="conflict"
                    else:
                        self.steps("S.link")
                        bound=bool(pair and endings and len(speakers)==1 and speakers[0][0]<timeline[words.index(A)][0] and observed[-1]<endings[0][0])
                        if bound:
                            self.steps("S.action S.startword")
                            origin=speakers[0][1]
                            event=endings[0][1]
                            rules=[("S.bypass","S.blankclosed",origin in {ASK,c["u"]+SUFFIX} and event==E,"blank-vote-closed"),
                                   ("S.written","S.answered",origin==ASK and event==W,"answer-recorded"),
                                   ("S.silent","S.closed",origin==ASK and event==Z,"closed-without-answer"),
                                   ("S.vote","S.decided",origin==c["u"]+SUFFIX and event in V,"proposal-decided")]
                            for test,yes,applies,value in rules:
                                self.steps(test)
                                if applies:
                                    self.steps(yes)
                                    status=value
                                    break
                            else:
                                self.steps("S.foreign")
                                status="incompatible"
                        else:
                            self.steps("S.pending")
                            if not endings and (pair or D in words):
                                self.steps("S.confirmed")
                                status="pending"
                            else:
                                self.steps("S.insufficient")
                                status="state-undetermined"
        return self.ret("S.return",dict(issue=cover,timeline=timeline,status=status,positions=observed))

    def relation(self,c,grain,packets,state,cover):
        self.call("R",[c,grain,packets,state,cover])
        self.steps("R.init R.desc R.qinit")
        quoted=False
        narr=[]
        actors=[]
        for p in packets:
            n,scene,obj,who,w=fields(p)
            self.steps("R.loop R.parse R.scope")
            if (scene,obj)!=(c["scene"],c["u"]) or int(n)>c["t"]:
                return self.ret("R.invalid",["unconfirmed","invalid"])
            self.steps("R.isquote")
            if who=="Q":
                self.steps("R.qu")
                quoted=True
            elif who=="N":
                self.steps("R.isdesc R.adddesc")
                narr.append(w)
            else:
                self.steps("R.isdesc R.addstart")
                actors.append((int(n),w))
        self.steps("R.loop R.grain")
        if grain=="candidate":
            self.steps("R.quoted")
            if quoted and cover=="attribution-only":
                return self.ret("R.quote",["nonmaterial","quote"])
            self.steps("R.other")
            if E in narr and any(x in narr for x in (I,J)):
                self.steps("R.main")
                # A bypass is material to a state question as well as a processing question.
                if c["main"] in {"何がまだ決まっていないか","この件は本文上どんな処理を必要とするか",c["u"]+"は本文上どんな処理を必要とするか"}:
                    return self.ret("R.localneg",["material","bypass"])
                return self.ret("R.handoff",["handoff","R9" if I in narr else "R8"])
            self.steps("R.material")
            if H in narr:
                return self.ret("R.escalate",["material","wait"])
            return self.ret("R.undecided",["undecided",cover])
        self.steps("R.single")
        if len(actors)!=1:
            return self.ret("R.multiple",["unconfirmed","scope"])
        start,w=actors.pop()
        self.steps("R.begin R.target")
        if w.endswith(SUFFIX) and w!=c["u"]+SUFFIX:
            return self.ret("R.mismatch",["unconfirmed","target-mismatch"])
        self.steps("R.support")
        if w not in {c["u"]+SUFFIX,ASK}:
            return self.ret("R.unsupported",["unconfirmed","unsupported"])
        self.steps("R.kind R.cover")
        if cover!="complete":
            return self.ret("R.gap",["unconfirmed",cover])
        self.steps("R.words R.ends")
        seq=[]
        for pos,token in state["timeline"]:
            self.steps("R.states R.after")
            if pos>start:
                self.steps("R.append R.terminal")
                seq.append(token)
                if token in TERMS:
                    self.steps("R.addend")
        self.steps("R.states R.unknown")
        if "unknown" in seq:
            return self.ret("R.unknownret",["unconfirmed","unknown"])
        self.steps("R.finished R.seen")
        completed=False
        for token in seq:
            self.steps("R.orderloop R.isfinished")
            if token in TERMS or token==E:
                self.steps("R.setend")
                completed=True
            else:
                self.steps("R.reopened")
                if completed and token in (H,A,B):
                    return self.ret("R.late",["unconfirmed","conflict"])
        self.steps("R.orderloop R.conflict")
        if len(TERMS.intersection(seq))>1 or seq.count(A)>1 or (E in seq and H in seq and seq.index(E)<seq.index(H)):
            return self.ret("R.conflictret",["unconfirmed","conflict"])
        self.steps("R.pair")
        if A not in seq or B not in seq or seq.index(A)>=seq.index(B):
            return self.ret("R.nopair",["unconfirmed","normal-end"])
        self.steps("R.tail R.bypass")
        later=seq[seq.index(B)+1:]
        if E in later:
            return self.ret("R.bypassed",["negative","bypass"])
        self.steps("R.compatible R.process")
        accepted={W,Z} if w==ASK else V
        if accepted.intersection(later):
            return self.ret("R.done",["negative","processed"])
        self.steps("R.silent")
        if Z in later:
            return self.ret("R.closed",["unconfirmed","incompatible"])
        self.steps("R.hold")
        if H in later:
            return self.ret("R.required",["required","answer" if w==ASK else "proposal"])
        return self.ret("R.end",["unconfirmed","normal-end"])
