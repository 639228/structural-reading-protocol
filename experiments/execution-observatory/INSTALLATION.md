# 通常利用の導入手順案

オフラインで観測する手順。MVPディレクトリから、利用者の明示PythonまたはPATH上のPythonを使う。Pythonの宣言下限は3.11。個人用Codex runtime、旧Git、API鍵は不要。短いcheckoutとその外の新規出力領域を選び、以下のOUT・ASSESSMENTを置き換える。U01の前に環境変数OBS_UNIT1_OUTPUTを専用の新規出力先に設定する。

```text
python -B -m obs.cli --runs-dir OUT smoke
python -B -m unittest -v tests_unit1.test_unit1.Normative.test_norm_U01_A_explicit_relation
python -B -m obs.cli --runs-dir OUT run --provider mock --fixture fixtures/r8_start.json --run-id fresh
python -B -m obs.cli --runs-dir OUT evaluate fresh --source-root ../../runtime --output ASSESSMENT
```

評価出力には入力runの外の未作成ディレクトリを使う。run IDと同名のディレクトリが作業場所にある場合、現行CLIは既存ディレクトリを先に選ぶ。対象runの完全パス指定でも照合する。check.ps1は標準配布から除外する。過去のWindows 11／Python 3.12.14／Git 2.52.0.windows.1の実績は当時の技術候補に対応する。最低Git版、wheel、Linux・macOS完全strictは未確認。
