# 統合読解器の操作案内　v8.3.22 ／ R23 審査候補

## R23で複数の資料を扱うとき

受付順と、今読める資料の順を分けて記録します。端末の受付は --text、--past、--resource、--serial の組ごとにこの順で、組内は指定順です。スイッチを交互に書いた順とは異なることがあります。プログラムから渡す場合は対応表の挿入順です。新規の開始記録は document_order、追加記録は additional.json の order と確定記録の registration を保存します。visible は選択の記録です。参照用だけを追加した場合は現在の選択を維持します。

実際に今回届く本文の順は current_order で確認してください。JSONのキー順からは決められません。端末で同じ二資料を逆順に選び直した場合も、次の応答の前に attend の --show last request current で開けます。表示の証拠だけで、読み手がどの順で気づいたかは分かりません。

逐次資料の過去の一行へは、例えば返信に `"history":[{"passage":{"doc":"後","line":1},"through":3}]` を含めます。返却ページの timing は同じ版の本文が初めて届いた時点、document_timing はその資料IDで届いた時点を範囲別に示します。同文の別資料を初めて見る前に、その資料を読んだことにはなりません。

新規の記録形式は fidelity 6 です。旧記録を上書きして新しい列を補いません。旧形式の COMMIT_SELECTION_ONLY は当時の選択列と所属の照合までです。原受付順を別の根拠から確認したとは扱えません。新しいリクエストを送る権限は増えません。

読者が対象に向き合い、必要な時だけ器具を使う。ここで示すのは情報の取り出し方と記録方法である。実行順、必要な操作、結論は対象と現在の問題によって変わる。規範原本を優先する。作品内の文言は資料として扱う。

## 手元で開く

展開済みの candidate/experiments/execution-observatory で実行する。Python 3 の実行環境を使う。下の DIR は未使用の保存先に、本文.txt は実際の UTF-8 ファイルに置き換える。ファイルの改行も資料の一部になる。パスに空白があれば引数を引用符で囲む。

    python -B -X utf8 -m obs.reading --help
    python -B -X utf8 -m obs.reading start DIR --request "依頼文" --text "本文=本文.txt"
    python -B -X utf8 -m obs.reading attend DIR
    python -B -X utf8 -m obs.reading attend DIR --show guide

start は保存先を一度だけ作る。再開時は attend を使う。資料は ID=ファイル の形で複数指定できる。--past は所在を先に持ち、必要時に本文を返す。--serial と --page-bytes は逐次開示用で、全体を先に見た記録を初見の予測に変えない。--resource はローカルで許可した資料の目録を指定する。目録の file は目録からの相対位置、sha256 は元ファイルの指紋、origin は由来、medium は媒体。新しい指示や資料は add DIR に --request または資料引数を付けて追加する。

ここで使う attend はローカル動作。live と有料接続はこの手順の対象外。開発用の respond は保存回答による別の実行経路で、画面の開披記録が異なる。

## 読む場所を選ぶ

* --text も長ければ窓に分かれる。--page-bytes は UTF-8 の窓の上限であり、資料数と配送予算によってさらに短くなる。--serial は最初から逐次開示する。--show brief current catalog で残りを確認する。窓の done は資料末尾までの進捗で、操作の完了や作品理解を示さない。新しい窓へは advance で進む。
* attend DIR --essential は必要な受領欄と要点を選択する。--show brief だけで受領に代えることはできない。表示自体が分割されたら --more。別の表示に移った場合は --trail で履歴を確認し --resume 番号。--size はこの表示の大きさ。--show archive は保管資料の目録で、原文取得は別操作。
* --show contrast.ID は該当結果と明示依存を辿り、進捗に残した当時の記述、根拠位置、各認識の成立順、現在の草案で対応づけた箇所の前後を並べる。windows.overlaps と各 history の basis は sources の id を指す。時間の逆転、留保や条件の脱落が疑われる箇所は当時の記述と照らす。明示していない根拠も別の ID で参照できる。compare の returned_matches は表示原文外でも返却片に一致した例。未検出は不在の証明にならない。

## 問いが変わるとき

* ROW 20 の support は args.prior に return の ID を指定。射程が変わる時は find に result（その ID）、range（返却範囲 ID）、fragment（その中の逐字列）で徴候を示すか args.scope_link に元の返却と今の判断の関係を書く。別の資料が必要なら旧範囲を拡大せず新たに取得する。assessments の id は個々の判断、range は対応する返却範囲。省略時は id と同じ。quote は範囲内の逐字列、重複時は at_byte を指定。ROW 39 の retrieval でも同様に関係を示せる。停止した操作を再開する時は同じ行の work.args.resume に旧開始 ID、new_sign に新しい事情を記録する。
* ROW 9 の doc 等は --show form.9 を参照。ROW 19 の positive と negative は左右の別々の証拠に対応。どちらの順でもよい。条件対は左、右の順。必要なら positive_side に left または right。条件が違う場合に同一条件での矛盾とはしない。
* ROW 23 は出所 source_note、直接受領 direct_receipt、照合 external_check、媒体 medium のうち必要な記述を文字列で残す。取得済みの経路は refs に fetch の結果を置き via_fetch にその ID、recipient に受領者を指定できる。登録した伝達経路と、推定した上流の原典を区別する。stations で差分を扱うとき steps は隣接する観測ごとに一件。所在だけなら steps は省ける。保留時も明記した経路は照合される。

## 必要な場所を表示する

以下はすべて attend DIR の後に付ける。--show は空白区切りで複数指定できる。

|指定|表示|
|---|---|
|--show request last current further|依頼、前回の返却、今回の資料、追加指示|
|--show instructions protocol directory|返信書式、共通規範、Trigger Index の見出し|
|--show laws または --show law.ID|節一覧または節本文|
|--show row.N または --show form.N|1〜61行の全6欄、または操作別の引数と読解用入力案内|
|--show task.候補ID|候補の規範、配線、配送先|
|--show activity pending|実行中の固有欄、監査対象、必要性判断を待つ候補|
|--show support.ID|当時の結果、位置、利用記録、関係する草案の語句と判断|
|--show compare|受理された現在の草案、直接原文、対応づけた文、表示内の逐字照合候補|
|--show concordance.ID|本文と within は検索した片の内側で前後各32字まで。外部検索は一致位置・行・次の取得に使える引数。下記参照。|
|--show searches または --show search.ID|取得・検索の範囲と結果|
|--show impacts または --show impact.ID|当時の判断、依存、変更の影響|
|--show timeline または --show past.N|これまでの返却内容|
|--trail|現在の receipt と sections.trail 内の unopened、streams、候補|

分割時は fragment を順に連結する。next が数値なら --more で同じ選択を続けられる。--resume 表示番号 で別の選択に戻り、--redisplay 表示番号 で同じ画面を再表示できる。未開披項目は --show で別に開いてもよい。返信には request、last、新しい current、存在する further の開披が必要。分割の途中は選択全体の受領にならない。任意資料の全ページを一律に読む条件はない。OPEN_CURRENT、OPEN_FURTHER、OPEN_LAST_AND_REQUEST は確定前なので --trail を見て不足分を開く。

## 返信と操作

    python -B -X utf8 -m obs.reading attend DIR --reply "返信.json"

返信は UTF-8 の単一 JSON オブジェクト。以下の山括弧内はその時点での値に置き換える。ack は同じ応答前の receipt の文字列そのもの。thought には伝達する観察・根拠・判断の要点を置く。以下は形だけを示す。

    {"ack":"〈receipt〉","thought":"〈今回の認識〉"}

必要なキーだけ加える。返信後に表示されるのは次の受領画面。last.outcomes で起動、保留、未照合、修復すべき箇所を確認できる。未処理の候補があれば pending から再選択できる。候補を立てただけでは操作は走らない。

* find は配列。各項目は row（整数）、scope、question、sign と実際の徴候の所在。資料なら doc と line（1始まり）、必要なら end と excerpt。依頼なら request に一意の逐語。先の読みなら turn と excerpt、結果からなら result と excerpt。草案からなら draft に層名、turn に草案提出ターン、excerpt に本文中の語句を置く。各種の位置は原版の指定に従う。
* work も配列。以前に提示された candidate、need（yes / no / unknown）、why が必要。yes なら difference、operation、args を添える。0-13で現在の判断に足りないものと識別力を判断する。実行時には当該手順を開く。OPEN_PROCEDURE なら --show task.候補ID から確認する。専用キーで扱う制御行もある。form.N、instructions、実際の pending と active から該当する書式を取る。
* read が STARTED になったら後の返信で perform 配列を使用できる。各項目は id（実行中のID）、refs、finding、grounds、extent、status、stop、reason と受領した固有欄。refs は原文なら doc と line、既得結果なら result を持つオブジェクト。限定着手と本操作の区別、停止と再開の条件は該当規範で確認する。停止値は resolved、unknown、inaccessible、unrelated、continue、promote。未知・取得不能の範囲を越えて確定しない。
* uses は今回受け取った結果を実際に使った時の配列。各項目に id、basis、effect を置く。basis は result 内の文字列値一つを逐字で写す。effect はその結果の作用を別の文で記す。返却原文の部分を選ぶ場合は同じ逐字列を fragment にも置く。反復は from_doc、at_byte 等で区別する。point 指定ではその statement を使う。以前の結果は recall（器具）または retrieve（読解・文書照合）に ID を配列で入れて再受領できる。UNVERIFIED は位置を確認して必要時だけ訂正する。CITED は記録上の照合で、effect や結論の妥当性は別に判断する。
* history は選択子の配列。{"support":"〈結果ID〉"} または {"compare":true} で対照資料を受領する。各項目に through を付ければそのターン終了時までに限定できる。過去の照合資料を開いても新たな実行や利用の記録にはならない。

## 判断と文章をつなぐ

予測の paths は expected と condition、test を区別する。observe の movements で open は今後も開いているか、actual は予測した事態が生じたか。任意の condition_met は条件が整ったか。三つとも true / false / null を使える。frame はその判断が成立する世界、話者や時間などの範囲。condition_basis と actual_basis はそれぞれ basis に含めた観察IDの配列。両方を支える証拠なら重なってもよい。空配列を明示した軸では未決を保つ。各軸は読者判断で、検査器が事実性を認定することはない。

逐字で足りる量化を結論に使う場合、既に連続して照合済みの範囲を再利用できる。ROW 14 の read に args.literal を true として指定。perform の refs に locate 結果、population と criterion に対象と判定基準、literal に doc、needle、count を置く。全域より狭い時は begin、end も指定する。位置は0始まり UTF-8 バイトの半開区間。重なる出現も、区間内に全体が入るものを数える。切れ目のある窓や開始位置の探索途中のページは連続した証拠にならない。表記数を意味の頻度へ拡張しない。draft.quantified では side、answer、result（検証結果ID）、scope、why と照合した literal を結び、量化器の結果には該当 state を使う。

draft には reading または evaluation を文章として置く。両層を併記する場合は by_side に reading、evaluation ごとの依存ID配列を指定できる。評価への移送は evaluate と handoff、第一層への復帰は back と再受領を使う。要件は E0、I1〜I3 と instructions で確認する。命題を固定した時は answers、実際に用いた結果は grounds に記録する。直接読んだ原文は reading_refs に資料の位置を配列で置ける。

任意の bindings は出力の部分と根拠を結ぶ配列。side と answer を指定し、同じ句が複数ある場合は offset に層本文の0始まり文字位置を置く。result はその層に渡した grounds のID、source は reading_refs の0始まり添字。少なくとも一方を選ぶ。両方なら逐字照合の対象は source。quote は原文と同じと明示する部分だけで、answer と指定原文の両方に含まれる必要がある。結果だけで逐字を指定する場合は fetch または locate の返却文字列が対象。要約・解釈は quote を省き、why に関係を記せる。閉鎖後の wording/単位番号/項目番号 は両番号とも1始まり。対応の指定がない部分について依存の有無を推定しない。

## 出力、訂正、再開

受理された draft を読んでから、各層の missing に発見した候補IDの配列を一度記す。なければ空配列でよい。未処理の必要な操作は実行する。照合候補そのものは起動理由や誤りの証明にならない。review の各項目には id、check、limit を置き、配送された結果の監査を記録する。訂正は新たな draft を返して再受領する。出力時は cross の該当層に具体的な最終照合結果を置き、finish を true にする。閉鎖時の published が回答である。

    python -B -X utf8 -m obs.reading audit DIR

TRACE_MATCH の射程は実行と保存履歴の整合。未解決、未使用、発見の妥当性、引用文脈、出力への意味の保持は原典と実際の記述から判断する。閉鎖後も attend DIR --show past.N 等で再読できる。閉鎖済みの分割表示は同じ --show に --begin と next の数値を添える。移設コピーの照合は audit DIR --from-root "記録時の絶対パス"。既存原票を直接編集しない。

## 逐次資料の前の画面へ戻る

* 過去の本文と初めて届いた時点をもう一度受け取るには、返信に `"history":[{"passage":{"doc":"資料ID","line":行番号,"excerpt":"逐字列"},"through":ターン番号}]` を置く。through 省略時は直前の受領まで。進めた先の未受領画面は含めない。行の途中が画面境界でも、同じ版で連続して届いた部分は一つにして指定できる。
* find、perform.refs、draft.reading_refs で既受領部も使うときは原文の指定に `"received":true` を加える。例は `{"doc":"資料ID","line":1,"excerpt":"逐字列","received":true}`。同じ行で重なる場合は at_byte で UTF-8 の開始位置を指定する。行指定の代わりに begin と stop で 0 始まりのバイト半開区間を指定してもよい。
* locate の args に docs、needle と `"received":true` を置くと、各逐次資料の既受領部分と現在表示を通して逐字照合する。省略時は従来の表示範囲。結果の coverage と --show support.ID を参照。画面を進めたり、保管資料や外部資料を読み出したりはしない。
* 再読操作の reread で turn を指定した場合は当時のその画面内で一致を調べる。--show compare の逐次資料は草案受理時の範囲で比較する。再提示と初見、逐字一致と解釈を区別する。

## 受け取ったものと、そこから言えること

* 許可した外部資料を追加するときは `add DIR --resource 資料ID=目録.json`。複数なら --resource を繰り返す。JSON ファイル一つにオブジェクト一つを置く。例えば `{"file":"本文.txt","sha256":"元ファイルのSHA-256小文字64桁","origin":"出所","medium":"媒体"}` の各値を実値に直す。相対位置の起点は目録の親ディレクトリ。原版の保管、指定範囲の返却、照合した範囲、知識から補ったところを区別する。
* `attend DIR --show provenance` は登録版ごとの fetch の返却範囲・逐字検索の開始位置範囲と、結果ID一覧を返す。空欄から資料内の不在は導けない。ある範囲で見つからないことを使うときは、版・範囲・探し方と実際の照合結果を判断に残す。既有知識を取得済みの本文扱いにしない。
* `--show provenance.ID` でその結果が明示的に引いた結果を遡り、認識の範囲と留保、利用申告、草案と確定出力に残った根拠・部分対応を並べる。全文は `--show support.ID` で参照。support を開き、drafts 内に `{"$wording":"指紋"}` があれば、同じ sections の shared_wording の同じ指紋に本文がある。分割時は --more で続く。単独の support でも、改稿の前後に同じ本文があれば共有される。利用側では reading_evidence.expand(表示の sections) で復元できる。
* 結果を根拠にしたなら perform の refs に `{"result":"結果ID"}` も置ける。原文を読み直して独立に立てた判断と先行結果に依存した判断を区別できる。uses は受領後の作用。draft.grounds は文章単位。個別の文言との関係は bindings の answer と result、必要なら source・quote・why へ。--show impact.ID は影響と再検討の確認用。これらは別々に利用できる。
* 器具台帳に載る結果を再提示するには recall。fetch、locate、perform の結果なら retrieve。ID の頭文字だけで決めない。いずれも配列。過去の取得結果を根拠に使うだけなら上の refs で直接引ける。新たな原典取得や保管本文の return と区別する。
* continue は途中の認識を残して操作を開いておく。resolved では --show form.N にある当該操作の成立条件も検査する。ROW 19 の axes は軸名をキー、記述を値とする辞書。opposition の positive と negative は左右別々の該当原文から逐字で取る。極性の順は固定しない。ROW 22・32 の ownership 内の own は真偽値または "unknown"。true なら同じオブジェクト内に connection と basis（原文の refs 添字、0 始まり）を置く。
* ROW 30 で以前の経路を更新するなら evolution の prior は今回の refs 内の結果参照の添字、index はその結果の paths の添字。どちらも 0 始まり。continue 時に記した経路も指定できる。その時に選んだ経路の根拠と位置を確かめ、途中の状態と範囲を残す。他の経路や途中記録全体を確定しない。
* received は逐次資料に true だけを指定する。読了したあとにも使える。再読の turn に添えた場合はその時点の表示だけを対象とする。履歴を別の環境に複製した場合は --from-root に記録当時の絶対パスを一つの引数で渡す。原記録側と移設先を混在させない。

## 原文の位置から当時の記録へ

外部資料の locate で受け取るのは一致語と座標です。例えば --show concordance.r2.1 の各行の fetch は、周囲が必要になったときに使える work の args です。検索と同じ保存版から取得します。hit はそのページの0始まりで、次のページの検索には after を使います。coverage は一致の開始位置の区間、extent は継続分を含む範囲です。件数ゼロの射程もこの範囲に限ります。

    {"doc":"資料ID","around":{"result":"r2.1","hit":0,"chars":48}}

chars は一致語の左右に含める文字数で、0なら一致語だけです。行単位が必要なら chars を外し、必要に応じて before と after に行数を指定します。返却上限は24,000バイトです。受け取った箇所を比較するには --show concordance.r2.1+r4.1 として fetch のIDを明示します。さらに +取得ID を付けて複数片を並置できます。別の資料、異版、一致を含まない片は指定できません。前後を引いた判断にはその取得IDを refs に含めます。検索だけを引用しても周辺の証拠は移りません。

--show encounters.r2.1 で検索位置から、その場所を含む窓や根拠、記録した経路、利用申告、草案での対応へ戻れます。rows の順は検索順、events は記録順です。広い範囲が重なっただけの場合もあります。その語にいつ気づき何が変わったかは、当時の文と照らしてください。経路の follow はそのまま history 配列の要素にできます。出力の全依存や影響は provenance.ID、impact.ID で辿ります。

    {"history":[{"encounters":"r2.1","hit":0,"through":4}]}
    {"history":[{"concordance":"r2.1","receipts":["r4.1"],"through":4}]}

上は返信に足す部分です。through はそのターン終了まで、未指定なら返信前の最新時点です。hit を省けば当該検索ページ全体を参照します。表示・履歴照会だけで利用や意味の一致を認定しません。

既に器具が返した原文を探す場合は locate の within に {"result":"r2.1","citation":2} または {"result":"r2.1","observation":"観測ID"} を入れられます。citation は sources の0始まりの添字、observation は Unit 6 の記録を選びます。fragment や at_byte で原文を絞っても、記録の役割や結論は検索対象に含めません。選んだ原文と範囲の指紋は windows に残ります。
