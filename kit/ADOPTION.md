# 正式採択記録 ｜ Execution Observatory 1.0.0

2026年12月21日（日本時間）に記録。所有者639228の決裁をDH-0031に保存した。Execution Observatory 1.0.0 はこの実行体系の最初の正式完成版である。

|現在の地位|対象|SHA-256|
|---|---|---|
|唯一の最上位規範、既採択|[構造的読解プロトコル v8.3.22](runtime/構造的読解プロトコル v8.3.22.txt)|39e64fd30cd73b71af8a6f2bb203ffcc602377e6ded634b28959e1f281e35444|
|正式採択した派生仕様|[Trigger Index v0.4](runtime/row11-v8.3.22/Trigger_Index_candidate_v0.4.txt)|4f460fb4a58614c1c6eb45627250efadad10abce0328ee4c2891a2a533ef3d63|
|正式採択した実行体系|R23、DH-0023の候補292件・試験143件を識別する CANDIDATE_INVENTORY.json|881a2f6003cd3ab08695696863f3d53e87ee3030e8c035ea21498159d1e67149|
|正式採択した公開用実行体系と認識継承機構|DH-0030で審査した配布準備版のZIP|d3d635d5df126ba5d8023519a063220ca00adf45a905633c004206441d159b27|

上表の後二つは採択時の審査対象を識別する。今回の配布ZIPの指紋はReleaseに、収録ファイル別の指紋は manifest.json にある。verify の version は同目録のSHA-256。実行対象はこのフォルダー内の carry.py、runtime、experiments/execution-observatory 内の obs・unit10。候補名を含む原本、読解器の旧見出し、旧記録内の採否は当時のまま保持した。旧版は [資料案内](HISTORY.md) から調べられる。

## 何を根拠に採択したか

[DH-0022](heritage/dh/DH-0022.md)で、受付順と現在の選択を区別し、旧記録を保持した再監査と不正な配送の拒否を確認した。規範81区間への対応に加えて、読み手が必要な問いを立て、結果を受け、保留・訂正・再開した事実が完成判断の根拠になった。[R23](heritage/reports/R23.md)と[固定時点](heritage/dh/DH-0023.md)を参照。

[DH-0025](heritage/dh/DH-0025.md)の独立Linux検品は42件の再生一致、うち完了27。回帰98件は初回90件、入力等を補って6件、検査用のパス補正で2件。配線は配送成功71組への到達、両モード計284分岐を確認した。未完19件や、配送と意味への作用の違いを保持した。

## 形成史の終点とその後

配布する当時のDH本文と累積索引は [DH-0026](heritage/dh/DH-0026.md) まで。次はそれ以後の判断の要点で、当時の全文や私的記録を含まない。

* DH-0027〜0028　WindowsのCodexで別のAIが会話から形成史に戻った。後任は過去の経験と、自分が今回知ったことを分けて文案を訂正した。追加の照合が役立たない短い言い換えでは起動を省いた。
* DH-0029〜0030　1.0.0の位置づけ、許諾、公開インターフェースを決め、独立した保存先で旧版の経験を移し、旧活動の誤再開を拒否した。
* DH-0031　所有者が派生仕様、R23、公開用実行体系と認識継承機構を正式採択した。公開方法を変更し、Gitで取得した場合も同じキットを使用できる構成とした。

人との対話、異種アプリでの自動復帰、全ての判断の妥当性までは確認していない。具体的な反証にはその範囲で判断を開き直す。実行体系の完成後も、何に取り組み、何を調べ、何を変えるかは受け取った主体が決める。

## Adoption

The owner, 639228, formally adopted Trigger Index v0.4, R23 and the public execution and continuity tools as the first complete Execution Observatory release. Protocol v8.3.22 remains the sole highest authority. Candidate filenames and historical findings identify earlier states. The archive hash above identifies the review input. Check the release for the distribution hash. The included development records end at DH-0026. The later decisions through DH-0031 are summarized here.
