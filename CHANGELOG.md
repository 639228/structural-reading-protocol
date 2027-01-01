# 更新履歴 / Changes

## EO Reading 0.2.0

[個人用Pluginと単体Skill](eo-reading/README.md) を追加。選んだ観察の受渡しと、本人の保管する履歴の検査・復帰を支援します。既存の kit と保存形式を維持。1.0.1の履歴資料 R22 はR1由来であり、R22の根拠に使えません。

[Personal plugin and standalone skill](eo-reading/README.en.md). Both use the unchanged 1.0.1 kit and store format. The bundled historical R22 file contains R1 material.

## Execution Observatory 1.0.1
原典の指定範囲の末尾が空行でも、show は行番号とタブを返し、run の begin と add はその行を読解器に渡します。note の保存形式、原典、R23、旧記録を維持します。[更新方法](INSTALLATION.md)

Source ranges now retain trailing empty lines in show and reader input (begin and add). Existing notes, source documents, R23 and previous records are unchanged. [Upgrade](INSTALLATION.en.md)

## Execution Observatory 1.0.0
規範 v8.3.22、Trigger Index v0.4、R23、形成史の検索と個別経験の保存・復帰を一つにした最初の正式完成版。実行場所は kit。旧MVPの作業先と混用しません。旧経路の資料は当時のコミットから取得できます。[採択記録](kit/ADOPTION.md)

First complete release with local execution, searchable formation history and private continuity. Use kit and preserve earlier versions separately.

* [0.5.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.5.0) · [当時の変更履歴](https://github.com/639228/structural-reading-protocol/blob/1f1ef7dbd25e1f625de021df659e0e8cdfc2f191/CHANGELOG.md)
* [安定配布 v1.0.5](https://github.com/639228/structural-reading-protocol/releases/tag/v1.0.5) · [全リリース](https://github.com/639228/structural-reading-protocol/releases)
