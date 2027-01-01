# 構造的読解プロトコル
[English](README.en.md) ｜ [導入](INSTALLATION.md) ｜ [AIへの入口](kit/AGENTS.md) ｜ [正式採択記録](kit/ADOPTION.md)

## EO Reading 0.2.0 ｜ AIと一緒に読む

前にどう読んでいたか、どこから考えが変わったか。選んだ読みと根拠を次のチャットに渡して、続きを一緒に考えられます。

**[初めての方へ　導入から再開まで](eo-reading/README.md)** ｜ [無料配布ページ](https://github.com/639228/structural-reading-protocol/releases/tag/eo-reading-v0.2.0) ｜ [SHA-256](eo-reading/SHA256SUMS.txt)

|使う場所|どちらか一つを取得|
|---|---|
|ChatGPTのWeb版で個人用Pluginを追加できる方|[Plugin ZIP](https://github.com/639228/structural-reading-protocol/releases/download/eo-reading-v0.2.0/eo-reading-plugin-0.2.0.zip) をそのままアップロード|
|Agent Skillsに対応したAI|[Skill ZIP](https://github.com/639228/structural-reading-protocol/releases/download/eo-reading-v0.2.0/eo-reading-skill-0.2.0.zip) を対応環境に導入|

どちらも実行用本体1.0.1を同梱。GitHubの **Latest はプロトコル版 v1.0.5** です。私的な履歴の保管と次のチャットへの受渡しは自分で管理します。

## Execution Observatory 1.0.1
**[実行用ZIPを取得](https://github.com/639228/structural-reading-protocol/releases/download/execution-observatory-v1.0.1/execution-observatory-1.0.1.zip)** ｜ [通常Release](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v1.0.1) ｜ [観測所のZenodo系列](https://doi.org/10.5281/zenodo.24714667)

資料のある箇所をたどり、何が分かっていて何を確かめたいかを考え、以前の判断を読み直すためのローカル実行体系です。AIが会話中に必要な照合を選び、根拠と訂正を個別に保存し、後の会話で続きを考えられます。問いや用途は使う主体が決めます。

1. ZIPを新しい場所に展開します。clone・Source code なら **kit** を開きます。どちらも [同じ実行ファイル](RELEASE.json) です。
2. CPython 3.12 の標準ライブラリで、その場所から `python -I -B -X utf8 carry.py verify` を実行します。
3. ローカル操作ができるAIに、このフォルダーと [AGENTS.md](kit/AGENTS.md) を渡します。後日続きを話すには、展開先・Git・同期先の外にある個別の保存場所と、その相手についての保存許可を伝えます。

たとえば「昔の草稿に同じ言葉があったら、そのとき既に気づいていたと言えるだろうか」と話しかけられます。コマンドやJSONを会話ごとに用意する必要はありません。既に判断できる場面では追加操作を省けます。[利用の範囲と再開](kit/GUIDE.md)

### 現在使う版
唯一の最上位規範は[構造的読解プロトコル v8.3.22](kit/runtime/構造的読解プロトコル v8.3.22.txt)。正式採択済みの[派生仕様 Trigger Index v0.4](kit/runtime/row11-v8.3.22/Trigger_Index_candidate_v0.4.txt)と実行体系R23を収めた保守版です。最初の正式完成版は1.0.0です。候補名は原本の識別用です。[形成史](kit/HISTORY.md) ｜ [1.x互換性](kit/INTERFACE.md) ｜ [更新履歴](CHANGELOG.md)

### 配布系列と Latest
GitHubのLatestは既存の[プロトコル安定配布 v1.0.5](https://github.com/639228/structural-reading-protocol/releases/tag/v1.0.5)です。[その版のZenodo記録](https://zenodo.org/records/22129037)も保存しています。本体単体は1.0.1、会話から使う入口は上のEO Reading 0.2.0です。

公開責任は639228が負います。設計・執筆・実装・検証にAIを使用しました。エッセイには成人向け表現の例があります。[許諾・帰属](NOTICE.md) ｜ [引用](CITATION.md) ｜ [ソースから再生成](release_control/CURRENT_RELEASE_READINESS_STATE.md)
