# Execution Observatory MVP 0.4.0 公開候補

[English](README.en.md) · [導入・バイト照合](INSTALLATION.md) · [Unit別再現](publication/0.4.0/GUIDE_ja.md) · [証拠と射程](publication/0.4.0/EVIDENCE.md) · [許諾と帰属](publication/0.4.0/LICENSES.md)

このMVPは、判断時に使えた材料、起動した操作、停止と監査結果をオフラインで記録する。Unit 1は必要性と根拠、Unit 2は限定供給と観察、Unit 3はR8による原因側の拘束、Unit 4はR9の予測、Unit 5は量化主張の根拠、Unit 6はR13の未完了構造を扱う。

Unit 7は必要性を判定し、候補検査・直接起動・停止を選ぶ。必要な過去本文の範囲に戻り、歴史的支持の状態と、当時の認識・現在の認識を分ける。独立監査は代理物代用や過剰な取得・検査を識別する。

Unit 8は現在の説明と確認済み事実の差から局所問いを形成し（ROW 10）、既存問いを更新し（ROW 11）、残る識別力に基づいて次手を選ぶ（ROW 12）。既知でも旧問いに未反映の事実はPREの出典を保持して配送し、別の判断機会で更新の必要性を再判定する。局所矛盾を保留し、明示共通欄を通じた実際の依存関係を調べる。採択範囲にはR4との限定実接続と独立監査を含む。

実証は採択された有限契約と固定環境に限る。一般自然言語理解、任意の知識同期、一般矛盾推論、任意の長編小説に対する自律的探究、実LLM接続、プロトコル0-13全域は未実証である。一般知能向上量の新たな測定は行っていない。

上流runtime v8.3.18、Trigger Index v0.1、安定配布v1.0.5、独立実行規範v8.3.20、Pythonパッケージ宣言0.1.0はそれぞれの版を維持する。

[0.3.0](publication/0.3.0/GUIDE_ja.md) · [0.2.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.2.0) · [0.1.0 strict](STRICT_INSTALLATION.md) · [Research](RESEARCH.md) · [History](IMPLEMENTATION_HISTORY.md)

## Execution Observatory MVP 0.5.0 統合候補

パッケージ版は 0.1.0、ルート配布物系列は 1.0.5。Unit 8 の既定規範は v8.3.20。リポジトリの `runtime/` に v8.3.18、v8.3.20、v8.3.21 の規範原本と旧 Trigger v0.1 がある。`runtime/row11-v8.3.21/` は Trigger Index v0.2、Coverage Map v0.9、Artifact Retrieval Index v1.10、Materialization Source Manifest v0.9 を供給する。

この README のディレクトリで PowerShell を開き、`$py` に採択済み CPython 3.14.2 の絶対パス、`$out` にリポジトリ外の未作成ディレクトリ、`$case21` と `$case20` に各版用の入力 JSON の絶対パスを設定する。

~~~powershell
$runtime = (Resolve-Path '../../runtime').Path
$norm21 = Join-Path $runtime '構造的読解プロトコル v8.3.21.txt'
$norm20 = Join-Path $runtime '構造的読解プロトコル v8.3.20.txt'
$specs = Join-Path $runtime 'row11-v8.3.21'
& $py -B -X utf8 -m obs.inquiry_start $out
foreach ($entry in 'full','row11','field3') {
    & $py -B -X utf8 -m obs.inquiry_start $out --case $case21 --name $entry --norm $norm21 --version v8.3.21 --candidates $specs --entrance $entry
}
& $py -B -X utf8 -m obs.inquiry_start $out --case $case20 --name explicit20 --norm $norm20 --version v8.3.20
& $py -B -X utf8 -m obs.inquiry_start $out --case $case20 --name default20 --norm $norm20
~~~
