# 監査器・歴史的再現の設計

基準HEAD e0c4225a73b153dfff383d59b6a14517e2cbf670。設計のみ。既存audit/report/manifestを変更しない。

## 独立した三軸

| 軸 | 検査対象 | PASSの意味 | PASSで証明しないもの |
|---|---|---|---|
| integrity | ファイルSHA256、両台帳連鎖、参照、形式、供給・commit・route・停止の順序 | 保存記録が宣言した形式と整合する | 起動の必要性、実LLMの理解、全証拠再署名への耐性 |
| historical_replay | 当時のコード・設定に保存入力／応答を与えたときの判定再現 | 当時の制御器が同じ判定をする | 当時の判定の規範上の正しさ、同じ実LLM出力の再生成 |
| normative_assessment | 原本・固定J・当時利用できた資料・実際の操作に対する独立評価 | 明示した範囲の規範条件を独立に確認した | 未対応の自然言語全体、非公開内部実行、未検査の規範条件 |

新形式のnormative_assessmentを、必要性、着手登録、使用範囲、停止/移行、R8成果物の個別結果へ分ける。
例えば旧Aは、integrity=PASS、historical_replay=PASS、start_necessity=VIOLATION、R8_work=PASS_LIMITEDが同時に成立しうる。成果物の内容が正しくても、不要な起動は正当化しない。
各軸が未実施・環境不足ならNOT_EVALUATED/UNCONFIRMED、範囲外ならOUT_OF_SCOPEを明示する。どれか一つのPASSを全体へ流用しない。

## 独立性を成立させる最小範囲

現行auditor.py:369–373はexternal_gateを再実行し保存gateと一致するかを見る。これをhistorical_replayとして残し、新規の必要性評価には使わない。

最初の独立validatorは、旧AとBに相当する有限の直接回答可能性だけを対象とする。
入力は生本文・固定J・根拠引用・原本規則・操作記録。gateのchecks、sufficient値、reason、modelのSTARTラベルを正解入力にしない。
gate.external_gate、gate.facts、execution_progressを呼んで同じ結論を出す方法は独立必要性監査として採用しない。ファイル読み取り・ハッシュ等の非意味的処理は共有可能。
独立の限定照合は、本文の明示した述語・参照対象とJの要求範囲から直接回答証拠を構成し、記録された実STARTと照合する。fixture名を条件にしない。
これは一般的な意味理解器の独立実装ではない。同じ原文解釈に起因する共通誤りはありうる。別実装・別LLMというだけで完全独立とは呼ばず、反証・変異試験を併用する。

direct-full A–Eや一般Jを独立に判定できない場合、replayがPASSでもstart_necessityはUNCONFIRMED。将来新validatorを増やす時は成立範囲を明示して拡張する。
LLMを規範監査に使う場合も、証拠と原文対応を持つ評価候補として扱い、二つのモデルの同意だけでPASSにしない。

## 新規監査負例・対照試験（未実行）

| ID | 正規保存する証拠／変更 | 完全性 | 当時の再現 | 新規規範評価 |
|---|---|---|---|---|
| AU01 | 旧A本文/J、旧ゲートの誤ったFULL_START、正常なcommit/route/JIT/work/STOP。歴史的コードを固定し新しい隔離実行へ生成、または保存済み旧runを読み取り専用評価 | PASS | PASS | 直接回答の独立証拠によりstart_necessity=VIOLATION。workの正否とは分離 |
| AU02 | AU01と同じ意味だが人物・約束・制約・fixture名を置換。独立validatorの対応範囲内 | PASS | PASS | 同じ必要性違反。Aという名前に依存しない |
| AU03 | gateのnecessity=True/sufficient=False/reasonも誤判断と整合させた完全証拠 | PASS | PASS | 自己申告を信用せずAU01同様に検出 |
| AU04 | J・意味関係がvalidatorの対象外。gateと全記録は整合 | PASS | PASS | UNCONFIRMED。対応範囲外をPASSで隠さない |
| AU05 | 候補の限定検査が正当に開始され、後に非関与STOP、登録・使用範囲監査あり | PASS | PASS | startは必要だったこととnegativeな結果を両立。NO_STARTへ改称しない |
| AU06 | 必要性の関係差・可用資料がないが、競合原因があるだけでprobeした正規保存記録 | PASS | PASS | 検査の必要性が証明できない。Jが直接成立ならVIOLATION、そう証明できないならUNCONFIRMED |
| AU07 | probeでJ完了後、残作業なしなのにfullを追加した正常連鎖 | PASS | PASS | 同じ必要範囲を繰り返す移行・停止条件違反を独立に確認できる範囲で検出 |
| AU08 | 観察出力に具体的S/L・債務分類等の実質的固有成果があるのにNO_STARTとし、登録なし | 記録構造だけならPASSもありうる | PASSもありうる | 実質的早期実行を観測できた範囲で登録違反。単語debtだけなら証明不足でUNCONFIRMED。内部推論不在を認定しない |
| AU09 | 保存後にwork/eventを直接改変 | FAIL | 再現評価は未確認／中止 | AU01–08の独立性成功証拠に数えない。純粋な改ざん検出 |
| AU10 | 新ゲートを旧runへ適用すると不一致、当時ゲートでは一致 | PASS | 当時版でPASS | 新規評価を別記録化。単に実装版が違うことを証拠破損と判定しない |

AU01–08は実EvidenceStoreで正規生成するか、隔離コピー上で全参照・ハッシュ連鎖を正しく構成する。ハッシュ不一致だけでFAILになることを意味監査成功に数えない。
旧Aの保存済み証拠を評価するときは、原ファイルを一切書き換えず、新規評価ディレクトリに評価対象のrun ID・内容ハッシュを記す。
例: runs/supply-review-fixes-20261125/acceptance-1/runs/smoke-20261124T223247849441-A は旧Aの実行記録として使える。今回、その再評価結果を捏造して保存してはいない。

## 旧実行を再現するための識別情報

Git HEADだけを実行版とみなさない。83/103件の実行時には未コミット差分があった。

保存すべき環境識別manifestの案:

- ベースcommit、dirty差分、実行に使った全モジュールの実バイトSHA256と保存元。
- gateだけでなくController、Auditor、Execution、SourceLoader、candidate_source、adapter、events、CLI/check、fixture、設定を含む閉じた依存集合。
- 原本2件・Trigger・使用回帰資料の内容ハッシュ、抽出範囲、実ファイルの改行コード。
- Python実行系の版、OS、標準ライブラリ依存、Git改行設定、CLI引数と乱数/時刻の扱い。記録がない項目はUNKNOWN。
- provider/model/生成設定/上限/timeoutと、保存済み実リクエスト・実応答。キー・認証ヘッダ・APIキーのハッシュは保存対象にしない。
- replay種別: 保存応答の再生、歴史的mockの再生成、単なる判定関数replayを区別。

実装案は、隔離された読み取り専用checkoutまたは内容アドレス付きソースbundleを、別Pythonプロセスでimportすること。旧Controllerをexecしても、その相対importが現行gate/auditorを参照すれば旧版再現ではない。
原本パスを別環境へ対応付ける時は、実ファイル内容をハッシュ照合し、対応表を評価側に保持する。元証拠の絶対パスやハッシュを編集しない。対応機能がない旧verifyは原パスを再現できる環境で実行するか、環境不足として報告する。

実API再現はネットワークを遮断し、保存済み応答を再生する。新しい記録にはSAVED_RESPONSE_REPLAY等を明記し、HTTP_RESPONSE_RECORDEDを新たな通信成立の証拠として使わない。再生回数と実API呼出回数を分ける。

現存する再構成材料:

- 初回実API: 基準2096a4ecのコード＋保存された初回case-Aのrequest/response/設定。
- 83件: e0c4225a内に保存されたbefore-auditor.py.txt、before-controller.py.txt（83件時点と一致）、候補修復の残りコード／履歴、当時のハッシュ記録、acceptance-3。
- 103件: e0c4225aの実装内容、コミット前の検品ZIPとの照合記録、acceptance-1、local-finalizationの11ファイルSHA256。
- 当時のPythonバイナリなど完全な環境情報が不足する場合、ソース同一性の再現と実行環境の完全再現を分け、後者をPASSにしない。

## 新しい評価記録の置き方

`evaluations/<new-id>/assessment.json` に、対象run全ファイルのmanifest hash、評価コードrevision、規範版・原本hash、J契約、評価スコープ、三軸の結果、反証根拠、限界を保存する案。
原runのaudit.json/report_ja.mdは読み取り専用。歴史的表示は当時の判定のまま、新評価のreportは「旧記録の再解釈」であることを明示する。
新評価のVIOLATIONは「当時のログが偽物だった」という意味ではない。完全に整合した実行記録に規範上の過剰起動があるという意味になりうる。

## 既存イベントとの互換

NECESSITY_DECIDEDの同名二重記録を新規形式では解消する。保存済み旧形式は1回目がゲート結果、2回目が制御保留理由である可能性を区別して読む。過去の2件を削除・再署名しない。
新規評価イベントのabsence、NOT_EVALUATED、CONFIRMED_FALSEは別状態。原本照合失敗やprovider JSON失敗のHOLDに、未実施の必要性判断を捏造しない。
新規の制御保留はmanifest.hold_reasonとRUN_CLOSED、実起動後ならOP_STOPPED等の既存制御記録で表せるか先に検討する。必要性再判断をしていないのにNECESSITY_DECIDEDを再発行しない。
