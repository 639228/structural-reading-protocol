# Unit別の公開再現

[English](GUIDE_en.md) · [取得・照合](../../INSTALLATION.md) · [EVIDENCE](EVIDENCE.md) · [LICENSES](LICENSES.md) · [Unit 7/8 IDs](replay/ACCEPTED_IDS.json)

対象は次のWindows環境と有限契約。表は再現対象であり、0.4.0での実測件数は後段の検証で確定する。

|Series | Windows CPython | ID count |
|---|---|---:|
| unit1 | 3.12.14 | 278 |
| unit2 | 3.12.14 | 23 |
| unit3-full | 3.12.14 | 19 |
| unit3-repair | 3.12.14 | 5 |
| unit4 | 3.12.16 | 68 |
| unit5 | 3.12.16 | 82 |
| unit5-regression | 3.12.16 | 9 |
| unit6 | 3.12.14 | 191 |
| unit4-regression | 3.12.16 | 11 |
| Unit 7 | x64 3.14.2 | 95 |
| Unit 8 B | x64 3.14.2 | 69 |

Unit 4のunit4-regression 11件は主675の外。K01/K02とfrozen-A依存のUnit 5回帰1件は除外する。Unit 6はFINAL_ORDERの191件を順番どおり実行し、先頭166件がREGRESSION_ORDERと一致する。同一試行内で29番と54番が作る先行runを後続が使用する。

## 環境と入出力

PowerShellで空白を含むパスもそのまま入力する。出力の親はcheckout外に新しく用意する。各子出力は未作成とし、NORMには独立資産の実パスを渡す。処理系は表示名やランチャーに任せず、各python.exeの絶対パスを指定する。

~~~powershell
$mvp = (Resolve-Path -LiteralPath (Read-Host "Absolute path to experiments/execution-observatory")).Path
$norm = (Resolve-Path -LiteralPath (Read-Host "Absolute path to the separate v8.3.20 file")).Path
$out = (Resolve-Path -LiteralPath (Read-Host "Absolute path to an empty output parent outside the checkout")).Path
$py14 = (Resolve-Path -LiteralPath (Read-Host "Absolute path to Windows 3.12.14 python.exe")).Path
$py16 = (Resolve-Path -LiteralPath (Read-Host "Absolute path to Windows 3.12.16 python.exe")).Path
$py314 = (Resolve-Path -LiteralPath (Read-Host "Absolute path to Windows x64 3.14.2 python.exe")).Path
Set-Location -LiteralPath $mvp
~~~

3.14.2はWindows AMD64、64ビット、配布モデルと同じビルドが必要である。次の読み取りで実行元・版・機械・SHAを確認する。

~~~powershell
& $py314 -I -B -S -c "import platform,sys; print(sys.executable,sys.version,platform.machine(),sys.implementation.cache_tag)"
Get-FileHash -LiteralPath $py314 -Algorithm SHA256
~~~

実行ファイルSHA-256は `fda7026477256845afab371e354c4d512896665f1761939cb5887d0a9dec257a`. FILES.jsonでobs/r4_model.json・obs/inquiry_model.jsonとコードの生バイトを確認する。R4はcache tag・実行ファイル・依存5ソースと比較コードを、inquiryは実行ファイル・計装2ソースと5関数のコードを実行時に照合する。版番号だけでは成立しない。

## 必要な群を個別に実行する

~~~powershell
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit1 --output (Join-Path $out "unit1")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit2 --norm "$norm" --output (Join-Path $out "unit2")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-full --norm "$norm" --output (Join-Path $out "unit3-full")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-repair --norm "$norm" --output (Join-Path $out "unit3-repair")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4 --norm "$norm" --output (Join-Path $out "unit4")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5 --norm "$norm" --output (Join-Path $out "unit5")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5-regression --norm "$norm" --output (Join-Path $out "unit5-regression")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit6 --norm "$norm" --output (Join-Path $out "unit6")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4-regression --norm "$norm" --output (Join-Path $out "unit4-regression")
& $py314 -B -X utf8 -m tests_unit7.test_r4 (Join-Path $out "unit7") "$norm"
& $py314 -B -X utf8 -m tests_unit8.test_inquiry (Join-Path $out "unit8") "$norm"
~~~

各行ごとに終了値と結果を確認し、失敗した場合はその出力を保存して止める。Unit 1〜6は0.3.0の補助を原位置で使う。result.jsonのsource_releaseは定数"0.3.0"で、補助の来歴を示す。検証者は実際に読んだ0.4.0候補tree・入口の指紋・製品読込元・結果を外側の記録に結合し、補助と出力JSONは原形を保つ。

Unit 7はresults.jsonのchecksを95のID順と照合する。Unit 8はTEST_RESULTS.jsonの69対照（正常55、意図的違反12、証拠不足2）とAUDIT_RESULTS.jsonの66所見を別々に照合する。正常に故障が検出されたケースは期待どおりの違反所見を要する。欠落・skip・余剰・未実行は成功件数に含めない。開発側247対照の追加178は公開供給範囲外。

[旧版の製品操作・保存監査・seed詳細](../0.3.0/GUIDE_ja.md)
