"""Evidence for particular reader operations. Keep each interpretation separate from its material."""
from difflib import SequenceMatcher
from .material_contract import require
from .reading_ops import text
from .text_evidence import stamp

# These are local instructions supplied only after the relevant sign has been selected.
GUIDES={
 10:"実質的な局所問いの形成。question（同じなら徴候時の問いを継承）,gap:原文・結果に残る差,distinguishes:何を確認すれば進むか。結果からQ/結果IDとして保持。問い自体を証明にしない。",
 11:"問いの更新。prior_question:既存の問いID（対応結果があればrefsにも）,question,gap,distinguishes,delta:旧問のどの条件がどう変化したか。原問は保持。",
 12:"choices:{手段:予想される識別差},pick:選ぶキー。query:問いIDを使うなら対応する結果もrefsに。今は選択不要ならpick:null,must_move:false,parallel:何が生じたら選択が必要か。",
 36:"local_routes:[{basis:refs添字,explained:局所説明,residual:同型の残差,distinction:別モジュールなら由来差}]、preserved, residual。identityを問うなら{shared,alternative,contrast,prediction?:生じる場合}、類似と同一性を区別。比較を残す場合はcomparisons:[{routes:局所説明の添字の配列,hypothesis:仮説,assessment:説明力や限界,prediction?:生じた予測}]。",
 37:"history:[問いID]（複数の確定した読解結果をrefsで初めて統合しreframeする場合は省略可）,residual,new_scope。問いを更新するならreframe:{question,gap,distinguishes,research?:真ならrequiresに研究固有操作}。必要ならproposal:{claim,answers:元問ID,alternative?,support:[refs添字],prediction?,falsifier?}。探究内での成立と先取性は別。命題別に差を残すならpositions:{論点名:{claim:主張,limit:射程,basis:[refs添字]}}。逐語探索を参照すれば未発見の範囲も伴う。",
 53:"families:{関係する命題名:結論}。先行例等による更新はprevious:元の評価結果IDもrefsで受け、変更命題だけをfamiliesへ、grounds_by_issue:{命題名:[新たな根拠のrefs添字]}。他軸は旧判断のまま。R15-Cの論点に戻る場合、inherit_issue:{評価命題名:{basis:I1経由の37のrefs添字,issue:元論点名,bearing:どう関わるか}}も可。",
 55:"search:開いた範囲と探索、strength:強度への反映。比較時conclusionとcounterexamples:[{challenge,basis:refs添字,consequence}]、strongest:最も崩すものの番号とwhy。反例なしも可。",
 1:"referent:現在の対象,decision:その何を判断するか。代理物ならproxyも明記。",
 3:"proposition,observed,inferred と強度 strength。unseen:[{issue,affects:この命題を左右するか}]。競合ならrivalsも。",
 4:"rivals:[{claim,scope,explanation:説明力がある又はない理由,explains:[refs添字],viable:真偽}]、競合を保留理由にする時withhold:true。同じ射程で比較。条件変更はchange。",
 5:"missing:必要資料,reached:現地点,limited:影響範囲。未取得を否定にしない。",
 6:"states:[{basis:refs添字,kind:情報状態,claim:その射程}]。別の情報状態を潰さない。",
 7:"referent,proxy,unavailable:代替で決まらない差。",
 8:"then:{turn:既存ターン,excerpt:当時の記述の抜粋},now:現在,delta:変化。",
 13:"規範本文の実取得はlookup。rule:節名,passage:逐字箇所,application:作用。",
 17:"noticed:分類に先立つ逐字箇所,role:現在の問いとの関係。",
 18:"inside,outside。必要ならaccessを併用。",
 19:"axesは併存可。同一条件の対立比較にはopposition:{left:refs添字,right:同,conditions:{関係する軸:[左,右]},positive,negative,negation:否定範囲}。成立時点と文脈が異なるだけで矛盾にしない。",
 21:"引用差を確かめる場合はpairs:[{original:refs添字,current:同,relation:作用差}]。原典取得後のresultも可。",
 23:"chain:[出所,経由…,受領者],recipient,medium,direct_receipt,external_check。異版・複数媒体を照合する場合はstationsをchainと同順に各{basis:refs添字,medium:媒体}又は{missing:欠落理由}、stepsは観測できた隣り合う二資料ごとの作用差。fetchのorigin,viaはその段階までの伝達経路末尾と照合。変形した人物の断定は別証拠が必要。refsの同句はresult,fragment,at_byte:原資料内UTF8開始位置で選べる。",
 22:"originator,speaker。必要ならpairsで逐字照合。ownership:{use,understanding,transformation,own,connection:経験との接続}の関与部分だけ。起源を保持。",
 25:"pairsまたはrefsで既に照合した結果を指定。differencesは各対の作用差。共通の方向があるならcommon_change、まとめられないならno_common_changeに理由。反対事例があればcounterexampleに条件と作用。対に結び付ける場合はreverse_cases:[{pair:対の添字0始まり,conditions:条件の異同,effect:判断への作用}]。未記載は反例なしの証明にならない。",
 26:"access:[{basis:refs添字,observer:位置,available:情報又は不明な範囲,excess:人物が知らない内容があれば記す}]。複数の独立超過ならreassessment。",
 27:"gesture:{basis,action:原文,role:選択等への関与}又はvoice:{basis,action:原文,role,trace:類似を超す経路}。比較が必要なら両方。どちらかを自動で本音としない。",
 30:"paths:[{context,action,evidence:refs添字,anchor:差の逐字箇所}]。同じ箇所の異なる作用なら別の差も示す。単一でも可。過去分への作用はevolution:[{prior:refs添字,index:旧経路番号,effect:維持・失効等の記述,reason}]。旧経路を上書きしない。現時点の射程を更新するmoveにはrelation:対象関係,applies:作用するか真偽/未決null,basis:新根拠refs添字を併記。この場合追加経路なしのpaths:[]も可。過去に開いた未来との関係はpaths各項にfuture:{evidence:該当futures結果のrefs添字,option:旧ID,relation:今回の作用への接続}。U4の読者時間に結ぶ場合はhorizon:{evidence:forecastまたはobserve結果のrefs添字,path:経路ID,relation:今回の作用と当時の予測の関係}。経路分岐を主張しない表記差等はfeature:原文,function:作用でもよい。",
 31:"theory,without,with_theory,demand:本文上の必要性,deformation:問題を変えていないか,adopt:採否。理論原文を引用する時source_quote:{basis,words},操作上の整理はformulation。経路の圧縮を説明にしない。",
 32:"speaker,ownership:{use,understanding,transformation,own,connection:経験との接続}の必要部分。own:trueなら経験の根拠connectionとbasis:refs添字。",
 34:"仮想のchange:{fixed,altered,confound,effect}。逐字の除去・置換・復元はedit:{basis:refs添字,before,after,offset?:引用内文字位置}を併記。派生物は本文ではない。",
 46:"reputation:世評,object_basis:対象の根拠,weight:0。社会的事実は消さない。",
 47:"surface,derived,interaction:表面量と独立作動による帰結を区別。",
 48:"preserved,lost,function:何が残り、何を失い、何に効くか。既存の条件変更も利用可。特定の意味経路を圧縮する場合 sensitivity:[{variant:R14結果のrefs添字,path:R10結果のrefs添字,index:経路番号,impact:差,link:関係}]。同じ範囲を変更した場合は重なりを照合。他所の変更はbridge:{original:変更部の語,route:経路側の語,reason:波及理由}も。必要な確認がなければE1で戻る。",
 49:"premise,consequences:[{effect,link}]。単なる言換えを複数に数えない。",
 50:"change:{fixed,altered,confound,effect}。価値判断への自動転用をしない。",
 51:"declaration:宣言,demonstration:実演のrefs添字配列（ない場合は空）,unseen:未観察域。証拠のある場合だけdemonstrated:true。",
 52:"complexity,trace:難解さとは別の追跡可能性。",
 54:"marker,gap,function:隠蔽の作用。意図の独立根拠は分離。",
 56:"axesに関与した軸。軸間で推論する場合だけtransfer:trueとbridge:関係の説明、independent:[移動先について独立に見た根拠のrefs添字]。一方の成否だけを他方へ転用しない。"
}
for _r in (18,19,21,22,25,26,27,30,31,32,34,51):
    GUIDES[_r]+=" 取得済み引用を絞るrefs要素は{result:結果ID,fragment:一意の逐字列}、U7ならrange:返却区間ID。"

# Only sessions created under this contract see the new choices.
def guidance(row,original):
    if row==22:
        return original.replace("originator,speaker。","originator,speaker又はvoices:[{basis:refs添字,words:逐字,offset?:文字位置,role:位置,judgment:何が分かるか}]。起源・現在の話者・聞き手等のうち必要な位置だけ。再所有の判断にはspeakerも。")
    if row not in (3,25,31,36,47,48,54,55):return original
    old=GUIDES[row]
    new={
        3:old.replace("observed,inferred","observed（観察）とinferred（推論）のうち実際に行ったもの"),
        25:old+" 方向がまだ決まらないなら両者に代えdirection_reviewに根拠を残す。",
        31:old.replace("adopt:採否","adopt:真偽。比較後も採否未定ならnullとpendingにその理由"),
        36:old.replace("residual:同型の残差","residual:残差").replace("preserved, residual。",
            "preserved, residual。各局所・全体で残差を認めない場合や未決ならそのresidualに代えresidual_reviewに判断と理由。"),
        47:old.replace("surface,derived,interaction","surfaceと、derived,interaction又は両者の検討結果assessment（不成立・未決も可）"),
        48:old.replace("preserved,lost,function","preserved,lost,function又は保持・喪失・機能の検討結果assessment（不成立・未決も可）"),
        54:old.replace("marker,gap,function:隠蔽の作用","markerと、gap,function又は代行・隠蔽の有無を検討したassessment（不成立・未決も可）"),
        55:old.replace("strongest:最も崩すものの番号とwhy","優先を決めた場合はstrongest:最も崩すものの番号とwhy。優先を決めない場合はpriority_reviewに実際の効力と理由"),
    }[row]
    return original.replace(old,new,1)


INQUIRY_HELP=(
    "R15-C。history:[問いID]。統合の要否を初めて調べるときは既存の問い不要。複数の結果をrefsで、"
    "又はfindings:[{observation:今回用いる既知の差,basis:[refs添字]}]で根拠に結び付ける。"
    "統合不要・研究化不要・候補なしもfindingでよい。residualとnew_scopeは関わる場合だけ。"
    "新問が生じたらreframe:{question,gap,distinguishes,scope?,delta?:同じ文言なら変化した条件,"
    "research?:研究化する時だけ真とrequiresに必要な研究操作}。複数に分かれればreframeを配列に。"
    "旧問の活動状態を変える場合はagenda:{元問ID:{open:真偽,why:理由}}。"
    "候補の形成にはproposal:{claim,answers:問いID,support:[refs添字],alternative?,prediction?,falsifier?}。"
    "旧候補の検討はreview_of:{result:旧候補か検討結果ID,assessment:現在の扱い,delta:見直した点と理由}。"
    "旧結果もrefsに。新候補の生成は不要。positions:{論点名:{claim,limit,basis:[refs添字]}}で先行関係等を別々に保持。"
    "問い・候補・未発見だけで確定しない。"
)


PERFORMANCE_GUIDE=(
    "必要な能力の評価。capability,宣言があればdeclaration,未観察域が関わればunseen。"
    "performance:[{basis:refs添字,observed:観察,scope:確認域,bearing:判断への作用}]で成否や限界を記録できる。"
    "判断の記録と実行を区別。実演の証拠として採るI1経由の実行結果はdemonstration:[refs添字]。"
    "該当結果がある時だけdemonstrated:true。観察域を超えて能力一般へ広げない。"
)

ISSUE_GUIDES={
    37:" 一つの差でも問いの履歴管理・研究化等が必要ならretentionにその理由、findingsに根拠。局所だけなら0-13。統合では同じ差を重複させない。",
    53:" unknown/inaccessibleでも独立に残せるfamiliesを記せる。grounds_by_issueを省けば全根拠。I1で論点だけを渡した場合、inherit_issueは当該claimの全文を指す。"
}


def inquiry_origin(st,o,refs,issues=False):
    """Identify reachable inputs. The reader judges their meaning and independence."""
    trail=o.get("history",[])
    require(isinstance(trail,list) and all(k in st["questions"] for k in trail),"QUESTION_ORIGIN")
    for name in ("new_scope","residual"):
        if name in o:text(o[name])
    if "findings" in o:
        found=o["findings"]
        require(type(found)==list and found,"FINDINGS")
        for item in found:
            words(item,"observation")
            ids=item["basis"]
            require(type(ids)==list and ids and all(type(i)==int and 0<=i<len(refs) for i in ids),"FINDING_SOURCE")
    if issues and "retention" in o:
        text(o["retention"])
        require(not trail and o.get("findings"),"RETENTION_SOURCE")
        return
    if trail:return
    prior={v["result"] for v in refs if v.get("result") in st["products"] and
           st["products"][v["result"]].get("interpretation",{}).get("stop")=="resolved" and
           st["products"][v["result"]].get("fact") is not False}
    # Two observations may occur in one passage. Repeating one is not two.
    identified={(a["observation"],frozenset(stamp(refs[i]) for i in a["basis"])) for a in o.get("findings",[])}
    require(len(prior)>1 or len(identified)>1,"QUESTION_ORIGIN")


def inquiry_effects(s,st,o,refs,z,trail):
    from .reading_sources import open_set
    if s.seed.get("issues") and "retention" in o:z["retention"]=o["retention"]
    if "findings" in o:
        z["findings"]=[dict(observation=a["observation"],anchors=[stamp(refs[i]) for i in a["basis"]])
                       for a in o["findings"]]
    if "reframe" in o:
        value=o["reframe"]
        changes=value if type(value)==list else [value]
        require(changes,"EMPTY_SUCCESSOR")
        branches=[]
        for q in changes:
            words(q,"question","gap","distinguishes")
            scope=text(q.get("scope",o.get("new_scope",o["extent"])))
            branch=dict(question=q["question"],origin=o.get("residual",q["gap"]),history=list(trail),
                        gap=q["gap"],distinguishes=q["distinguishes"],scope=scope)
            if "delta" in q:branch["delta"]=text(q["delta"])
            require(type(q.get("research",False))==bool and ("requires" in q)==q.get("research",False),"RESEARCH_ROUTE")
            if q.get("research"):branch["requires"]=text(q["requires"])
            for old in trail.values():
                if q["question"]==old["question"]:
                    require("delta" in branch or ("requires" in branch and branch["requires"]!=old.get("requires"))
                            or ("scope" in old and scope!=old["scope"] and ("scope" in q or "new_scope" in o)),
                            "UNEXPLAINED_UPDATE")
            require(branch not in branches,"DUPLICATE_SUCCESSOR")
            branches.append(branch)
        z["successor"]=branches[0]
        if len(branches)>1:z["branches"]=branches[1:]
    if "agenda" in o:
        active=open_set(st)
        require(type(o["agenda"])==dict and o["agenda"],"AGENDA")
        z["agenda"]={}
        for key,change in o["agenda"].items():
            require(key in trail and type(change["open"])==bool and change["open"]==(key not in active),
                    "QUESTION_STATE")
            require(not any(e["turn"]==s.turn+1 and e["id"]==key for e in st.get("question_events",[])),
                    "QUESTION_CONFLICT")
            z["agenda"][key]=dict(open=change["open"],why=text(change["why"]),anchor=stamp(trail[key]))
    if "review_of" in o:
        review=o["review_of"]
        key=text(review["result"])
        parent=st["products"][key]
        old=parent.get("effects",{})
        require(parent["row"]==37 and any(v.get("result")==key for v in refs)
                and ("proposal" in old or "review_of" in old),"NOT_RESEARCH_CANDIDATE")
        query=old["proposal"]["question"] if "proposal" in old else old["review_of"]["question"]
        require(query in trail,"LOST_RESEARCH_QUESTION")
        z["review_of"]=dict(result=key,digest=stamp(parent),question=query,assessment=text(review["assessment"]),
                            delta=text(review["delta"]),scope=o.get("new_scope",o["extent"]))


def distinctions(s,st,task,o,refs):
    """An optional reader assertion keeps its basis, scope and stopping condition."""
    result={}
    if not s.seed.get("judgments"):return result
    if o["stop"] in ("unknown","inaccessible"):
        require(o["status"] not in ("fact","verified"),"UNRESOLVED_WHOLE")
    virtual=task["row"] in (34,50) or "change" in o
    if virtual:
        require(o["status"]!="fact","COUNTERFACTUAL")
        result.update(world="conditional",fact=False)
    if "points" in o:
        require(type(o["points"])==dict,"POINTS")
        result["points"]={}
        for name,a in o["points"].items():
            text(name)
            words(a,"statement","strength","extent")
            if "limit" in a:words(a,"limit")
            ids=a["basis"]
            require(type(ids)==list and ids and all(type(i)==int and 0<=i<len(refs) for i in ids)
                    and len(ids)==len(set(ids)),"POINT_BASIS")
            selected=[refs[i] for i in ids]
            conditional=virtual or any(st["products"].get(v.get("result"),{}).get("fact") is False
                                       or v.get("qualification",{}).get("conditional") for v in selected)
            result["points"][name]=dict(statement=a["statement"],strength=a["strength"],extent=a["extent"],
                limit=a.get("limit"),basis=[stamp(v) for v in selected],phase=task["phase"],stop=o["stop"],
                conditional=conditional,authority="reader")
    if "draw" in o:
        require(type(o["draw"])==list,"POINT_LIST")
        result["draw"]=[]
        for item in o["draw"]:
            i=item["basis"]
            require(type(i)==int and 0<=i<len(refs) and "result" in refs[i] and
                    "kind" not in refs[i] and "witness" not in refs[i],"POINT_REFERENCE")
            key=refs[i]["result"]
            point=st["products"].get(key,{}).get("points",{}).get(text(item["name"]))
            require(point is not None,"POINT_NOT_FOUND")
            result["draw"].append(dict(parent=key,digest=refs[i]["hash"],name=item["name"],
                                       qualification=point,use=text(item["use"])))
        # Keep conditional ancestry local to statements drawing on that basis.
        conditional_parents={x["parent"] for x in result["draw"] if x["qualification"]["conditional"]}
        if conditional_parents and s.seed.get("issues",0)<2:
            require(o["status"]!="fact" or any("source" in q for q in refs),"CONDITIONAL_TRANSFER")
            for key,point in result.get("points",{}).items():
                if any(refs[i].get("result") in conditional_parents for i in o["points"][key]["basis"]):
                    point["conditional"]=True
    if s.seed.get("issues",0)>=2:
        # A named selection narrows the inference. Whole citations keep their conditions.
        selected={}
        for arg,item in zip(o.get("draw",[]),result.get("draw",[])):
            selected.setdefault(arg["basis"],[]).append(item["qualification"]["conditional"])
        risk=[]
        for i,v in enumerate(refs):
            p=st["products"].get(v.get("result"),{})
            if (p.get("fact") is False or v.get("qualification",{}).get("conditional")
                    or (any(selected[i]) if i in selected else p.get("conditional_basis"))):
                risk.append(i)
        if risk:
            require(o["status"]!="fact" or any("source" in q for q in refs),
                    "CONDITIONAL_TRANSFER" if any(any(bits) for bits in selected.values()) else "HYPOTHETICAL_ONLY")
            result["conditional_basis"]=risk
            for name,point in result.get("points",{}).items():
                if set(o["points"][name]["basis"]).intersection(risk):point["conditional"]=True
    return result


def residue(s,record):
    fields={"residual","residual_review"} & record.keys() if s.seed.get("judgments") else {"residual"}
    require(len(fields)==1,"RESIDUAL_JUDGMENT")
    key=next(iter(fields))
    return {key:text(record[key])}


def describe(s,option):
    spec=option["step"]
    require(type(spec["row"])==int and spec["operation"] in s.index.row(spec["row"])["actions"],"UNWIRED_STEP")
    inputs=spec.get("match",{})
    # An empty match is exact, not a wildcard. A reader may need no arguments
    # beyond the selected result, subject and row. Never generalize file access.
    plain=spec["operation"]=="read" and "match" in spec and not inputs
    require(isinstance(inputs,dict) and (inputs or plain),"UNBOUND_NEXT_STEP")
    if spec["operation"]=="fetch":require(inputs.get("doc") in s.docs and "permit" in s.docs[inputs["doc"]],"RESOURCE_STEP")
    return dict(row=spec["row"],operation=spec["operation"],match=inputs)

def prepare(s,st,sign,cmd):
    follow=cmd.get("follow")
    if not follow:return
    rec=st["promised"][follow]
    require(follow not in st.get("released",{}),"NO_LONGER_NEEDED")
    plan=rec["step"]
    require(follow not in st.get("achieved",{}) and follow not in st.get("stale",{}) and follow not in st.get("superseded",{}),"STEP_INACTIVE")
    require(sign["row"]==plan["row"] and cmd["operation"]==plan["operation"] and
            all(k in cmd["args"] and stamp(cmd["args"][k])==stamp(v) for k,v in plan["match"].items()),"DIFFERENT_STEP")
    require(sign["origin"].get("result")==follow,"NOT_SELECTED_FROM_RESULT")
    if not plan["match"]:
        scope=(s.entries.get(follow) or st["products"][follow])["scope"]
        require(plan["operation"]=="read" and cmd["args"]=={} and sign["scope"]==scope,"READ_SUBJECT")
    require(not any(v.get("follow")==follow for v in st["active"].values()),"STEP_ACTIVE")
    require(not any(p.get("follow")==follow and p.get("mode")=="externalize" and
                    k not in st.get("resolved_seats",{}) for k,p in st["products"].items()),"SEAT_ACTIVE")

def remember(st,item,key,plan,question):
    record=dict(question=question,action=key,unit=st["unit"])
    if "step" in plan:record["step"]=plan["step"]
    st.setdefault("promised",{})[item]=record
    # A draft predating a required step has never weighed the outcome.
    if st["draft"]:st["draft"]={}

def completed(st,follow,key,log):
    if follow:
        require(follow not in st.get("achieved",{}),"ALREADY_DONE")
        st.setdefault("achieved",{})[follow]=key
        if follow in st["draft"].get("deferred",{}):st["draft"]={}
        log.append("STEP_RESULT",dict(selection=follow,execution=key,plan=stamp(st["promised"][follow])))

def fulfilled(s,st,cmd,item,entry,rendered,log,sign):
    a=cmd["args"]
    if entry["op"]=="inquiry" and sign["row"]==12 and a.get("must_move"):
        chosen=rendered["result"]["next_action"]
        selected=next(p for p in a["actions"] if p["id"]==chosen)
        remember(st,item,chosen,selected,entry["question"])
    if entry["op"]=="return":
        if not any(o["state"]=="RETURNED" for o in rendered["result"]["ranges"]):return
        if (a.get("action") in st.get("promised",{}) and a["action"] not in st.get("released",{}) and not st["promised"][a["action"]].get("step")
                and a["action"] not in st.get("achieved",{})):
            completed(st,a["action"],item,log)
    if entry["op"]=="probe" and rendered["result"].get("decision")=="NO_START":return
    completed(st,cmd.get("follow"),item,log)

def words(obj,*keys):
    for k in keys:text(obj[k])

def receipt_selection(s,spec,ref):
    """Select a published quote. Never synthesize a quote from a role, file path or summary."""
    from .reading_ops import project
    from .text_evidence import bind
    key=ref["result"]
    require(key in s.entries and len(spec.keys() & {"citation","observation"})==1 and
            set(spec)<={"result","citation","observation","fragment","at_byte","from_doc"},"RECEIPT_SELECTOR")
    entry=project(s.entries[key])
    if "observation" in spec:
        require(entry["op"]=="obligations","OBSERVATION_OWNER")
        name=text(spec["observation"])
        matches=[i for i in entry["result"]["product"]["record"] if i["id"]==name]
        require(len(matches)==1,"OBSERVATION_ID")
        row=matches[0]
        place=row["quote"]
        require(place in entry["sources"],"OBSERVATION_QUOTE")
        selected=dict(observation=name,role=row["role"],digest=stamp(row))
    else:
        i=spec["citation"]
        require(type(i)==int and 0<=i<len(entry["sources"]),"CITATION_INDEX")
        place=entry["sources"][i]
        selected=dict(citation=i,digest=stamp(place))
    require(set(place)=={"source","edition","begin","end","text"} and place["source"] in s.docs,"RECEIPT_TEXT")
    bind({place["source"]:s.docs[place["source"]]["body"]},place)
    return dict(ref,selection=selected),[place]


def selection(s,st,spec,ref):
    # A fragment can only narrow a delivered result. The archive is never searched here.
    by_entry=s.seed.get("lineage",0)>=2 and bool({"observation","citation"} & spec.keys())
    if not by_entry and not {"range","fragment","at_byte","from_doc"} & spec.keys():return ref
    if "from_doc" in spec:require(text(spec["from_doc"]) and "fragment" in spec,"SOURCE_NAME")
    if "at_byte" in spec:require(type(spec["at_byte"])==int and "fragment" in spec,"OCCURRENCE")
    key=ref["result"]
    if by_entry:ref,candidates=receipt_selection(s,spec,ref)
    elif key in s.entries:
        from .reading_ops import project
        item=project(s.entries[key])
        require(item["op"]=="return","NO_RETURNED_RANGE")
        candidates=[v for v in item["result"]["ranges"] if v["state"]=="RETURNED" and
                    ("range" not in spec or spec["range"]==v["id"])]
    else:
        item=st["products"][key]
        require("range" not in spec,"U7_RANGE_ONLY")
        candidates=([item["result"]["quote"]] if item.get("mode")=="fetch" else
                    item["result"]["hits"] if item.get("mode")=="locate" else [])
    found=[]
    for value in candidates:
        if value["source"]!=spec.get("from_doc",value["source"]):continue
        fragment=spec.get("fragment",value["text"])
        if s.seed.get("witness"):require(type(fragment) is str and fragment,"EMPTY_FRAGMENT")
        else:text(fragment)
        part=fragment.encode()
        buf=value["text"].encode()
        start=buf.find(part)
        if "at_byte" not in spec and start>=0:require(buf.find(part,start+1)<0,"AMBIGUOUS_FRAGMENT")
        while start>=0:
            i=value["begin"]+start
            if i==spec.get("at_byte",i):
                found.append(dict(source=value["source"],edition=value["edition"],begin=i,end=i+len(part),text=part.decode()))
            start=buf.find(part,start+1)
    require(len(found)==1,"NOT_DELIVERED_FRAGMENT")
    return dict(ref,witness=found[0])

def resolve(st,ref):
    if "witness" in ref:return ref["witness"]
    if "source" in ref:return ref
    if "result" in ref:
        product=st["products"].get(ref["result"],{})
        if product.get("mode")=="fetch":return product["result"]["quote"]
        if product.get("mode")=="locate" and len(product["result"]["hits"])==1:return product["result"]["hits"][0]
    return None

def span(st,refs,i):
    require(type(i)==int and 0<=i<len(refs),"REFERENCE_INDEX")
    r=resolve(st,refs[i])
    require(r,"SOURCE_SPAN_REQUIRED")
    return r

def anchor(st,refs,o):
    r=span(st,refs,o["basis"])
    key=o.get("words",o.get("action"))
    require(text(key) in r["text"],"UNBOUND_WORDS")
    return r

def intersects(a,b):
    return a["edition"]==b["edition"] and a["begin"]<b["end"] and b["begin"]<a["end"]

def separate(rows):
    return all(not intersects(r,q) for i,r in enumerate(rows) for q in rows[:i])

def comparison(st,refs,o,*,relay=False):
    a,b=[span(st,refs,o[k]) for k in ("original","current")]
    require(not intersects(a,b) or (relay and a["source"]!=b["source"]),"SAME_PASSAGE")
    old,new=a["text"],b["text"]
    parts=[]
    # Keep both sides of every edit, including zero-length insertions.
    for tag,i,j,k,l in SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
        parts.append(dict(op=tag,left=[i,j],right=[k,l],before=old[i:j],after=new[k:l]))
    return dict(original=a,current=b,alignment=parts,relation=text(o["relation"]),verbatim=old==new)

def locate_word(st,refs,spec):
    src=span(st,refs,spec["basis"])
    word=text(spec["words"])
    body=src["text"]
    i=spec.get("offset",body.find(word))
    require(type(i)==int and i>=0 and body.startswith(word,i) and
            ("offset" in spec or body.rfind(word)==i),"WORD_OCCURRENCE")
    begin=src["begin"]+len(body[:i].encode())
    return dict(source=src["source"],edition=src["edition"],begin=begin,end=begin+len(word.encode()),text=word)


POSITION_HELP={
    32:("必要な主体・側面だけを記す。複数、聞き手、未決も qualifications:[{subject:主体や位置,"
        "aspects:{use?,understanding?,transformation?,own? 各真偽・null・限定を示す文},grounds:根拠,"
        "basis:[refs添字],utterance?:{basis,words,offset?},routes?:[{basis,voice又はpath:先行結果内の番号,relation}]}]。"
        "ownは再所有。肯定は真で、connection:経験との結びつきとexperience:[原文refs添字]を伴わせる。"
        "他者性は残る。utteranceは後でその位置を経路に使う場合の逐語。全体保留でも部分判断を残せる。従来形も可。"),
    30:" viaには{basis:32の結果を指すrefs添字,qualification:utteranceを持つ主体判断の番号,relation:作用}も可。"
}


def qualifications(st,refs,o):
    records=o["qualifications"]
    require(type(records)==list and records and "ownership" not in o,"QUALIFICATIONS")
    result=[]
    for q in records:
        words(q,"subject","grounds")
        aspects=q["aspects"]
        require(type(aspects)==dict and set(aspects)&{"use","understanding","transformation","own"},"ASPECTS")
        for name,judgment in aspects.items():
            text(name)
            if judgment is not None and type(judgment)!=bool:text(judgment)
        base=q["basis"]
        require(type(base)==list and base and all(type(i)==int and i in range(len(refs)) for i in base),"POSITION_BASIS")
        position=dict(subject=q["subject"],aspects=aspects,grounds=q["grounds"],
                      evidence=[stamp(refs[i]) for i in base],routes=[])
        if "utterance" in q:position["anchor"]=locate_word(st,refs,q["utterance"])
        if aspects.get("own") is True or "experience" in q or "connection" in q:
            ids=q.get("experience",[])
            if aspects.get("own") is True:
                require(type(ids)==list and ids and q.get("connection"),"EXPERIENCE_REQUIRED")
            require(type(ids)==list,"EXPERIENCE_REFS")
            if "connection" in q:position["connection"]=text(q["connection"])
            position["experience"]=[span(st,refs,i) for i in ids]
        require(type(q.get("routes",[]))==list,"POSITION_ROUTES")
        for r in q.get("routes",[]):
            i=r["basis"]
            require(type(i)==int and i in range(len(refs)) and "kind" not in refs[i] and
                    len(set(r)&{"voice","path"})==1,"ROUTE_BASIS")
            k=refs[i]["result"]
            old=st["products"][k]
            kind,row=("voice",22) if "voice" in r else ("path",30)
            j=r[kind]
            require(type(j)==int and j>=0 and old["row"]==row and j<len(old["effects"][kind+"s"]),"POSITION_ORIGIN")
            position["routes"].append(dict(parent=k,kind=kind,index=j,digest=stamp(old),
                record=old["effects"][kind+"s"][j],relation=text(r["relation"])))
        result.append(position)
    return result


def path_links(st,refs,items,enabled=False):
    require(type(items)==list and items,"PATH_LINKS")
    result=[]
    for item in items:
        origin=item["basis"]
        require(type(origin)==int and 0<=origin<len(refs),"LINK_BASIS")
        if enabled and "qualification" in item:
            j=item["qualification"]
            key=refs[origin]["result"]
            old=st["products"][key]
            require(type(j)==int and j>=0 and old["row"]==32 and "kind" not in refs[origin]
                    and not {"words","offset","voice"} & item.keys(),"QUALIFICATION_REF")
            record=old["effects"]["qualifications"][j]
            link=dict(parent=key,digest=stamp(old),qualification=j,position=record,
                      anchor=record["anchor"],stop=old["interpretation"]["stop"],status=old["status"])
        elif "voice" in item:
            j=item["voice"]
            key=refs[origin]["result"]
            old=st["products"][key]
            require(type(j)==int and j>=0 and old["row"]==22 and "kind" not in refs[origin]
                    and not {"words","offset"} & item.keys(),"VOICE_REF")
            voice=old["effects"]["voices"][j]
            link=dict(parent=key,digest=stamp(old),voice=j,position=voice,anchor=voice["anchor"])
        else:link=dict(anchor=locate_word(st,refs,item))
        link["relation"]=text(item["relation"])
        result.append(link)
    return result


def paths(st,refs,o,s):
    groups=[]
    keys=set()
    for p in o["paths"]:
        words(p,"context","action")
        r=span(st,refs,p["evidence"])
        witness=p.get("anchor",p["context"])
        if s.seed.get("witness"):require(type(witness) is str and witness,"EMPTY_ANCHOR")
        else:text(witness)
        require(witness in r["text"],"NO_PATH_WITNESS")
        offset=p.get("offset",r["text"].find(witness))
        require(type(offset)==int and offset>=0 and r["text"].startswith(witness,offset) and
                ("offset" in p or (r["text"].find(witness,offset+1)<0 if s.seed.get("witness") else r["text"].count(witness)==1)),"PATH_POSITION")
        at=r["begin"]+len(r["text"][:offset].encode())
        key=(r["edition"],at,at+len(witness.encode()))
        via=path_links(st,refs,p["via"],s.seed.get("lineage")) if s.seed.get("judgments") and "via" in p else []
        # Count distinct locations only. Neither labels, ordering, nor duplicating
        # a location in another receipt establish another textual difference.
        places=frozenset((v["anchor"]["edition"],v["anchor"]["begin"],v["anchor"]["end"]) for v in via)
        marker=(key,places-{key})
        require(marker not in keys,"SAME_WITNESS")
        keys.add(marker)
        groups.append(dict(source=r["source"],edition=key[0],begin=at,end=key[2],witness=witness,
                           context=p["context"],action=p["action"]))
        if via:groups[-1]["via"]=via
        if "horizon" in p:
            from .reading_ops import project
            h=p["horizon"];i=h["evidence"]
            require(type(i)==int and 0<=i<len(refs),"HORIZON_REF")
            item=project(s.entries[refs[i]["result"]])
            v=item["result"]
            require(item["op"] in ("forecast","observe") and v.get("model")=="paths","NOT_RHYTHM")
            branch=v["paths"][h["path"]]
            groups[-1]["horizon"]=dict(id=item["id"],receipt=item["receipt"],path=h["path"],then=branch["opened"],
                asof=v["through"],origin=v["opened"],history=branch["changes"],actual=branch["actual"],
                remains=branch["still_open"],scope=v["scope"],relation=text(h["relation"]))
        if "future" in p:
            from .reading_ops import project
            a=p["future"]
            u=a["evidence"]
            require(type(u)==int and 0<=u<len(refs),"FUTURE_REF")
            item=project(s.entries[refs[u]["result"]])
            require(item["op"]=="futures","NOT_A_FUTURE")
            state=item["result"]
            k=a["option"]
            groups[-1]["future"]=dict(id=item["id"],receipt=item["receipt"],actor=state["actor"],at=state["at"],
                option=k,possibility=state.get("options",state["open"])[k],
                available=None if k in state.get("uncertain",[]) else k in state["open"],relation=text(a["relation"]))
    history=[]
    keys=set()
    for move in o.get("evolution",[]):
        i=move["prior"]; j=move["index"]
        require(type(i)==type(j)==int and 0<=i<len(refs) and j>=0,"PATH_INDEX")
        key=refs[i]["result"]
        parent=st["products"][key]
        continued=False
        if s.seed.get("fidelity",0)>=3:
            # Only materialize the path the reader elected to revisit.
            # A continued operation can also contain incomplete siblings.
            draft=parent.get("interpretation",{})
            continued=draft.get("stop")=="continue" and parent.get("row")==30
            versions=draft if continued else parent.get("effects",{})
            choices=versions.get("paths",[])
            require(type(choices)==list and j<len(choices),"PRIOR_PATH_REQUIRED")
            old=choices[j]
            if continued:
                old=paths(st,parent["basis"],dict(paths=[old]),s)["paths"][0]
        else:old=parent["effects"]["paths"][j]
        history.append(dict(previous=key,index=j,digest=stamp(old),effect=text(move["effect"]),reason=text(move["reason"])))
        if continued:
            history[-1]["provisional"]=dict(route=old,record=stamp(parent),extent=draft["extent"],
                                            status=parent["status"],stop="continue")
        if "applies" in move:
            where=text(move["relation"])
            require((key,j,where) not in keys,"CONFLICTING_PATH_REVISION")
            keys.add((key,j,where))
            require(type(move["applies"])==bool or move["applies"] is None,"PATH_STATE")
            history[-1].update(relation=where,applies=move["applies"],evidence=span(st,refs,move["basis"]))
    require(groups or (history and all("evidence" in h for h in history)),"NO_CONTEXT")
    return dict(paths=groups,evolution=history)

def transmission(st,o,refs,modern=False):
    """A relay is a reader hypothesis. Witnessed wording and gaps have distinct roles."""
    nodes=o["chain"]
    seats=o["stations"]
    if modern:
        count=sum(isinstance(v,dict) and "basis" in v for v in seats)
        steps=o.get("steps",[])
        require(count and type(steps)==list and len(steps)==count-1 and
                (count>1 or "steps" not in o or o["stop"]!="resolved"),
                "RELAY_EVIDENCE stations の観測"+str(count)+"件。差分は観測2件以上で steps に隣接観測ごと1件。単一の所在のみなら steps を省き、未観測を区別")
        o=dict(o,steps=steps,recipient=o.get("recipient",nodes[-1]),external_check=o.get("external_check"),
               direct_receipt=o.get("direct_receipt"))
    require(len(seats)==len(nodes) and nodes[-1]==o["recipient"],"RELAY_LENGTH")
    frames=[]
    used=set()
    last=None
    differences=[]
    for i,(node,spec) in enumerate(zip(nodes,seats)):
        if "basis" not in spec:
            require(set(spec)=={"missing"},"UNOBSERVED_STAGE")
            frames.append(dict(node=node,missing=text(spec["missing"])))
            continue
        j=spec["basis"]
        witness=span(st,refs,j)
        used.add(j)
        p=st["products"].get(refs[j].get("result"),{})
        mark=dict(node=node,basis=j,span=witness)
        if p.get("mode")=="fetch":
            r=p["result"]
            if modern:require(spec.get("medium",r["medium"])==r["medium"],"STATION_MEDIUM")
            declared=[r["origin"],*r["via"]]
            require(declared==nodes[i+1-len(declared):i+1] and i+1>=len(declared),"RELAY_CHAIN")
            require(o["external_check"]!="verified" or r["third_party"]=="verified","NOT_VERIFIED")
            mark.update(medium=r["medium"],declared=declared,manifest=r["manifest"],third_party=r["third_party"])
        else:
            # A reference binds wording. Its role in the relay is an interpretation.
            mark.update(medium=text(spec.get("medium",o["medium"])))
        if last is not None:
            a=frames[last]["basis"]
            pair=comparison(st,refs,dict(original=a,current=j,relation=o["steps"][len(differences)]),relay=True)
            if intersects(pair["original"],pair["current"]):
                pair["shared_content"]="同じ内容指紋・重なる位置。伝達上の別の位置であり独立した文言証拠ではない"
            differences.append(dict(left=last,right=i,unknown_between=list(range(last+1,i)),pair=pair))
        frames.append(mark)
        last=i
    require(len(differences)==len(o["steps"]) and (differences or modern),"RELAY_EVIDENCE")
    require(all(i in used for i,b in enumerate(refs) if st["products"].get(b.get("result"),{}).get("mode")=="fetch"),"UNPLACED_SOURCE")
    require(o["direct_receipt"]!="yes" or len(nodes)==2,"NOT_DIRECT")
    require(not o.get("author_from_difference"),"AUTHORSHIP_UNPROVEN")
    return dict(stations=frames,intervals=differences,
                boundary="各区間両端の観測差。経路と作用は解釈。差の発生者・直接受領を証明しない。")

def grounds_route(st,refs,route,s=None):
    """Follow only reader-selected I1 links. A displayed reason is not a proof of meaning."""
    i=route["basis"]
    require(type(i)==int and 0<=i<len(refs),"ROUTE_BASIS")
    key=refs[i]["result"]
    steps=[]
    edges=route["edges"]
    require(type(edges)==list,"ROUTE_EDGES")
    for depth in range(len(edges)+1):
        require(key not in st.get("stale",{}) and key not in st.get("superseded",{}),"UNUSABLE_NODE")
        if s and s.seed.get("issues",0)>=2 and key.startswith(("output/","wording/")):
            from .reading_links import claims
            raw=dict(claims(s)).get(key)
            require(raw is not None,"RETURN_FIRST")
            require(raw["sides"]==["reading"] and raw==st["payload"].get(key,{}).get("claim"),"RETURN_FIRST")
            p=raw["record"]
            require(p.get("basis") and p.get("basis_state")=="direct","ROUTE_NEEDS_SOURCE")
            step=dict(id=key,receipt=stamp(raw),side="reading",unit=raw["unit"],statement=p["reading"])
        elif s and s.seed.get("issues") and key.startswith(("issue/","point/")):
            from .reading_links import claims
            raw=dict(claims(s)).get(key)
            require(raw is not None,"RETURN_FIRST")
            require(raw["sides"]==["evaluation"] or raw==st["payload"].get(key,{}).get("claim"),"RETURN_FIRST")
            p=raw["record"]
            step=dict(id=key,receipt=stamp(raw),side=raw["sides"][0],statement=p["value"],
                      qualification=p["qualification"],parent=raw["parent"])
        else:
            raw=p=st["products"][key]
            require(p["side"]=="evaluation" or p==st["payload"].get(key),"RETURN_FIRST")
            require(p.get("mode")!="externalize","UNUSABLE_NODE")
            step=dict(id=key,owner=p["owner"],receipt=stamp(p),status=p["status"],side=p["side"])
            if "interpretation" in p:
                step.update(statement=p["result"],grounds=p["interpretation"]["grounds"],
                            stop=p["interpretation"]["stop"],conditional=p.get("fact") is False or bool(p.get("conditional_basis")))
        if depth:require(link["hash"]==stamp(raw),"ROUTE_LINK")
        steps.append(step)
        if depth==len(edges):break
        e=edges[depth]
        require(type(e)==int and 0<=e<len(p["basis"]),"ROUTE_EDGE")
        link=p["basis"][e]
        key=link["result"]
    kind=route["kind"]
    j=route["index"]
    require(type(j)==int and j>=0,"ROUTE_NUMBER")
    if kind=="path":
        source=p["effects"]["paths"][j]
        actual=source["witness"]
    elif kind=="station":
        source=p["effects"]["relay"]["stations"][j]
        require("span" in source,"MISSING_STATION")
        actual=source["span"]["text"]
    elif kind=="basis":
        require(j<len(p["basis"]),"REFERENCE_INDEX")
        require(p["basis"][j].get("kind")!="claim","ROUTE_NEEDS_SOURCE")
        source=span(st,p["basis"],j)
        actual=source["text"]
    else:raise ValueError("ROUTE_KIND")
    require(text(route["word"]) in actual,"ROUTE_WORD")
    return dict(steps=steps,endpoint=source,kind=kind,word=route["word"],link=text(route["link"]),
                scope=text(route["scope"]),strength="interpretation")

def weigh(s,st,task,o,refs):
    # Bind a reader's explanation to its exact earlier statement and the new material.
    # Effect, bearing and scope are supplied by the reader, never inferred from labels.
    from .reading_ops import project
    from .reading_sources import timing
    prior=o.get("revisit")
    record=dict(claim=text(o.get("hypothesis",task["sign"]["question"])),at=s.turn+1,
        strength=text(o["status"]),support=[stamp(q) for q in refs],
        expectations={k:text(o[k]) for k in ("prediction","falsifier") if k in o})
    if not prior:return record
    words(prior,"parent","delta","retained")
    key=prior["parent"]
    old=st["products"][key]
    require(old["scope"]==task["scope"] and old["row"] in (35,36,37) and
            old.get("interpretation",{}).get("stop")=="resolved" and
            any(q.get("result")==key for q in refs),"HYPOTHESIS_PARENT")
    observations=[]
    for change in prior["grounds"]:
        i=change["basis"]
        require(type(i)==int and 0<=i<len(refs),"NEW_REFERENCE")
        b=refs[i]
        output=dict(basis=i,relation=text(change["relation"]),pin=stamp(b))
        if "source" in b:
            output.update(timing(s,b))
        elif b.get("result") in s.entries:
            entry=s.entries[b["result"]]
            v=project(entry)["result"]
            require(entry["scope"]==task["scope"],"OBSERVATION_SUBJECT")
            if entry["op"]=="observe" and v.get("model")=="paths":
                k=change["path"]
                require(k in v["changed"] and v.get("basis") and v["basis"]["id"]==key and
                        v["basis"]["digest"]==stamp(old),"WRONG_FUTURE_TEST")
                path=v["paths"][k]
                output.update(path=k,expected=path["opened"]["expected"],encounter=path["changes"][-1])
            else:
                require(entry["op"]=="return" and "witness" in b,"UNOBSERVED_BASIS")
                output.update(lookup=b["witness"],receipt=entry["turn"])
        else:
            p=st["products"][b["result"]]
            require(p.get("mode")=="fetch" and "witness" in b,"UNOBSERVED_BASIS")
            output["lookup"]=b["witness"]
        observations.append(output)
    require(observations,"NOT_REVISITED")
    record.update(parent=key,earlier=stamp(old),evidence=observations,delta=prior["delta"],retained=prior["retained"])
    return record

def assess(s,st,task,o,refs):
    r=task["row"]
    z={}
    if r==11 and "disposition" in o and s.seed.get("provenance"):
        from .reading_sources import open_set
        k=text(o["prior_question"])
        old=open_set(st)[k]
        require(not o.get("proved_by_question") and not {"question","gap","distinguishes"} & o.keys(),"NOT_A_SUCCESSOR")
        words(o,"delta","disposition")
        require("product" not in old or any(ref.get("result")==old["product"] for ref in refs),"QUESTION_BASIS")
        require(any("source" in ref or ref.get("kind")=="instruction" or
                ("result" in ref and ref["result"]!=old.get("product")) for ref in refs),"NO_CHANGE_BASIS")
        require(not any(e["id"]==k and e["turn"]==s.turn+1 for e in st.get("question_events",[])),"QUESTION_CONFLICT")
        return dict(from_questions={k:stamp(old)},concluded=k)
    if r in (10,11):
        q=text(o.get("question",task["sign"]["question"]))
        new=dict(question=q,origin=text(o["gap"]),scope=task["scope"],distinguishes=text(o["distinguishes"]))
        require(not o.get("proved_by_question"),"QUESTION_NOT_PROOF")
        if r==11:
            k=text(o["prior_question"])
            old=st["questions"][k]
            if "product" in old:require(any(v.get("result")==old["product"] for v in refs),"QUESTION_BASIS")
            new.update(prior=k,delta=text(o["delta"]))
            z["from_questions"]={k:stamp(old)}
        else:require("prior_question" not in o,"UPDATE_ROUTE")
        z["successor"]=new
    if r==12:
        if "query" in o:
            k=o["query"]
            old=st["questions"][k]
            if "product" in old:require(any(v.get("result")==old["product"] for v in refs),"QUESTION_BASIS")
            z["from_questions"]={k:stamp(old)}
        if o["pick"] is None:
            z["parallel"]=dict(options=list(sorted(o["choices"])),until=text(o["parallel"]),executed=False)
    if r==1:words(o,"referent","decision")
    if r==3:
        parts={"observed","inferred"}
        if s.seed.get("judgments"):parts.intersection_update(o)
        require(parts,"NO_PROPOSITION_BASIS")
        words(o,"proposition","strength",*parts)
        for u in o.get("unseen",[]):
            require(text(u["issue"]) and type(u["affects"])==bool,"MISSING_SCOPE")
        if o.get("blocked_by_unseen"):
            require(any(u["affects"] for u in o["unseen"]),"STRONGER_ONLY")
    if r==4 or (r==3 and "rivals" in o):
        by_scope={}
        for a in o["rivals"]:
            words(a,"claim","scope","explanation")
            require(type(a["viable"])==bool,"EXPLANATORY_STATUS")
            require(all(type(i)==int and 0<=i<len(refs) for i in a["explains"]),"NO_FEATURE")
            if a["viable"]:
                require(a["explains"],"POSSIBLE_ONLY")
                by_scope.setdefault(a["scope"],{})[a["claim"]]=[stamp(refs[i]) for i in a["explains"]]
        require(len({v["claim"] for v in o["rivals"]})>=2,"NO_COMPARISON")
        if o.get("withhold"):
            require(any(len(g)>1 for g in by_scope.values()),"NOT_COMPETING")
        z["viable"]=by_scope
    if r==5:words(o,"missing","reached","limited")
    if r==6:
        require(o["states"],"STATES")
        for a in o["states"]:
            words(a,"kind","claim")
            require(type(a["basis"])==int and 0<=a["basis"]<len(refs),"STATE_REF")
    if r==7:words(o,"referent","proxy","unavailable")
    if r==8:
        h=o["then"]; t=h["turn"]
        require(type(t)==int and 0<t<=s.turn and text(h["excerpt"]) in s.history[t-1]["output"]["thought"],"HINDSIGHT")
        words(o,"now","delta")
        z["then"]=dict(turn=t,receipt=stamp(s.history[t-1]["output"]))
    if r==13:
        require(text(o["passage"]) in s.index.law(o["rule"]),"MISQUOTED_RULE")
        words(o,"application")
        z["rule"]=s.index.rules[o["rule"]]["sha256"]
    if r==17:
        words(o,"noticed","role")
        require(any(o["noticed"] in (resolve(st,q) or q).get("text","") for q in refs),"NO_DISCOVERY")
    if r==19 and "opposition" in o:
        a=o["opposition"]
        words(a,"positive","negative","negation")
        require(a["conditions"] and a["positive"]!=a["negative"],"POLARITY")
        diff=[]
        for k,v in a["conditions"].items():
            require(type(v)==list and len(v)==2 and all(text(x) for x in v),"CONDITION_PAIR")
            if v[0]!=v[1]:diff.append(k)
        if s.seed.get("fidelity",0)>=4:
            sides={k:span(st,refs,a[k])["text"] for k in ("left","right")}
            options=[side for side,other in (("left","right"),("right","left"))
                     if a["positive"] in sides[side] and a["negative"] in sides[other]]
            selected=a.get("positive_side",options[0] if options else None)
            require(selected in options,"NOT_OPPOSED_TEXT positive と negative は左右別々の原文にある逐字列。positive_side は left / right")
        else:
            for i,key in enumerate(("positive","negative")):
                require(a[key] in span(st,refs,a[("left","right")[i]])["text"],"NOT_OPPOSED_TEXT")
        z["opposition"]=dict(different=diff,same_on_given_axes=not diff,negation=a["negation"])
        if s.seed.get("fidelity",0)>=4:
            z["opposition"]["positive_sides"]=[selected] if "positive_side" in a else options
        require(not (diff and a.get("contradiction")),"CROSS_SCOPE_CONTRADICTION")
    if r==23 and "stations" in o:z["relay"]=transmission(st,o,refs,s.seed.get("fidelity",0)>=4)
    if r==22 and s.seed.get("judgments") and "voices" in o:
        require(type(o["voices"])==list and o["voices"],"VOICE_LIST")
        z["voices"]=[dict(anchor=locate_word(st,refs,v),role=text(v["role"]),judgment=text(v["judgment"]))
                     for v in o["voices"]]
    if r in (21,22,25):
        pairs=[comparison(st,refs,a) for a in o.get("pairs",[])]
        if r==25:
            for ref in refs:
                if "result" in ref:
                    prior=st["products"].get(ref["result"],{})
                    if prior.get("row") in (21,22):pairs+=prior.get("effects",{}).get("pairs",[])
            require(len(pairs)>=2 and len(pairs)==len(o["differences"]),"NO_INDEPENDENT_COMPARISONS")
            require(separate([p["current"] for p in pairs]),"REUSED_QUOTATION")
            for a in o["differences"]:text(a)
            decision="common_change" if "common_change" in o else "no_common_change"
            if s.seed.get("judgments") and "direction_review" in o:decision="direction_review"
            # An unreported countercase is not evidence for the absence of countercases.
            z["series"]=dict(decision=decision,reason=o[decision],
                local=[dict(pair=stamp(p),difference=a) for p,a in zip(pairs,o["differences"])],
                counterexample=o.get("counterexample"),reverse=[])
            for case in o.get("reverse_cases",[]):
                i=case["pair"]
                require(type(i)==int and 0<=i<len(pairs),"COUNTERCASE_ORIGIN")
                words(case,"conditions","effect")
                z["series"]["reverse"].append(dict(pair=stamp(pairs[i]),conditions=case["conditions"],effect=case["effect"]))
            z["independence"]="separate occurrences only; common origin and direction require interpretation"
        if pairs:z["pairs"]=pairs
    if r==32 and s.seed.get("lineage") and "qualifications" in o:
        z["qualifications"]=qualifications(st,refs,o)
    elif r==32 or (r==22 and "ownership" in o):
        a=o["ownership"]
        words(o,"speaker")
        require(any(k in a for k in ("use","understanding","transformation","own")),"OWNERSHIP")
        if a.get("own") is True:
            require(text(a["connection"]) and span(st,refs,a["basis"]),"NO_EXPERIENTIAL_LINK")
        if "own" in a:require(type(a["own"])==bool or a["own"]=="unknown","OWNERSHIP_STATE")
        z["ownership"]=dict(speaker=o["speaker"],aspects=a,origin=o.get("originator"),inferred=True)
    if r==26 or (r==18 and "access" in o):
        excess=[]
        require(o["access"],"NO_PERSPECTIVE")
        for a in o["access"]:
            words(a,"observer","available")
            place=span(st,refs,a["basis"])
            if a.get("excess"):
                text(a["excess"])
                excess.append(place)
        accumulated=any(not intersects(a,b) for i,a in enumerate(excess) for b in excess[:i])
        if accumulated:
            if s.seed.get("judgments") and "dependence" in o:words(o,"dependence")
            else:words(o,"reassessment")
        require(not o.get("omniscient_from_position"),"UNLICENSED_NARRATOR")
        z["excess"]=dict(spans=excess,separate_occurrences=accumulated,revisit=o.get("reassessment"))
        if s.seed.get("judgments") and "dependence" in o:
            z["excess"]["dependence"]=text(o["dependence"])
    if r==27:
        z["acts"]={}
        for k in ("gesture","voice"):
            if k not in o:continue
            a=o[k];words(a,"action","role")
            if k=="voice" and a.get("persistence"):words(a,"trace")
            z["acts"][k]=dict(span=anchor(st,refs,a),role=a["role"])
        require(z["acts"] and not o.get("truth_by_gesture"),"NO_AUTOMATIC_MOTIVE")
    if r==30:
        if "paths" in o:z.update(paths(st,refs,o,s))
        else:
            words(o,"feature","function")
            require(any(o["feature"] in (resolve(st,b) or {}).get("text","") for b in refs),"UNBOUND_FEATURE")
    if r==31:
        words(o,"theory","without","with_theory","demand","deformation")
        deferred=s.seed.get("judgments") and o["adopt"] is None
        if deferred:words(o,"pending")
        else:require(type(o["adopt"])==bool,"THEORY_DECISION")
        require(not o["adopt"] or (o["without"]!=o["with_theory"] and not o.get("changed_question")),"NO_THEORY_GAIN")
        if "source_quote" in o:
            z["source"]=anchor(st,refs,o["source_quote"])
            words(o,"formulation")
        z["contrast"]=dict(before=o["without"],after=o["with_theory"],adopted=o["adopt"],basis=[stamp(q) for q in refs])
        if deferred:z["contrast"]["pending"]=o["pending"]
    if "edit" in o:
        require("change" in o and r in (4,34,48,50),"NO_CONDITIONAL")
        a=o["edit"]
        src=span(st,refs,a["basis"])
        v=src["text"]; left=a["before"]; right=a["after"]
        require(type(left)==type(right)==str and left!=right,"EMPTY_CHANGE")
        pos=a.get("offset",v.find(left))
        require(type(pos)==int and 0<=pos<=len(v) and v.startswith(left,pos) and
                ("offset" in a or (v.find(left,pos+1)<0 if s.seed.get("witness") else v.count(left)==1)),"EDIT_POSITION")
        revised=v[:pos]+right+v[pos+len(left):]
        z["variant"]=dict(source=src,offset=pos,revised=revised,restored=stamp(v),fact=False)
    if r==35 and s.seed.get("reader")=="R6":
        z["weighing"]=weigh(s,st,task,o,refs)
    if r==36:
        # Local explanations may share a label. A second crop of the same
        # passage is not another occurrence. Module comparisons retain their own IDs.
        local=[]
        for j,route in enumerate(o["local_routes"]):
            if isinstance(route,str):route=dict(basis=j,explained=route,residual=o["residual"])
            words(route,"explained")
            result=residue(s,route)
            i=route["basis"]
            require(type(i)==int and 0<=i<len(refs),"ROUTE_ORIGIN")
            q=resolve(st,refs[i])
            if q:
                item=dict(edition=q["edition"],begin=q["begin"],end=q["end"])
                require(all(not intersects(item,p["origin"]) for p in local if "edition" in p["origin"]),"OVERLAPPING_RESIDUAL")
            else:
                k=refs[i]["result"]
                owner=st["products"].get(k)
                if owner:require(owner.get("interpretation",{}).get("stop","resolved")=="resolved"
                    and owner.get("fact") is not False,"UNCONFIRMED_ROUTE")
                item=dict(result=k,distinction=text(route["distinction"]))
                require(not any(p["origin"].get("result")==k for p in local),"SAME_RESULT")
            local.append(dict(origin=item,explained=route["explained"],**result))
        if s.seed.get("judgments"):z["overall"]=residue(s,o)
        if o.get("identity"):
            h=o["identity"]
            words(h,"shared","contrast","alternative")
            if "prediction" in h:words(h,"prediction")
            require(h["alternative"]!=h["shared"] and h["contrast"]!=h.get("prediction"),"IDENTITY_BY_LABEL")
        z["local"]=local
        if "comparisons" in o:
            z["comparisons"]=[]
            for h in o["comparisons"]:
                ids=h["routes"]
                require(type(ids)==list and all(type(i)==int and 0<=i<len(local) for i in ids)
                        and len(set(ids))==len(ids)>=2,"COMPARISON_ROUTES")
                words(h,"hypothesis","assessment")
                if "prediction" in h:words(h,"prediction")
                z["comparisons"].append(dict(origins=[stamp(local[i]) for i in ids],
                    hypothesis=h["hypothesis"],assessment=h["assessment"],prediction=h.get("prediction")))
    if r==37:
        trail={k:st["questions"][k] for k in o.get("history",[])}
        require(all(v.get("product") not in st.get("stale",{}) and v.get("product") not in st.get("superseded",{})
                    for v in trail.values()),"QUESTION_REOPEN")
        require(not o.get("proved_by_question"),"QUESTION_NOT_PROOF")
        z["from_questions"]={k:stamp(v) for k,v in trail.items()}
        if s.seed.get("inquiry"):
            inquiry_effects(s,st,o,refs,z,trail)
        elif "reframe" in o:
            q=o["reframe"];words(q,"question","gap","distinguishes")
            require(all(q["question"]!=v["question"] for v in trail.values()),"SAME_QUESTION")
            if q.get("research"):text(q["requires"])
            z["successor"]=dict(question=q["question"],origin=o["residual"],history=list(trail),
                         gap=q["gap"],distinguishes=q["distinguishes"],scope=o["new_scope"])
            if q.get("research"):z["successor"]["requires"]=q["requires"]
        if "positions" in o:
            z["positions"]={}
            for issue,part in o["positions"].items():
                pins=[]
                for i in part["basis"]:
                    require(type(i)==int and 0<=i<len(refs),"POSITION_SOURCE")
                    k=refs[i].get("result")
                    proof=dict(index=i,receipt=stamp(refs[i]))
                    if st["products"].get(k,{}).get("mode")=="locate":
                        where=st["products"][k]["result"]
                        proof["literal"]=dict(needle=where["needle"],matches=len(where["hits"]),
                            areas=where.get("coverage",where.get("windows",[])),qualification=where["claim"])
                        if "extent" in where:proof["literal"]["cumulative"]=where["extent"]
                        require(proof["literal"]["areas"],"SEARCH_EXTENT_MISSING")
                    pins.append(proof)
                require(pins,"NO_ISSUE_BASIS")
                z["positions"][text(issue)]=dict(statement=text(part["claim"]),scope=text(part["limit"]),
                     pins=pins,kind="reader interpretation")
            require(z["positions"],"NO_ISSUE")
        if "proposal" in o:
            h=o["proposal"]
            words(h,"claim")
            for x in ("alternative","prediction","falsifier"):
                if x in h:words(h,x)
            require(h["claim"]!=h.get("alternative") and
                    ("prediction" not in h or h["prediction"]!=h.get("falsifier")),"UNTESTABLE")
            require(h["answers"] in trail and h.get("support"),"NO_LINEAGE")
            require(all(type(i)==int and 0<=i<len(refs) for i in h["support"]),"PROPOSAL_SOURCE")
            z["proposal"]=dict(question=h["answers"],witnesses=[stamp(refs[i]) for i in h["support"]],
                               qualification="candidate",scope=o.get("new_scope",o["extent"]))
    if r==53:
        if s.seed.get("issues"):
            require(o.get("grounds_by_issue",{}).keys()<=o["families"].keys(),"UNKNOWN_ISSUE")
        earlier={}
        old=o.get("previous")
        if old:
            prior=st["products"][old]
            require(prior["row"]==53 and any(q.get("result")==old for q in refs) and
                    prior["scope"]==task["scope"],"UNRELATED_ASSESSMENT")
            earlier=prior["effects"]["families"]
        updated={}
        for name,claim in o["families"].items():
            evidence=o.get("grounds_by_issue",{}).get(name,range(len(refs)) if not old else [])
            require(evidence and all(type(i)==int and 0<=i<len(refs)
                    and refs[i].get("result")!=old for i in evidence),"ISSUE_EVIDENCE")
            updated[name]=dict(claim=claim,basis=[stamp(refs[i]) for i in evidence])
        for name,link in o.get("inherit_issue",{}).items():
            pos=link["basis"]
            require(name in updated and type(pos)==int and pos in o.get("grounds_by_issue",{}).get(name,
                    range(len(refs)) if not old else []),"ISSUE_AXIS")
            origin=refs[pos]["result"]
            if s.seed.get("issues") and refs[pos].get("kind")=="claim":
                record=st["payload"][origin]["claim"]
                from .reading_links import issue_id
                parent=st["products"].get(record.get("parent"),{})
                require(parent.get("row")==37 and parent["side"]=="reading" and
                        origin==issue_id(record["parent"],link["issue"]) and record["name"]==link["issue"] and
                        parent["effects"]["positions"].get(link["issue"])==record["record"]["qualification"]["detail"] and
                        record["record"]["value"]==refs[pos]["text"],"ISSUE_TRANSFER")
                updated[name]["source"]=dict(product=record["parent"],issue=record["name"],claim=origin,
                    bearing=text(link["bearing"]),reading=record["record"]["qualification"]["detail"])
                continue
            p=st["products"][origin]
            require(origin in st["payload"] and p["row"]==37 and link["issue"] in p["effects"].get("positions",{}),"ISSUE_TRANSFER")
            updated[name]["source"]=dict(product=origin,issue=link["issue"],bearing=text(link["bearing"]),
                reading=p["effects"]["positions"][link["issue"]])
        z.update(families={**earlier,**updated},revisited=list(updated),carried=[k for k in earlier if k not in updated])
    if r==55:
        if s.seed.get("judgments") and ("strongest" in o or "priority_review" in o or o.get("refuted")):
            require(o.get("counterexamples"),"NO_COUNTEREXAMPLE")
        candidates=o.get("counterexamples",[])
        if "counterexamples" in o:
            words(o,"conclusion")
            cited=[]
            for case in candidates:
                words(case,"challenge","consequence")
                i=case["basis"]
                require(type(i)==int and 0<=i<len(refs),"ABSTRACT_OBJECTION")
                cited.append(dict(id=refs[i]["result"],claim=case["challenge"],bearing=case["consequence"]))
            if s.seed.get("judgments") and "priority_review" in o:
                require(cited and "strongest" not in o,"PRIORITY_CONFLICT")
                words(o,"priority_review")
            elif cited:
                require(type(o["strongest"])==int and 0<=o["strongest"]<len(cited) and text(o["why"]),"NO_PRIORITY")
            else:require(not o.get("refuted"),"NO_COUNTEREXAMPLE")
            z["challenge"]=dict(scope=o["search"],against=o["conclusion"],observed=cited,
                                strongest=o.get("strongest") if cited else None,strength=o["strength"])
            if s.seed.get("judgments") and "priority_review" in o:z["challenge"]["priority_review"]=o["priority_review"]
    if r==46:
        words(o,"reputation","object_basis")
        require(type(o["weight"])==int and o["weight"]==0,"PRESTIGE_WEIGHT")
    if r in (47,49,52,54,57) and "routes" in o:
        require(o["routes"],"ROUTE_COUNT")
        z["routes"]=[grounds_route(st,refs,a,s) for a in o["routes"]]
    if r in (47,48,54):
        axes={47:("surface","derived","interaction"),48:("preserved","lost","function"),54:("marker","gap","function")}[r]
        if s.seed.get("judgments") and "assessment" in o:
            if r!=48:words(o,axes[0])
            words(o,"assessment",*(k for k in axes if k in o))
            z["assessment"]=dict(statement=o["assessment"],basis=[stamp(a) for a in refs])
        else:words(o,*axes)
    if r==48:
        if "sensitivity" in o:
            # Selection of relevant paths and interpretation of effects stay with the reader.
            tests=[]
            for a in o["sensitivity"]:
                words(a,"impact","link")
                i,j,h=a["variant"],a["path"],a["index"]
                require(all(type(x)==int and x>=0 for x in (i,j,h)) and max(i,j)<len(refs),"SENSITIVITY_REF")
                v,k=refs[i]["result"],refs[j]["result"]
                old=st["payload"][k]; change=st["payload"][v]
                require(old["row"]==30 and change["row"]==34 and change.get("fact") is False,"USE_FIRST_LAYER")
                path=old["effects"]["paths"][h]
                trial=change["effects"]["variant"];source=trial["source"]
                edit=change["interpretation"]["edit"]
                pos=source["begin"]+len(source["text"][:trial["offset"]].encode())
                edge=pos+len(edit["before"].encode())
                same=(source["source"]==path["source"] and source["edition"]==path["edition"] and
                      ((pos<path["end"] and path["begin"]<edge) if pos!=edge else path["begin"]<=pos<=path["end"]))
                if not same:
                    b=a.get("bridge",{})
                    require(b.get("reason") and text(b["original"]) in source["text"] and
                            text(b["route"]) in path["witness"],"NO_PATH_BRIDGE")
                tests.append(dict(variant=v,path=k,index=h,source=stamp(source),original=stamp(path),
                    altered=[pos,edge],revised=stamp(trial["revised"]),direct=same,
                    link=a["link"],impact=a["impact"],bridge=a.get("bridge"),world="conditional"))
            require(tests and o["status"]!="fact","TRIAL_NOT_ORIGINAL")
            z["sensitivity"]=tests
    if r==49:
        words(o,"premise")
        claims=[text(v["effect"]) for v in o["consequences"] if text(v["link"])]
        require(len(claims)==len(set(claims)) and o["premise"] not in claims,"DOUBLE_COUNT")
        z["consequences"]=claims
    if r==51:
        if s.seed.get("issues"):
            for field in ("declaration","unseen","capability"):
                if field in o:text(o[field])
            if "performance" in o:
                notes=o["performance"]
                require(type(notes)==list and notes,"PERFORMANCE_SCOPE")
                z["performance"]=[]
                for note in notes:
                    i=note["basis"]
                    require(type(i)==int and 0<=i<len(refs),"PERFORMANCE_INDEX")
                    key=refs[i]["result"]
                    source=st["payload"].get(key) or st["products"][key]
                    require(source.get("mode")!="externalize","NOT_ACTUAL")
                    words(note,"observed","scope","bearing")
                    z["performance"].append(dict(id=key,origin=stamp(source),ref=stamp(refs[i]),
                        observed=note["observed"],scope=note["scope"],bearing=note["bearing"],
                        qualification="reader assessment"))
            require(type(o.get("demonstration",[]))==list,"DEMONSTRATION")
        else:words(o,"declaration","unseen")
        proof=[]
        for i in (o.get("demonstration",[]) if s.seed.get("issues") else o["demonstration"]):
            require(type(i)==int and 0<=i<len(refs),"DEMONSTRATION")
            k=refs[i]["result"]
            p=st["payload"].get(k,{})
            require(p and p.get("mode")!="externalize" and p.get("fact") is not False,"NOT_ACTUAL")
            if s.seed.get("issues"):require(p.get("mode")!="record","RECORD_NOT_EXECUTION")
            require(p.get("interpretation",{}).get("stop","resolved")=="resolved" and
                    (p.get("mode")!="locate" or p["result"]["hits"]) and
                    (p.get("op")!="return" or any(x["state"]=="RETURNED" for x in p["result"]["ranges"])),"UNOBSERVED")
            proof.append(dict(id=k,digest=stamp(p),kind=p.get("mode",p.get("op","reader"))))
        require(not o.get("demonstrated") or proof,"DECLARATION_ONLY")
        z["demonstration"]=proof
    if r==52:words(o,"complexity","trace")
    if r==54:
        require(not o.get("intent_from_function"),"INTENT")
    if r==56:
        require(o["axes"] and all(text(x) for x in o["axes"].values()),"NO_AXIS")
        if o.get("transfer"):
            require(len(o["axes"])>=2 and text(o["bridge"]),"AXIS_TRANSFER")
            other=o.get("independent",[])
            require(other and all(type(i)==int and 0<=i<len(refs) for i in other),"AXIS_WITHOUT_BASIS")
            z["axis_basis"]=[stamp(refs[i]) for i in other]
    return z
