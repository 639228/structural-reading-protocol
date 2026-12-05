# 0.4.0の証拠と再現範囲 / Evidence and reproduction scope

以下は採択済み開発・統合・前回公開時の結果である。0.4.0候補の新規実測は第3段階以降に確定する。The figures below identify earlier accepted observations and their conditions. New results on the 0.4.0 candidate are pending clean validation.

| 区分 / Series | 記録 / Record | 証拠の範囲 / What was observed |
|---|---:|---|
| 0.3.0 主試験 / main | 675 | Windows CPython 3.12.14で516、3.12.16で159。群間で一部のIDが重複 / executions across groups, including repeated regression IDs |
| Unit 4 別枠回帰 / separate regressions | 11 | Windows 3.12.16。主群の外 / additional to the main series |
| 0.3.0 公開経路拒否 / refusals | 3 | 誤規範、誤処理系、既存出力 / wrong protocol, wrong runtime, existing output |
| Unit 7 R2 統合ライブ / integration | 95 | Windows x64 CPython 3.14.2、R2固定モデル / fresh execution on the R2 model |
| Unit 7 F-U7-01 保存監査 / saved comparisons | 19組 / pairs | 同一R1証拠と当時のモデルで旧・修復監査器を比較 / both auditors applied to the same retained evidence and original R1 model |
| Unit 8 R8 受入 / acceptance | 247 | Windows x64 CPython 3.14.2、R8固定モデル。69＋24＋11＋26＋25＋18＋24＋50。最後の50は49と、それに依存する来歴比較1 / final 50 consist of 49 cases and one dependent provenance comparison |
| Unit 8 統合ライブ / integration | 69 | 同Windows・固定モデル。正常55、意図的違反12、証拠不足2。監査出力は66所見 / 55 normal, 12 intentional violations, two evidence gaps; 66 audit findings |
| Unit 8 最終独立境界 / independent boundary review | 20 | Linux CPython 3.13.5の診断用モデルでのライブ診断 / live diagnostic run with a separate Linux model |
| Unit 8 保存証拠再監査 / saved evidence | 57所見 / findings | 統合位置の保存証拠を独立再監査。R4 owner関連9所見の異環境再監査は未実施 / independent readback of saved integration evidence; cross-environment re-audit of the nine R4 owner-related findings was outside this result |

**開発側A / Developer route A.** 第3段階では候補だけを製品供給元とし、真正な内部試験材料を分離して247対照を検証する予定である。**第三者B / Public route B.** 固定ZIPと独立規範から基本69対照を検証する予定である。AとBには同じ69対照が含まれる。追加178の試験コード、原票、内部runは配布対象外である。Aの成功からBの成立は推定しない。For A, developers plan to test the candidate product against all 247 controls with separately supplied internal test materials. For B, the fixed ZIP and separate protocol supply the basic 69. The extra 178 require materials outside the distribution. A and B overlap and require independent verification.

## 修復記録 / Repair history

| 版・所見 / Revision | 直接修復と留保 / Resolution and limits |
|---|---|
| R2・F-U8-01〜03 | 元依頼と対象の意味束縛、版・位置に基づく先行条件、独立残差の根拠を修復。元の69中1件は所有者が旧期待の訂正を承認。 / Bound the original request to its target, prerequisites to edition and location, and independent residuals to evidence. The owner approved one correction to an earlier expectation among the 69. |
| R3・04、R4・05 | 解消した先行条件と残存する識別理由を分離し、条件別に候補を比較。 / Repaired residual necessity and candidate comparisons under the remaining conditions. |
| R5・06、R6・07 | 一方の条件の矛盾を保留し、他方の有効な問い形成・直接確認を維持。形成と計装で開発中に観測した障害も履歴に保持。 / Scoped conflict to its affected condition and retained inquiry and direct-check options elsewhere. Development failures involving formation and instrumentation remain part of the record. |
| R7・08・10 | 局所条件での問い更新と監査偽陽性を修復。当時09は未修復。 / Repaired local revision and an audit false positive. Finding 09 remained open at R7. |
| R8・09・11 | 旧問いに未反映の既知候補のPRE由来配送、別判断の改版、明示共通欄への依存検査を修復。 / Repaired PRE-sourced handoff, revision at a separate decision occasion, and checks of explicit shared-field dependencies. |

R8までにF-U8-01〜11の直接修復が成立した。A-3では、無関係または利用不可の候補の追加で直接確認から問い形成へ移る。これは観測済み設計境界である。最終独立検品の集約コードは可変入力への参照を保持していたため、各runの封印済みPREから原票を再構成した。訂正の対象は検品側の集約である。

All eleven findings received direct repairs by R8. A-3 records a design boundary: adding an unrelated or unavailable candidate can change a direct check into question formation. The final independent review corrected its aggregation after it retained references to mutable inputs. Reviewers reconstructed the affected inputs from each run’s sealed PRE.

[日本語手順](GUIDE_ja.md) · [English instructions](GUIDE_en.md) · [Public ID order](replay/ACCEPTED_IDS.json) · [0.3.0 evidence](../0.3.0/EVIDENCE.md)
