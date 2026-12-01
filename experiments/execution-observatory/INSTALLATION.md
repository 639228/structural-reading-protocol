# 通常利用の導入手順案

オフラインで観測する手順。MVPディレクトリから、利用者の明示PythonまたはPATH上のPythonを使う。Pythonの宣言下限は3.11。個人用Codex runtime、旧Git、API鍵は不要。短いcheckoutとその外の新規出力領域を選び、以下のOUT・ASSESSMENTを置き換える。U01の前に環境変数OBS_UNIT1_OUTPUTを専用の新規出力先に設定する。

```text
python -B -m obs.cli --runs-dir OUT smoke
python -B -m unittest -v tests_unit1.test_unit1.Normative.test_norm_U01_A_explicit_relation
python -B -m obs.cli --runs-dir OUT run --provider mock --fixture fixtures/r8_start.json --run-id fresh
python -B -m obs.cli --runs-dir OUT evaluate fresh --source-root ../../runtime --output ASSESSMENT
```

評価出力には入力runの外の未作成ディレクトリを使う。run IDと同名のディレクトリが作業場所にある場合、現行CLIは既存ディレクトリを先に選ぶ。対象runの完全パス指定でも照合する。check.ps1は標準配布から除外する。過去のWindows 11／Python 3.12.14／Git 2.52.0.windows.1の実績は当時の技術候補に対応する。最低Git版、wheel、Linux・macOS完全strictは未確認。

## Unit 2・3をソースから使う

ZIP全体を新規フォルダに展開し、experiments/execution-observatoryで実行する。Python 3.11以上を宣言し、実行時の外部Python依存は0件。Git用情報を取得できない展開環境ではUnit 1の取得元commitはUNKNOWNになり得る。wheelや最小Python版での実動作は別途検証を要する。

v8.3.20原本はZIPの外に保存する。期待値は234,925 bytes、SHA256 `b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07`。独立配布は所有者の許諾・入手先告知を要する。ファイル名の表記差は実パス指定で扱い、本文の改行・Unicodeは変換しない。同梱runtimeのTrigger Index v0.1のSHA256は `78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146`。

次のPowerShell例ではPATH-TO-PROTOCOLを実ファイルに置き換え、ハッシュを照合してから試験を実行する。各試験が一時領域に人工入力を生成する。Unit 2のT03とUnit 3のF01・F02が、限定検査、直接本格起動、限定検査からの本格移行の実行例になる。

```powershell
$env:OBS_UNIT2_NORM = (Resolve-Path -LiteralPath 'PATH-TO-PROTOCOL').Path
(Get-FileHash -Algorithm SHA256 -LiteralPath $env:OBS_UNIT2_NORM).Hash
python -B -m unittest -v tests_unit2.test_material_probe.MaterialTests
python -B -m unittest -v tests_unit3.test_full_start.FullTests tests_unit3.test_audit_repair.RepairTests
$env:OBS_UNIT1_OUTPUT = (Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
python -B -m unittest -v tests_unit1.test_unit1.Normative tests_unit1.test_unit1.Contracts tests_unit1.test_unit1.Wiring
```

製品CLIの引数は次のとおり。大文字の値を実ファイル・別保全期待値・新規出力先に置き換える。OBS_UNIT2_NORMは試験が読む変数であり、製品CLIは毎回 --norm を要求する。省略は引数エラー（終了2）。原本欠落・SHA不一致では受付で停止する。Unit 3の適正な受付停止はUNCONFIRMED。

```text
python -B -m obs.material_probe --request REQUEST --catalog CATALOG --catalog-sha CATALOG_SHA --norm NORM --out NEW_RUN
python -B -m obs.full_start init-history NEW_LEDGER
python -B -m obs.full_start run --case CASE --expected CASE_SHA --norm NORM --history LEDGER --out NEW_RUN
```

Unit 2のLOCAL_RECORD_1は選択の明示、受付状態と根拠条項について、人物・対象・日付と資料内の窓を指定する。Unit 3のR8_FULL_RECORD_1は暦日を持つ預託と原本提示、または排他選択と期限付き免除を扱う。CASEと同じディレクトリにmaterial.txtを置く。移行は --prior PRIOR_RUN を付け、前run受領前に別保全した期待資料を使用する。受渡候補だけでは起動許可は成立しない。

PythonからUnit 2は `obs.material_audit.audit(run_dir, catalog_sha)`、Unit 3は `obs.full_audit.verify_saved(run_dir, case_path, case_sha, prior_dir, norm_path, history_dir=ledger)` で再監査する。Unit 3のパスはpathlib.Pathで渡し、直接経路のprior_dirにはNoneを使う。移設コピーには必要に応じてoriginal runの識別用originを渡す。信頼側の台帳・判定時のreceiptと元入力をcheckout・共有ZIPの外に保全する。履歴保全元が確認できなければ再利用の正当性は未確認。技術試験用の別保全は実運用での受渡しを保証しない。
