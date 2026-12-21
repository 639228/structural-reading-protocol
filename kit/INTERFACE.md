# Execution Observatory 1.0.1 ｜ 公開インターフェース

対象はこのZIPの最上位で実行する `python -I -B -X utf8 carry.py` です。CPython 3.12、標準ライブラリ、UTF-8を使用します。導入は [README](README.md)、引数・入力例と移設は [GUIDE](GUIDE.md)、対話での使い方は [AGENTS](AGENTS.md) に従います。

## 1.x で維持する呼出しと結果
成功時は終了値0。非0なら処理を止め、保存内容を確認します。成功しても読解上の採否は別に調べます。JSONのキー順、字下げ、診断文自体に依存しないでください。

|carry.py に続く引数|維持する意味と出力|
|---|---|
|verify|同梱物の整合を確認。JSONの version は manifest.json のSHA-256、files は自己を除く件数、catalog は索引件数、engine は読解器の版情報|
|rebuild|再生成した索引を標準出力へ出す。配布ファイルを上書きしない|
|find QUERY [--scope S] [--limit N]|共通資料の一致ごとに id, line, text, pin。該当なしは matches が0|
|show ID または show ID:N-M|id, start, info を含むJSONに続いて1始まりの行番号、タブ、本文。両端を含む|
|init DIR LABEL / who DIR / open DIR [--head HASH]|専用領域を作成して head を返す。who は owner, scope, base, head、open は identity, latest, same_edition, last_note, sessions。指定した最新値との差は拒否|
|note DIR HEAD TEXT [REF ...] / update DIR HEAD REASON|観測または版変更理由を追記して head を返す。古いHEADでの追記は拒否|
|log DIR [N] [--until N] / find QUERY --private DIR [--until N] [--limit N]|個別記録の一覧・単票（seq, head, kind, value）または個別検索。until は指定番号までに制限|
|run DIR NAME begin HEAD REQUEST [REF ...] / add HEAD REQUEST [REF ...]|同じ接頭辞で開始または追加。head と record を返す|
|run DIR NAME see [KEY ...] / send HEAD / audit|同じ接頭辞で文脈取得、標準入力から受領符付きJSON応答を渡す操作、記録の再監査。send は head と record を返す|
|feedback|送信しない報告用紙を標準出力へ出す|

## 版をまたぐとき
上記の構文、記した最小項目・意味、参照と追記の整合確認を1.xの互換対象とします。省略可能な引数・項目の追加や不具合修正は可能です。互換性を壊す変更は次のメジャー版で告知します。ZIPのSHA-256、verify の version、製品版番号はそれぞれ別です。IDと行は当該版と組にして引用します。

私的保存形式、進行中のセッションと読解器固有の応答書式、内部Python API、下位の直接操作、検索順位、資料配置、行位置やAIの判断は固定しません。記録は同じ版で再開し、旧版と保存先全体を保全して複製で移行を確認します。更新時は版ごとの移行手順を示します。旧セッションの継続には対応版を使います。規範、派生仕様、内部開発番号、プロトコル安定配布の各版は独立です。

## Compatibility
The public 1.x interface is the top-level carry.py CLI above, its listed minimum result fields and meanings, reference checks and guarded appends. Optional additions and fixes are possible. Breaking changes require a new major version. Use UTF-8 and CPython 3.12. Zero signals CLI success only. Preserve the matching kit and entire private home before testing migration on a copy. Internal APIs, reader-specific payloads, session and storage formats, ranking, source positions and model behavior can vary. Cite IDs with their edition.

## 原典の行範囲 / Source lines (1.0.1)
範囲は両端を含む1始まりです。show は空行でも行番号とタブを出します。終端の改行一つは次の行を増やしません。note の抜粋は空の本文を含めてLFで分割すると指定行に戻ります。begin と add は原典範囲の末尾が空行のとき、その行を終端するLFを付けます。位置は受領本文に対するものです。[移行](README.md)

Ranges are inclusive and one-based. An empty row still has a number and tab in show. A single final newline ends the last row. Split a note excerpt on literal LF, retaining empty fields. For a source range ending in an empty line, begin and add terminate that line with LF. Reader offsets refer to the delivered text. [Upgrade](README.en.md)
