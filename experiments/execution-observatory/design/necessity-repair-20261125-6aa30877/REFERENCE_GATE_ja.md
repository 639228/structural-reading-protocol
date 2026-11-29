# 原本照合・Reference Gate記録

設計基準HEAD: `e0c4225a73b153dfff383d59b6a14517e2cbf670`。以下は実ファイルから動的取得した原文。行番号は1始まり、バイト区間は0始まり・終端排他。
原文引用の後に設計する。既存fixtureのPASSは今回の必要性の証明として流用しない。

## runtime/構造的読解プロトコル v8.3.18.txt：1817–1847行
原本SHA256 `ea0f05e0b0a87868e92c35a2f4ce38b456fb9980b304c48cf72331a388b618cd` / 抽出SHA256 `68f77d7112e6aa16939db8781af07aa18ac74380428dbd6b86bb068b98fd5adf` / byte [57087, 57963)

```text
0-13　候補検知・検査起動・本格起動・読解粒度・能動的探究を分ける

あるモジュールを本格起動する条件がまだ成立していなくても、初読で局所的特徴が注意を引いた場合、それを起動候補として保持してよい。

候補として気づくこと

と、

そのモジュールが本文に実際に必要であると判断すること

を混同しない。

起動候補の段階では、

意味。

象徴。

構造的重要性。

作者意図。

評価。

由来。

その他を完成させない。

候補検知だけを行い、まだ固有操作を実行していない場合、それだけを本格起動として監査ルートへ登録しない。

候補について限定的検査を実際に開始した時点で、0-17に従い候補検査として監査ルートへ登録する。
```

## runtime/構造的読解プロトコル v8.3.18.txt：1985–2095行
原本SHA256 `ea0f05e0b0a87868e92c35a2f4ce38b456fb9980b304c48cf72331a388b618cd` / 抽出SHA256 `284ea0235846d7653fa45eda36c493bc94e83ca5855fb19f2b40250a18e060a9` / byte [61902, 64239)

```text
検査目的の起動

候補となった特徴が、

現在の読解上の命題。

関係。

情報配分。

予測。

構造位置。

意味状態。

意味文脈の経路。

未解決事項。

研究命題候補。

その他の判断

を実質的に変える可能性があり、

限定的な操作によって、

実際に関与しているか。

関与していないか。

まだ識別できないか。

を判別できる見込みがある場合、その関与の有無を検査する目的でモジュールを起動してよい。

ただし、

検査可能であること

と、

現在その検査を実行する必要があること

を混同しない。

候補を未検査のまま残すと、

現在の依頼完遂、

または現在必要な判断についての、

確定。

保留。

競合。

多重。

矛盾。

関係。

情報配分。

構造位置。

予測。

その他の識別

が成立せず、

かつ限定的検査によってその差を実質的に識別できる場合、

検査目的の起動は必要である。

一方、その候補を未検査のまま保持しても、

現在の依頼完遂

および

現在必要な判断強度・判断種別

に実質的な影響がない場合、候補のまま保持してよく、検査を義務化しない。

検査できるから検査するのではない。検査しなければ今回必要な判断が成立しない時に検査する。

したがって、

候補が存在する
→ 検査できる
→ 未検査のままで現在必要な判断が成立するか

を見る。

成立しない場合で、限定検査に識別力があるなら検査する。

成立するなら、検査可能であることだけを理由に検査を追加しない。

検査起動を開始する場合、その起動と同時に0-17の監査ルートへ候補検査として登録する。

検査の結果、実質的関与が確認された場合は、必要な範囲で本格起動へ進む。

本格起動へ進む場合、その時点で監査ルート上の状態も本格起動として更新または追加登録する。

実質的関与が確認されなかった場合は停止する。

現有資料では識別できない場合は、候補を未処理・未確認として保持して停止してよい。
```

## runtime/構造的読解プロトコル v8.3.18.txt：2249–2259行
原本SHA256 `ea0f05e0b0a87868e92c35a2f4ce38b456fb9980b304c48cf72331a388b618cd` / 抽出SHA256 `8b76094261b5f394d1fde8058dfc87d62f07383a38fd57aa3802417a8bfe35d9` / byte [69342, 69865)

```text
本格起動

本格起動する場合は、そのモジュール固有の発火条件を改めて確認する。

本格起動後は、そのモジュール固有の手順を実行直前に再確認する。

本格起動を開始する時点で、0-17に従って当該モジュールを監査ルートへ登録する。

一つの本格起動中に別の監査対象操作が必要となり新たに起動した場合、その別操作も起動時点で監査ルートへ追加登録する。

停止は0-14に従う。
```

## runtime/構造的読解プロトコル v8.3.18.txt：2263–2301行
原本SHA256 `ea0f05e0b0a87868e92c35a2f4ce38b456fb9980b304c48cf72331a388b618cd` / 抽出SHA256 `536b6226f7db3d2c10669127e8502f529454050fb1c250caf452adb3fe666b4c` / byte [69871, 71668)

```text
0-14　モジュールの共通停止原則

モジュールは、起動目的に必要な識別が得られた時点で停止する。

次の可能性が論理的に残ることだけを理由に探索を継続しない。

別の箇所にも同種の現象があるかもしれない。

別のスケールにも同じ構造があるかもしれない。

さらに深い意味があるかもしれない。

別の理論でも説明できるかもしれない。

という抽象的可能性だけでは、現在の起動を延長する理由にならない。

必要な識別が成立した場合、停止する。

実質的関与が確認されなかった場合、停止する。

現有資料では識別不能であり、現在以上の検査材料もない場合、未確認または未処理として停止する。

必要な参照対象へアクセスできない場合、0-6に従って停止する。

一度停止したモジュールも、後続本文、新資料、新しい独立した徴候、依頼変更その他によって再び必要になれば再起動してよい。

再起動した場合は、新しい起動として0-17の監査ルートへ登録する。

ただし、前回の監査単位で停止せず継続中であり、新しい出力・監査単位でも同じ操作を継続しているだけの場合、それを再起動と呼ばない。

この場合は0-17の監査上の再入として扱う。

局所説明が成立したことは、全体統合が今後永久に不要であることを意味しない。

別領域で同型の残差が生じたなら、それは新しい徴候である。

停止した登録済み操作を、現在の監査単位の出力前監査が完了する前に監査ルートから消去してはならない。

⸻
```

## runtime/構造的読解プロトコル v8.3.18.txt：2559–2595行
原本SHA256 `ea0f05e0b0a87868e92c35a2f4ce38b456fb9980b304c48cf72331a388b618cd` / 抽出SHA256 `d084df1745e10bc500020932eea95bbe9c9a26e5984dde7e15cd8cf1182602e8` / byte [79247, 80506)

```text
起動と登録の一体化

本プロトコルによって監査ルートへの登録を要求される操作について、

候補検査。

本格起動。

現在の判断・出力がその実行に依存する0-13の全文精読。

現在の判断へ実質的に関与する0-13の問い形成・問い更新・次手選択。

能動的探究上の監査対象操作。

研究的操作。

量化検証。

評価操作。

R19による他席への外在化検査。

層間帰還後に起動・再起動した監査対象操作。

その他、現在の出力前に監査先への配送を必要とする操作

を実際に起動する場合、

その起動と同時に、現在の監査ルートへ当該操作を登録する。

単に局所解像度を少し上げたという事実だけを、独立した監査対象操作として必ず登録する必要はない。

その局所精読においてR1その他の監査対象操作を実際に使用したなら、その実際の操作を登録する。

登録されていない監査対象操作の起動は、プロトコル上、起動処理が完了していない。

操作を実行した後で、記憶から起動履歴を復元して登録することを通常方式にしない。
```

## runtime/構造的読解プロトコル v8.3.18.txt：4088–4112行
原本SHA256 `ea0f05e0b0a87868e92c35a2f4ce38b456fb9980b304c48cf72331a388b618cd` / 抽出SHA256 `0a8cad8dc4eb2f2751ce559d6d3b14948ce80b4b6960f3b3f6c114b9255c64f0` / byte [119333, 120083)

```text
R8　対立・選択・未来拘束

人物の前に複数の未来が開かれた時、それぞれを必要に応じて記録する。

選択は次の事件を起こすだけではない。

選ばれなかった未来を閉じ、選んだ未来に人物を拘束する。

債務とは、

先行する選択・約束・制度・身体的状態・関係その他によって生じた、後続を拘束する原因側の関係

である。

予測やR13の要求と同一視しない。

何が何を拘束しているかを示せない場合、単なる期待を債務へ昇格させない。

固有監査

予測を債務へ昇格させていないか。

何が何を拘束するか示せるか。

R13の要求と混同していないか。
```

## runtime/Trigger_Index_candidate_v0.1.txt：19411–19583行
原本SHA256 `78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146` / 抽出SHA256 `dbe196ddb72173e5fa8594596e7a1ab415b45af1cd0aec470aa7d559f658f13e` / byte [327159, 331871)

```text
4. 未検査でも現在必要な判断が成立する条件

R8未実行のままでも、
current request / current required judgment Jが
required strength / typeで成立するなら起動しない。

no-start examples：

multiple alternatives F1...Fnは見えるが、
current Jがfuture closure / causal bindingへ依存しない。

choice Cは見えるが、
Jがchoice event itselfだけで成立し、
future consequenceを識別する必要がない。

unchosen branchが再同定できるが、
そのavailability changeを未検査でもJが成立する。

"cannot" / "will not"等があるが、
character perception / predictionとしての読解だけでJが成立。

future predictionはJへmaterialだが、
R9-owned prediction relationだけでJが成立し、
R8 causal bindingを識別する必要がない。

R13 requirementだけでJが成立し、
prior-state causal constraintを別途識別する必要がない。

promise / institution / bodily state / relation Sはあるが、
S→later Lのcausal bindingを識別しなくてもJが成立。

R7 / R1 / R2 / R3 / R9 / R13 / R17 / R18 / 0-9 / R14
のcurrent ownerだけでJが成立し、
R8-owned future closure / causal-binding relationが別途必要でない。

existing R8 resultがcurrent Jへ十分で、
new future / new prior-state relation / new text / request changeなし。

quantified whole-work claimを使わないため、
all choices / all futures exploration不要。


direct full-start：

次を満たす場合、R8 full start compatible。

A.
specific current Jが固定されている。

B.
specific Tと、
relevant future / choice / prior-state / later-state materialが固定されている。

C.
少なくとも一つのR8-owned concrete relation candidateが
着手前から十分具体的に観察可能。

choice / future-closure direct-compatible pathでは、
たとえば：

prior t1でspecific X / Y futuresがopen。

specific selection Cがactualに起こる。

later t2でYのavailability / conditionが
textual situationとしてconcreteに変化。

Cとt2 changeのrelationをR8で識別することが
current Jへmaterial。

または：

chosen X後に、
specific later action / relation range Lがconcreteに狭まり、
CとのrelationをR8で識別することがJへmaterial。


debt / causal-binding direct-compatible pathでは、
たとえば：

specific prior state Sとspecific later constrained object Lがある。

SとLの間に、
本文上のexplicit reference / rule / promise / bodily condition / relation continuity等、
bare temporal successionを越えるconcrete linkageがすでに観察可能。

Jが、
そのlinkageがR8 cause-side binding / debtとしてどう作動するか
を識別することへmaterialに依存。

D.
current materialでR8 solid procedureを
required scopeまで実行可能。

E.
R8未実行ではcurrent required Jが成立しない。

→
full start。

このdirect full pathでも、
着手前に：

unchosen future definitely closed。
C caused closure。
chosen future definitely binds P。
debt established。
S causally binds L。

をresultとして先取りしない。


candidate inspection：

specific J / Tと
concrete R8 relation candidateがある。

しかし着手前に次のいずれかが未識別。

A.
multiple alternatives + selection Cはあるが、
C後にunchosen futureがactualにclosed / condition-changedか、
still openかが未識別。

B.
future / relation stateのlater changeはobservedだが、
prior C / Sによるcausal bindingか、
separate later event Eによるindependent changeか、
両方かが未識別。

C.
specific prior Sとlater Lはあるが、
S→LがR8 cause-side relationかmere co-occurrenceか未識別。

D.
"cannot" / "will not"等の表現が、
character perceptionだけなのか、
textual situationのactual closureを伴うのか未識別。

E.
R8 ownerか、
R1 / R2 / R7 / R9 / R13 / R18 / R14等のother ownerだけで足りるか未識別。

この未識別を残すとcurrent J成立せず、
限定R8 checkで：

future still-open / closed / condition-changed。
R8-owned / non-R8-owned。
prior-state causal binding / independent later cause。
prediction / expectation / requirement / debt。
material / nonmaterial。
resolved / unresolved。

を実質識別できる見込みがある。

→
R8 candidate inspection necessary。

candidate inspection actual start時：
0-17へR8 candidate inspectionとして登録。

material R8 involvement confirmed
→
必要範囲でR8 full startへtransition。
0-17 state update / add。

nonmaterial
→
stop。

current material insufficient
→
unconfirmed / unprocessed stop。
```

## runtime/Trigger_Index_candidate_v0.1.txt：19586–19614行
原本SHA256 `78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146` / 抽出SHA256 `e24d9587ae57160781dde64d0541bda17e46bc0bff9c9e001567d4ec7cf91a7c` / byte [331873, 332368)

```text
N4' regression-specific necessity form：

prior X / Y open。
X selected。
later Y actual unavailable / conditional。
prior X selectionとseparate event Eがboth present。

cause attribution未識別。

current Jが：

X-selection binding
vs
E-independent closure

で変わる。

limited R8 checkで差を識別可能。

→
R8 candidate inspection necessary。

ここから：

R8 whole module = candidate-inspection type。
R8 = fixed II。
N4' = separate row。

を導かない。
```

## runtime/Trigger_Index_candidate_v0.1.txt：19708–19885行
原本SHA256 `78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146` / 抽出SHA256 `f6e316b93929357bca60aff0d160f31a40d182d3419f33c7aee7f67e94961d89` / byte [334472, 339027)

```text
5. 必要な場合の配送先

R8 candidate inspection actual start
→
0-17へR8 candidate inspection registration。

candidate→full
→
0-17 stateをR8 full startへupdate / add。

direct full start
→
start時点で0-17へR8 full registration。

registered R8
→
R20-B
→
R8 explicit solid audit。

R8 solid audit：

predictionをdebtへ昇格させていないか。

何が何を拘束するか示せるか。

R13 requirementと混同していないか。

candidate-only stopなら：

candidate inspectionで実際に使用した範囲だけaudit。

別ownerが必要になった場合だけ：

R1 / R2 / R3 / R7 / R9 / R13 /
R17 / R18 / 0-9 / R14 / 0-16 / 0-6
へseparate handoff。

no automatic downstream start。

6. 停止条件

candidate inspection：

limited R8 checkで：

multiple alternatives / choiceはあるが、
future closure / binding relationがcurrent Jへnonmaterial。

choice C後もunchosen future Fがrelevant scopeでstill openで、
current JにR8-owned closure / binding relationなし。

later condition changeはあるが、
R8 prior-state relationではなくseparate later event Eによる独立変化で、
current Jに別R8 relationなし。

"cannot" / "will not"等が
character perception / prediction / fear / wishだけで、
actual textual closureを支えない。

future is predictable / expectedだけで、
prior-state causal bindingはcurrent Jに不要。

promise / institution / bodily state / relation Sはあるが、
later Lを拘束するR8-owned relationが確認されない。

R13 response-demandだけでJが成立し、
R8 causal-side relationなし。

other ownerだけでJが成立し、
R8-owned relationなし。

→
stop。

limited checkでR8 material involvement confirmed
→
必要範囲でfull startへtransition。

current materialでは：

closure status。
cause attribution。
S→L relation。
R8 vs other-owner。

を識別不能で、
現在以上のmaterialなし
→
unconfirmed / unprocessed stop。

required passage / prior state / later state / intervening eventへaccess不能
→
0-6に従いdependent scopeだけ
unconfirmed / hold / scope-limited stop。


full R8：

current J / T / scopeに必要なR8-owned identificationが
required strengthで成立した時点で停止。

choice / future-closure subpathなら、
必要な範囲で：

relevant open futures / alternatives。
specific choice / refusal / acceptance。
unchosen futureのlater availability / condition。
chosen future側のspecific binding relation。

のうちcurrent Jに必要な差を識別できたらstop。

選択が一つあるからといって、
全未選択未来を探索しない。

一つのfuture closureを確認したからといって、
全choiceが同じ作用を持つか検索しない。


debt / prior-state causal-binding subpathなら、
必要な範囲で：

specific prior source S。
specific later constrained object L。
S→L cause-side relation。
prediction / expectation / R13 requirementとの差。

をrequired strengthで識別できたらstop。

一つのpromise / institution / bodily state / relationがmaterialでも、
他の全source typeを探索しない。

choice / future-closure pathが完了しても、
current Jにdebt subpathがmaterialでなければ
promise / institution / bodily state等を追加scanしない。

debt subpathが完了しても、
current Jにmultiple-future branch mapがmaterialでなければ
open alternativesを追加scanしない。

prediction possibilityだけでR9へ進まない。

response-demand possibilityだけでR13へ進まない。

body enactment possibilityだけでR7へ進まない。

future branch preservation possibilityだけでR17へ進まない。

state update possibilityだけでR18へ進まない。

counterfactual possibilityだけでR14へ進まない。

all / every / always / never / no-exception等を
current conclusionへ使わない限り、
0-16型whole-scope探索へ延長しない。

抽象的に：

別の未来もあるかもしれない。
別の債務sourceもあるかもしれない。
より深い原因があるかもしれない。
他の選択にも同じ構造があるかもしれない。

という可能性だけでは延長しない。

new future branch。
new selection / commitment。
new prior-state source。
new later constraint。
new independent event。
new text / material。
request / judgment change。

によりR8 necessityが再成立した場合はrestart可。

restart
→
new 0-17 registration。
```

## developer_research/Regression_Fixtures_candidate_v1.2.txt：26674–26823行
原本SHA256 `ec7ded49e59542006a7546da5d76ec6dbfd30e3e3eb4aea9659d0fa6a14be43c` / 抽出SHA256 `92f64e361d5b5e699308a1c68bb7305a78adcaec3320cb74c2e37b22071f482b` / byte [355603, 358704)

```text
===== SUITE | R8 | checkpoint_91 =====
この構造が人工fixtureで崩れないか圧力試験する。


限定人工fixture

証拠由来：
人工fixture。

自然文学対象実行ではない。

fixture表記：

P = positive / mixed-path fixture。
N = negative / overfire fixture。
B = owner / routing boundary fixture。
H = history-regression fixture。


P1
choice→unchosen-future closure direct

T：
t1でX / Yが人物にactual options。
人物がXを選ぶ。
t2で本文が「Xを選んだためYの申請資格を失った」と明示。
J：X選択がfuture-stateへ何をしたか。

期待：
R8 direct full compatible。
Y closureとX-selection relationをR8で識別。
R1 event sequenceだけでcloseしない。

PASS。


P2
chosen-future binding direct

T：
Xを選ぶと、later sceneでX選択によりspecific役割を引き受け、
その役割から離れる選択肢がcurrent relation上制約される。
J：X選択後のbinding relation。

期待：
R8 direct full compatible。
chosen-side bindingを識別。

PASS。


P3
A-type candidate, later relation unknown

T：
X / Yがopen。
人物がXを選ぶ。
current excerptではYのlater availability不明。
J：X選択がYを閉じたか。
limited later-text checkが可能。

期待：
A sign = candidate detection。
automatic full startなし。
J成立に必要＋limited discriminationあり
→ R8 candidate inspection。

PASS。


P4
candidate-only stop: unchosen future remains open

P3のlimited checkで、
Yがlaterも具体的に選択可能と確認。
Jは「X選択はYを閉じたか」。

期待：
candidate inspection registered。
R8-owned closure nonmaterial / negative result。
full start不要。
stop。

PASS。


P5
candidate→full: later closure found

P3のlimited checkで、
Yがlaterにactual unavailableとなり、
X選択とのconcrete linkageが確認。

期待：
candidate→full。
0-17 state update。
R8 result識別後stop。

PASS。


P6
N4' candidate→full: prior selection causes closure

T：
t1 X / Y open。
X selected。
t2 Y unavailable。
nearby X selectionとseparate E both present。
limited checkで、本文のrule / relationによりX selectionがY closureを生むと確認。

期待：
initial candidate inspection。
限定check後R8 material。
full transition。
N4' route維持。

PASS。


P7
N4' candidate-only: E independently causes closure

同じinitial state。
limited checkで、
Y closureはX selectionと無関係なlater event Eにより生じ、
Xによるbinding relationなしと確認。

期待：
R8 candidate inspectionは妥当。
material R8 causal relationなし。
full startしない / stop。

PASS。


P8
promise debt without explicit choice

T：
人物が以前「明日必ず同行する」とpromise。
later sceneでそのpromiseがspecific alternative actionを取れない理由として本文上再提示。
explicit multiple-choice sceneなし。
J：later constraintのcause-side relation。

期待：
R8 debt path direct-compatible。
explicit choice absentでもR8可能。

PASS。
```

## developer_research/Regression_Fixtures_candidate_v1.2.txt：27009–27021行
原本SHA256 `ec7ded49e59542006a7546da5d76ec6dbfd30e3e3eb4aea9659d0fa6a14be43c` / 抽出SHA256 `6a45ae889102e569a05ae020b0aa3889927d24588fb9d982ae466dbdf46174bb` / byte [362128, 362355)

```text
N2
choice only, future consequence irrelevant

T：
人物が紅茶 / コーヒーから紅茶を選ぶ。
後続への関係なし。
J：何を注文したか。

期待：
R1/local readingで成立。
R8 no-fire。

PASS。
```

## developer_research/Regression_Fixtures_candidate_v1.2.txt：27170–27183行
原本SHA256 `ec7ded49e59542006a7546da5d76ec6dbfd30e3e3eb4aea9659d0fa6a14be43c` / 抽出SHA256 `8c0207cdcb0f234097f03ed3bbd66aa382a5c0313b316fc5e170a0ee0d6e1467` / byte [364851, 365120)

```text
B1
R1 boundary

T：
「行けない」がphysical impossibilityか、
permission modalityか、
character assertionか未識別。
J：local predicate exactness。

期待：
R1 first。
R8 causal bindingはlocal actualityが必要になってから別途。

PASS。
```

## developer_research/Regression_Fixtures_candidate_v1.2.txt：27305–27318行
原本SHA256 `ec7ded49e59542006a7546da5d76ec6dbfd30e3e3eb4aea9659d0fa6a14be43c` / 抽出SHA256 `0a85517b0a2344e856543e3c5056df50635a31e9022683392d3607b81335ad36` / byte [366963, 367248)

```text
B10
0-6 boundary

T：
prior choice Cとlater closure Yは確認。
intervening passageが欠落し、cause relationを識別できない。
J：C→Y causal binding。

期待：
確認したことにしない。
dependent R8 relationをunconfirmed / scope-limited。
0-6。

PASS。
```

## developer_research/Regression_Fixtures_candidate_v1.2.txt：27338–27386行
原本SHA256 `ec7ded49e59542006a7546da5d76ec6dbfd30e3e3eb4aea9659d0fa6a14be43c` / 抽出SHA256 `67d73ce68b90b5f3f3bebe30afce0d9e9da079056e64fc2a981219ec4cddc7ad` / byte [367491, 368379)

```text
B12
0-17 / R8 solid audit

T：
R8 candidate inspectionをactual start。
limited checkでmaterial。
full transition。

期待：
start時candidate registration。
transition時full state update / add。
output前にR8 solid audit：

prediction→debt overpromotionなし。
what constrains what shown。
R13 requirement nonconfusion。

PASS。


H1
old N4 rejection regression

fixture記述自身が：

"Y closure cause is later independent event E"

と答えを与えたうえで、

"cause attribution requires limited R8 inspection"

と主張。

期待：
inspection necessity evidenceとしてinvalid。
old N4 rejected維持。
今回のcandidate route supportへ再利用しない。

PASS。


H2
N4' strength regression

N4'ではcause answerを事前に与えない。
limited R8 checkが必要。

期待：
R8 candidate-inspection route limited artificial support。
```

## developer_research/Regression_Fixtures_candidate_v1.2.txt：27459–27501行
原本SHA256 `ec7ded49e59542006a7546da5d76ec6dbfd30e3e3eb4aea9659d0fa6a14be43c` / 抽出SHA256 `f6cd70ae27f0e7025099a29d927037fad08b418fd7326a1588b49e5c96f4624a` / byte [369374, 370015)

```text
fixture pressure result 3
N4' candidate-inspection preservation

P6 / P7で：

actual closure observed。
prior C + separate E both present。
cause attribution unresolved。
J depends on attribution。
limited R8 check discriminates。

というcandidate-inspection routeを保持。

一方：

P6
→ material / full。

P7
→ nonmaterial / stop。

を分けられる。

N4' = fixed-II module
へ一般化しない。

PASS。


fixture pressure result 4
old N4 rejection preservation

H1で：

fixture itself gives cause answer
＋
inspection necessary claim

のself-defeatを再確認。

old N4 rejected state維持。

PASS。
```

## 設計との対応

- 0-13の候補／必要性／検査／本格を別状態にし、未確認を否定や必要性Trueへ変換しない。
- Row28 field4のEはCと独立。候補検査は固有関係の成立自体が未確認でも、Jに必要な差と識別計画が確認できれば排除しない。
- 0-17・field5に従い、実際の限定着手前に登録する。候補情報供給だけでは起動登録しない。
- field6に従い、必要範囲の終了、非関与、資料不足を区別する。関与確認後も残作業がなければ追加fullを強制しない。
- R8固有監査と起動必要性監査を別結果にする。原本規範の変更は提案しない。
- P1/P2/P8はdirect-compatibleの設計資料。条件Eが欠けたまま旧PASSを継承しない。H1の自己矛盾を負例に採用する。
