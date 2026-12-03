# Unit別の再現と監査

[English](GUIDE_en.md) · [取得・照合](../../INSTALLATION.md) · [採択実績と境界](EVIDENCE.md) · [許諾](LICENSES.md)

固定ZIPと独立規範の目録を照合し、展開先のexperiments/execution-observatoryを作業場所とする。cloneの場合も初回から `git clone --config core.autocrlf=false REPOSITORY_URL` を使い、公開タグとFILES.jsonを照合する。版DOI・commit・tree・外装SHAは最終公開記録を参照する。試験は標準ライブラリと同梱の人工材料を使用し、API鍵やパッケージインストールを必要としない。pyprojectのPython >=3.11はパッケージ条件で、各採択環境は以下のとおり。

|実行群|公開対象|有限契約・条件|
|---|---:|---|
|unit1|278|規範236・入力契約23・配線19。v8.3.18＋Indexを使い必要性・実行・R8根拠を分けて記録。旧0.2.0公開準備はWindows 3.12.14|
|unit2|23|LOCAL_RECORD_1。材料の限定取得、予測更新、STOPと残作業を検査。Windows 3.12.14、独立Linux 3.13.5の記録|
|unit3-full、unit3-repair|19＋5|R8_FULL_RECORD_1。直接起動／限定検査後の移行と、台帳・判断時受領票による再利用を検査。公開準備Windows 3.12.14。別ドライバを要するK01/K02は除外|
|unit4|68|R9_LOCAL_SEQUENCE_1。現在の配置・注意継続・中断・未来候補の支持を扱い、R8終端から選択的に接続。Windows CPython 3.12.16。C3b_presentの排他保持対照はWindows限定|
|unit5、unit5-regression|82＋9|Q16_FINITE_1。全称・不存在・唯一性について対象、可用、実供給、行検査を区別。Windows CPython 3.12.16／Linux CPython 3.13.5。旧採択回帰10件のうちfrozen-A依存1件を除外|
|unit6|191|R13_LOCAL_1。1場面最大16行・4 KiB・2対象、一判断一対象・一開放関係・一時点。採択原モデルはWindows CPython 3.12.14。既存104＋追加52＋追加25＋選別回帰10|

675は群をまたぐ回帰の重複を含む延べ実行対象。Unit 4の旧選別回帰11件は別群。Unit 5から除外したIDは `tests_unit1.test_unit1.IndependentAudit.test_audit_independent_of_shared_semantic_functions` 。K補助、frozen-Aの27ファイル、内部生run、独立席の証拠ZIPは同梱しない。除外をPASSやSKIPとして数えない。

## 一つの群を実行する

以下の各行は独立した入口である。pythonを該当処理系に、OUTを**ソース外にある絶対パス**に、NORMを別添原本の実パスに置き換える。空白を含むパスは引用する。各出力ディレクトリは未作成であること。最初に必要なUnitだけを選ぶ。

~~~text
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit1 --output OUT/u1
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit2 --norm NORM --output OUT/u2
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-full --norm NORM --output OUT/u3-full
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-repair --norm NORM --output OUT/u3-repair
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4 --norm NORM --output OUT/u4
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5 --norm NORM --output OUT/u5
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5-regression --norm NORM --output OUT/u5-reg
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit6 --norm NORM --output OUT/u6
~~~

別集計のUnit 4回帰は次の1行で実行する。

~~~text
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4-regression --norm NORM --output OUT/u4-reg
~~~

補助はUNIT1_5_IDSのpublic列を順番にロードする。OBS_UNIT1_OUTPUT〜OBS_UNIT5_OUTPUTを今回の出力配下に分け、OBS_UNIT2_NORMを外部原本に設定する（unit1は不要）。Unit 4は試験が受領票・先行R8を生成し、Unit 5の対象ケースはR8/R9の正式終端を生成する。古い出力をコピーしない。試験結果は各出力のresult.jsonに残る。開始ID・終了ID・個別成否を期待列と照合し、skip・失敗・エラー・未実行は完全再現に含めない。

Unit 6はFINAL_ORDERの191件を使用し、先頭166件はREGRESSION_ORDERと一致する。原規範のサイズ・SHA、採択15ファイルの生SHA（モデル・固定ケースを含む）、目録を確認する。R13_TEST_OUTPUT、R13_REPAIR_SEEDS、R13_R1_SEEDSは同じ新規runsを指す。29番test_beat_waitのrunと54番test_history_endのt2について、生成前の不存在、該当IDの成功、生成後のファイル指紋、各後続試験への供給時の一致を記録する。R13_REPAIR_CASESによる異なるケース指定は停止する。別処理系でのモデル再生成は行わない。

## 個別製品の入力と保存結果

同梱試験が作る材料は入力例になる。以下の大文字引数は実在するファイル・管理座標・独立に保持した期待SHA・新規出力に置き換える。Unit 1のsmokeとevaluateは導入手順にある。

~~~text
python -B -m obs.material_probe --request REQUEST --catalog CATALOG --catalog-sha CATALOG_SHA --norm NORM --out NEW_RUN
python -B -m obs.full_start init-history NEW_LEDGER
python -B -m obs.full_start run --case CASE --expected CASE_SHA --norm NORM --history LEDGER --out NEW_RUN
python -B -m obs.r9_start run --case CASE --expected CASE_SHA --material MATERIAL --norm NORM --authority MANAGER --branch main --seq 0 --out NEW_OUT
python -B -m obs.r9_start audit --authority MANAGER --branch main --seq 0 --out SAVED_OUT
python -B -m obs.q16_start read MANAGER ADMISSION_SHA AUTHORITY NEW_OUT
python -B -m obs.q16_start evaluate MANAGER ADMISSION_SHA AUTHORITY NEW_OUT
python -B -m obs.q16_start audit MANAGER ADMISSION_SHA AUTHORITY SAVED_OUT
python -B -m obs.r13_start SOURCE NEW_RUN
python -B -X utf8 -m obs.r13_audit SAVED_RUN NEW_REPORT.json
~~~

Unit 2の保存照合は `obs.material_audit.audit(run_dir, catalog_sha)`。Unit 3ではCASE隣のmaterial.txtと信頼側の台帳・受領票を保存し、移行にだけ `--prior PRIOR_RUN` を付ける。監査は `obs.full_audit.verify_saved(run_dir, case, case_sha, prior_dir, norm, history_dir=ledger)` 。パスはPath、直接型のprior_dirはNone。移設時はoriginが必要な場合がある。

Unit 4は元のauthority・branch・seqと保存出力、Unit 5はmanager・admission SHA・保全元・保存出力を揃える。evaluateは固定draftを必要とする。Unit 6の先行関係には `--prior PRIOR_RUN` を使う。監査には対応版の入力・封印・モデルが必要で、保存runと新規所見の出力先を分ける。因果／予測／要求の選択的接続は有限契約内の実績である。

## 版の境界

[旧strict](../../STRICT_INSTALLATION.md) は0.1.0の133パス、固定権限表、指定親commitと独立材料を要求する。168件の開発基点とこの候補はその認可revisionの外にある。既存499件は歴史的検証に属する。[0.1.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.1.0)・[0.2.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.2.0)を版指定で参照できる。
