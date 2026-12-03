# 採択時の観測と未実証境界 / Evidence and limits

各数値は対応する採択版の既存記録に属する。この候補からのクリーン再現は別途検証する。PASS_LIMITED・VIOLATION・UNCONFIRMEDは保存runへの監査所見である。試験は、矛盾や証拠不足を期待どおり検出した場合もPASSになる。The counts describe the accepted sources. Candidate reproduction requires separate measurements. A passing test may correctly detect a violation or an evidence gap.

|対象|採択記録と意味 / Accepted observations|
|---|---|
|Unit 1–3|公開V2 278、材料検査23、本格起動19＋修正5。Unit 2は旧予測とSTOPを再構成する。Unit 3は判定時の台帳を別保全し、真正な再利用・矛盾・資料欠落を区別した。過去の0.2.0公開準備はWindows 327（別補助K2を含む）、独立席325。Unit 1 lightweight mock, authorized historical strict and the V2 public series have separate inputs and counts.|
|Unit 4|修正版Windows CPython 3.12.16で68＋選別11。注意中断後を継続扱いした反例では、I01の同じ10対照が2/10から10/10になった。Linux独立報告は41＋11の部分実行。Windows exclusive-open evidence covers the designated file and interval. It does not establish OS-wide isolation.|
|Unit 5|Windows CPython 3.12.16／Linux CPython 3.13.5で82＋10。同一12原票で不可能な行遷移の識別は4/12→12/12。保存91件の判定は両OS一致、結果全体はWindows 91、Linux 90。X11_missingはOS・パス由来の理由表現に差。The public route covers 82 + 9. The additional regression needs the excluded frozen-A evidence.|
|Unit 6 A — accepted live|Windows CPython 3.12.14、採択原モデルで191/191。R13既存104、以前の追加52、最終追加25、既存Unit選別10。The 25 include 13 semantic controls and 12 archive controls.|
|Unit 6 B — diagnostic live|Linux CPython 3.13.5、診断用モデルだけを再生成し191/191。This measures the diagnostic model. Portability of the submitted live model is unestablished.|
|Unit 6 C — saved evidence|Linux CPython 3.13.5、対応する原提出監査器・モデルで旧196＋最終221＋同じ旧証拠を旧12・修正12＝441回一致。These are audit executions, including repeated evidence, with no claim for every OS or interpreter.|
|Unit 6 D — original model gate|r13_meterが比較器と依存ソース、cache_tag、F/S/Rのバイトコード・定数・名前・変数・行情報を照合する。異なるtagや不一致のコードを拒否する。同じ3.12の別環境は未実証。Original model SHA256: 74a3c9620e101c47f219e13c452f3a7541b7af9dbda9e217f1cf2b0861f5c198.|

R13のSTATE対照では候補相で済む仕事と本検査の必要性を分け、成立済みのF照合を再利用した。保存証拠では先行runの個別チャネルで確定した矛盾を外側の封印照合に引き継ぎ、他チャネルの不足で隠さない。最終221件の所見はPASS_LIMITED 148、VIOLATION 60、UNCONFIRMED 13。原本fixture 148件、validation 30件、t11の除外4 PASS、旧196件収集中断を採択191へ加算しない。The repaired auditor preserves established per-channel contradictions even when other evidence is missing. Raw runs and independent review archives remain in internal custody.

一般自然言語での自動識別・自動連鎖、全規範の被覆、実LLM性能、敵対的な台帳の全面置換への耐性は未実証。Use the [Japanese](GUIDE_ja.md) or [English reproduction guide](GUIDE_en.md) to generate new evidence. See the [research record](../../RESEARCH.md) and [implementation history](../../IMPLEMENTATION_HISTORY.md) for earlier work.
