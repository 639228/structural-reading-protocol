"""Verified materialization of a reader-selected Trigger row. No keyword dispatcher."""
import os,re
from functools import lru_cache
from . import nl_exchange as x
from .source_loader import SourceLoader,ROOT,sha
from .material_contract import require
from .text_evidence import stamp

BINDINGS={
    10:("0-13",["inquiry"]),11:("0-13",["inquiry"]),12:("0-13",["inquiry"]),
    14:("0-16",["quantify"]),20:("R4",["return","support"]),
    28:("R8",["probe","binding"]),29:("R9",["forecast","observe"]),
    33:("R13",["obligations"]),38:("R17",["keep","restore"]),39:("R18",["revise"])}
from .edition import CANDIDATE, VERSION

class Index:
    def __init__(self):
        import json
        os.environ["GIT_OPTIONAL_LOCKS"]="0"
        # Every new operation, including the measurement adapter, uses the adopted edition.
        self.src=SourceLoader(ROOT/"runtime",x.SPEC)
        self.extra=SourceLoader(ROOT/"runtime",CANDIDATE)
        require(self.src.verified and all(d["status"]=="MATCH" for d in self.extra.inventory.values()),"RULE_SOURCE")
        self.data=self.src.data|self.extra.data
        self.editions={k:sha(v) for k,v in self.data.items()}
        m=json.loads(self.data["ranges"])
        require(m["trigger"]==self.editions["current"] and m["protocol"]==self.editions["protocol"],"EDITIONS")
        manifest=json.loads(self.data["manifest"])
        require(manifest["version"]==VERSION and self.data["current"]==self.data["trigger"] and
                all(manifest[name]==self.editions[k] for name,k in
                    (("norm","protocol"),("trigger","current"),("ari","ranges"),("coverage","coverage"))),"EDITION_CHAIN")
        self.index={int(i):r for i,r in m["rows"].items()}
        self.rules=m["rules"]
        self.directory={str(i):r["title"] for i,r in self.index.items()}
        self.book=self.data["protocol"].decode().splitlines()
        self.rule=self.src.extract("0-19",version=VERSION)

    def passage(self,start,end):
        return "\n".join(s for s in self.book[start-1:end] if s)

    def extract(self,meta,key="protocol"):
        data=self.data[key]
        a,b=meta["lines"]
        part=data[slice(*meta["bytes"])]
        require(sha(part)==meta["sha256"] and b"".join(data.splitlines(True)[a-1:b-1])==part,"RANGE")
        return part.decode()

    @lru_cache(maxsize=100)
    def law(self,k):
        return self.extract(self.rules[k])

    def compact(self,*ids):
        return {k:"\n".join(l for l in self.law(k).splitlines() if l) for k in ids}

    def common(self):
        first=self.rules["E0"]["lines"][0]
        return [self.passage(a,b) for a,b in [(8,56),(514,536),(762,814),(842,906),(1070,1098),
            (1326,1360),(1754,1784),(2070,2100),(2256,2306),(3306,3326),(first,first+14)]]

    @lru_cache(maxsize=80)
    def row(self,row):
        r=self.index[row]
        k=r["owner"]
        body=self.extract(r,"current")
        require(body.startswith("===== ROW %02d |"%row),"ROW")
        cols=[self.extract(f,"current") for f in r["fields"]]
        primary=self.law(k)
        actions=list(BINDINGS.get(row,("",[]))[1])
        if row not in CONTROL and row not in (20,38):actions.append("read")
        if row in (16,21,23,24):actions.append("locate")
        if row==28:actions.append("futures")
        if row in (21,23,24):actions.append("fetch")
        if row==40:actions=["externalize"]
        return dict(row=row,name=r["title"],section=k,rule=dict(section=k,text=primary,**self.rules[k]),
                    actions=actions,fields=cols,common=self.rule["sha256"],editions=self.editions,
                    destination=("固有監査" if "\n固有監査\n" in primary else "操作本文監査"),coordinates=r)

    def brief(self,row):
        p=self.row(row)
        k=p["section"]
        return dict(row=row,title=p["name"],fields=["".join(s.splitlines())[:126] for s in p["fields"]],
                    abbreviated=True,rule=self.compact(k,*(["I2"] if row==45 else [])),
                    actions={k:HELP[k] for k in p["actions"]},reference=stamp(p),
                    handling=CONTROL.get(row,"0-13で要否判定。"+GUIDE.get(row,"必要な差と根拠を示す。")))

    def lookup(self,pending,req):
        if "law" in req:
            row=None
            n=req["law"]
            body=self.law(n)
        else:
            row=req.get("row") or pending[req["candidate"]]["row"]
            ref=self.row(row)
            n=req["part"]
            if n=="rule":body=ref["rule"]["text"]
            elif n=="common":body=self.rule["text"]
            else:
                require(type(n)==int and 1<=n<=6,"FIELD")
                body=ref["fields"][n-1]
        offset=req.get("offset",0)
        require(type(offset)==int and 0<=offset<len(body),"OFFSET")
        return dict(row=row,part=n,offset=offset,text=body[offset:offset+1800],total_chars=len(body),
                    next=offset+1800 if offset+1800<len(body) else None,sha256=sha(body.encode()))

    def evidence(self):
        refs={k:self.src.extract(k) for k in ("Row28","Row15","0-13","0-14","0-17")}
        refs["0-19"]=self.rule
        return ({k:{f:v[f] for f in ("source_sha256","line_start","line_end","sha256")} for k,v in refs.items()},
                x.gate.policy_evidence(refs))

HELP={
 "probe":"先行選択の制約を限定検査。alternatives:[仮説…], tests:[{doc,line,end,expected:対照文字列,same:一致時判断,other:不一致時判断}]。原文を実測。転記だけならliteral:true,tests:[]。signの引用が検査の起点。",
 "binding":"選択拘束の本検査。actor,when,prior?:限定検査の結果id。factsにrole=choice|constraint|exception|other_cause, start,endTime,relates(選択のfact id)。prior時の選択引用は検査した原文。",
 "forecast":"actor,place,obj,signal,now,due,minimum,step,cause?:拘束結果id。factsにat,role=cue|outcome,value。予測時点まで。",
 "observe":"prior:予測結果id,at,complete:真偽。factsにat,role=outcome|interrupted|excluded|elapsed,value。後続資料のみ。",
 "quantify":"form=all|none|unique|at_least,closed:真偽,domain:[検査対象fact id…],predicate,threshold?:整数。factsにsubject,truth=yes|no|unknown。未取得対象はdomainに残す。",
 "obligations":"recipient,at,prior?:先行結果id。factsにat,role=demand|expect|defer|answer|end|withdraw,parent:元要求のfact idまたはnull。約束の応答対象も明示。",
 "return":"過去原典の指定。ranges:[{id,doc,line,end,role:判断軸,reason:必要範囲の理由}],then:当時の認識(不明も可),earlier?:当時のbeliefsターン番号,now:現在の仮説,action?:問い結果id。必要区間だけ。次に必要ならsupport。",
 "support":"取得後の歴史的支持。prior:return結果id, assessments:[{id:範囲id,quote:当該原文の逐字部分,relation:support|oppose|unknown,reason}]。当時と現在を区別。",
 "inquiry":"variable:問いの変数,conditions:[条件名],closed:[閉集合の条件名],prior?:前の問いid,returned?:取得結果id,actions:[{id,predict:{条件:{候補名:予想差}},doc:調査候補資料}]。factsにperson:候補,relation=candidate|yes|no,condition。差分追記、削除はremove:[旧fact id]。10形成/11更新/12次手。",
 "revise":"earlier:先行認識を記したターン番号 または prior:前更新id。retrieval:取得結果id,axes:[{key:認識軸,independent:必要系統数}]。factsに取得範囲と同じid,axis(範囲role),extent,value。返却全文を自動使用、doc等不要。",
 "keep":"references:[保存したい既存結果id…], optional?:[不要id]。判断、問い、根拠、予測等を別子で選択保持。",
 "restore":"prior:keep結果id。実保存物から復元する。"}

CONTROL={15:"宿主が起動同時記録。欠落時は補正と保証範囲を区別。",
         41:"読解出力ごとにreview",42:"読解出力単位に一度missing",43:"読解のdraftを提出",
         44:"evaluateによる層起動の判断",45:"backで第一層へ帰還",58:"評価出力ごとにreview",
         59:"評価出力単位に一度missing",60:"評価のdraftを提出",61:"handoffで現在の評価に使う情報だけ移送"}
GUIDE={2:"元語・射程・種別・確度はtargetと照合。別問はquestions。",
 4:"競合仮説ごとの説明力と根拠。仮想条件はchange。",9:"sequenceに原文を順に引用し各区間のdelta。全体を欠かさない。",
 12:"choicesに候補と識別力、pickに選択と理由。",18:"insideとoutsideに人物が保持する情報と外部からの差。",
 19:"axesは関与軸の辞書。保留・競合・多重・矛盾は併存可。",
 20:"過去取得はreturn。歴史的支持は取得証拠に基づくsupport。",
 21:"searched,unseenを区別。locateは許可資料の逐語検索。資料外の出典は推定で確定しない。",
 22:"originatorとspeakerで引用元と現在の発話位置、再所有を区別。",
 23:"chain:[出所,経由…,受領者],medium,direct_receipt,external_check,recipientを区別。",24:"conditions,observed,not_observedを区別。取得原本はprimary:true。",25:"differencesに独立した差分。共通変形の有無を根拠に即して判断。反対方向の事例があるときはその作用を保持。",
 28:"選択前はfutures。原因検査には既存probe/binding。",29:"読者時間と予測の射程、過去の予測を保持。",
 30:"paths:[{context,action,evidence:refsの添字0始まり}]。経路差の根拠。",34:"changeで条件操作。",
 35:"withoutとwith_hypothesisの差、prediction,falsifier。",36:"local_routes、residual、preservedに独立局所と残差、残す経路。",37:"history:元問ID配列,residual,new_scope。統合と研究化を区別。",
 39:"重要な過去の読みの更新にはreviseまたは取得済み原文への再照合。",40:"positionに実質的に異なる位置。candidate扱いのみ。",
 48:"圧縮による保持と喪失、削除部の機能。",50:"changeで固定条件、変更、交絡、下流差を示す。",
 51:"宣言と実演の証拠範囲。",53:"E9命題の評価時は直接本起動。familiesに必要命題別の結論。",
 54:"隠蔽機能は意図と別。",55:"searchに正当に開いた範囲と反証、strengthに結論強度への反映。",
 56:"axesに軸別の証拠、bridgeに軸間の根拠。",57:"criteriaに必要な条件番号ごとの根拠。3は100％理屈であること。"}
HELP.update(read="LLM自身で行う操作を開始。args.phase=limited|full。次の返信でperform。外部実行の代用不可。",
    locate="args.docs:[資料名], needle:逐字列。提供資料内を検索。原典照合だけならROW16。",
    futures="actor,at,facts:[{id,doc,line,excerpt,possibility:当時開いた未来}]。後続は同じscopeとactorでprior:前の結果ID。factsの新規または {id,doc,line,option:旧ID,available:現時点で開いているかtrue/false/未定null,effect:どの関係でどう変わったか}。過去から別枝を作る時はbranch:理由。atは物語上の時点。実現や拘束を自動推定しない。")
from .reading_effects import GUIDES
GUIDE.update(GUIDES)
GUIDE[14]="外部実査はquantify。型外の量化を読解する場合だけqualitative:true、母集団と未検査範囲を残し被覆完了を称さない。"
HELP["obligations"]+=" role=pendingは未成立だけ。応答要求や宛先がなければrecipient不要。"
HELP["forecast"]+=" 不等間隔ならstepを省きlinks:[[cue事実ID,outcome事実ID],…]を指定。dueからuntilまでの予測窓も可。"
HELP["quantify"]+=" exists,at_most,exactlyも可。後二者は非負整数threshold。"
HELP["inquiry"]+=" ROW12の同点時等にselect:識別力のある手段ID,must_move:真偽,rationale:理由。eligibleは最大分離数。select:null,must_move:falseは現在選択不要。並列のまま保持。U7以外も選べる。actionsの項にdocの代わりにstep:{row,operation,match:{必要な引数名:値}}を指定可。選択後は結果IDからfindし、work.followに選択結果ID。"
HELP["externalize"]="R19。評価中も可能。新たな原文確認にはback。実際に別席が得られなければpeer_check:[{id,unavailable:理由}]で未確認範囲を残す。blind_spot,proposition,different_position,refs:[必要な原文範囲]。席の指摘は候補。"
HELP["fetch"]="許可されたresourceをdocとline,end又はbegin,stopで限定取得。指定版と実バイトを照合。" 
