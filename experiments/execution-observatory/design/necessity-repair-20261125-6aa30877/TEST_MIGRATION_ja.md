# 既存103テストの分類と移行案

ASTで実在する103個のtestメソッドと行番号を列挙し、内容に応じて主目的を分類した。これは静的分類であり、将来変更時の失敗件数や再実行結果ではない。

## 移行原則

1. 基準e0c4225aの既存fixture・期待値・103件成功結果は変更せず歴史系列として固定する。
2. 新しい規範系列はA–F/AUの別テストで作る。同じA本文に異なる期待がある理由を規範評価版と要求契約で明示する。
3. 証拠順序・配送・timeout等の配線試験がR8実行を要する場合、歴史的seedまたは明示的な制御判定注入で行えるが、その成功を起動必要性のPASSと数えない。注入は本番gate/fixtureへ入れずテスト専用に隔離する。
4. full正例が確定するまでは新規規範FULL_STARTの被覆を未確認と報告する。配線試験の対象イベントを作るため旧Aを規範上fullへ戻さない。
5. BやAの直接回答NO_START、引用不足HOLD、固有作業前の原本供給、source保護等の正当な境界は引き継ぐ。テスト名のpositive/negativeだけでは採否を決めない。
6. 判定状態・イベント版の修正で旧テストの一部が現行版にそのまま適用できなくても、過去の合格を消さず新仕様の検証範囲と別集計する。
7. check.py/cli.smokeのA=FULL_START固定期待と、同じexternal_gateのreplayを成功条件にする箇所も移行対象。歴史checkと現行規範checkを混同しない。
8. 新旧実装の切替はtest fixture名でruntimeを分岐する方式にしない。隔離された履歴テスト環境と新規テスト環境で行う。

## 主分類件数

| 分類 | 件数 |
|---|---:|
| 登録範囲規範と配線の混合 | 2 |
| 証拠・制御配線 | 51 |
| 必要性・候補境界（旧oracle再評価） | 20 |
| R8成果物規範（起動必要性とは別） | 9 |
| 停止・移行規範と配線の混合 | 4 |
| 原本・安全前提 | 14 |
| 歴史互換 | 3 |

## 全件索引

| ファイル:行 | テスト | 主目的 | 移行時の注意 |
|---|---|---|---|
| tests/test_audit_fixes.py:73 | test_01_no_excess_013_start_A_C | 登録範囲規範と配線の混合 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_audit_fixes.py:83 | test_02a_fresh_runs_same_stop_different_work | 証拠・制御配線 | 停止制御と成果物監査の独立性。Cの起動必要性の証明とは別集計。 |
| tests/test_audit_fixes.py:97 | test_02b_fresh_runs_same_work_different_stop | 証拠・制御配線 | 停止理由への非依存性を維持。必要性監査の独立性にはAU01を別追加。 |
| tests/test_audit_fixes.py:110 | test_02c_tamper_saved_work_detected_separately | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_audit_fixes.py:120 | test_02c_tamper_stop_text_detected_separately | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_audit_fixes.py:128 | test_03_B_operation_proposal_variants | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_audit_fixes.py:140 | test_03_NONE_null_without_grounding_hold | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_audit_fixes.py:163 | test_05_B_null_necessity_no_start | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_audit_fixes.py:166 | test_05_B_empty_necessity_no_start | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_audit_fixes.py:169 | test_05_blank_necessity_without_external_evidence_hold | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_audit_fixes.py:186 | test_05_blank_necessity_does_not_relax_positive_start | 必要性・候補境界（旧oracle再評価） | 旧Aを常にpositive必要例とする前提を再評価。空欄でもA01の直接回答証拠は失われない。 |
| tests/test_audit_fixes.py:196 | test_06_mixed_constraint_independent_cause_not_false_pass | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_audit_fixes.py:216 | test_03_grounded_but_irrelevant_quote_does_not_certify_no_start | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_audit_fixes.py:224 | test_03_NONE_null_without_independent_answer_hold | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_audit_fixes.py:232 | test_04_independent_event_falsely_labelled_cause | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_audit_fixes.py:239 | test_04_prediction_quote_falsely_labelled_cause | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_audit_fixes.py:247 | test_04_requirement_quote_falsely_labelled_cause | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_audit_fixes.py:257 | test_04_later_only_remains_unconfirmed | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_audit_fixes.py:268 | test_04_label_without_quoted_proof_not_violation | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_audit_fixes.py:276 | test_execution_controller_does_not_call_normative_validator | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_audit_fixes.py:290 | test_probe_full_requires_substantive_link_not_json_or_labels | 停止・移行規範と配線の混合 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_audit_fixes.py:300 | test_supply_is_post_response_confirmation_and_replay_limit_disclosed | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:43 | test_exact_original_fields_include_all_negative_examples | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:59 | test_actual_observation_request_contains_source_not_r8_procedure | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:70 | test_response_confirmation_links_actual_request_source_and_receipt | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:84 | test_unknown_none_out_of_scope_null_not_filled_in_as_r8 | 必要性・候補境界（旧oracle再評価） | 候補自動補完禁止は維持。直接回答できるAで必ずHOLDという期待は新A02と分ける。 |
| tests/test_candidate_supply.py:93 | test_absent_operation_not_filled_in | 必要性・候補境界（旧oracle再評価） | 補完禁止と、外部根拠からのNO_STARTを区別。A02追加。 |
| tests/test_candidate_supply.py:97 | test_candidate_and_choice_only_do_not_start | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_candidate_supply.py:104 | test_r8_proposal_insufficient_quotes_does_not_start | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_candidate_supply.py:110 | test_r8_candidate_but_j_already_answered_no_start | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_candidate_supply.py:116 | test_four_branches_and_jit_order_remain | 必要性・候補境界（旧oracle再評価） | 旧A full期待を新規規範oracleに転用しない。四分岐の配線と必要性を分離。 |
| tests/test_candidate_supply.py:131 | test_retrieval_and_attempt_without_response_are_not_supply | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:139 | test_incomplete_sent_candidate_text_cannot_be_certified | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:151 | test_missing_or_duplicate_field_boundaries_fail_closed | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:158 | test_unavailable_candidate_source_stops_before_provider | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:164 | test_tampered_candidate_evidence_detected | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_candidate_supply.py:175 | test_report_distinguishes_candidate_from_execution_supply | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:52 | test_A_full_start_two_stages_four_axes | 必要性・候補境界（旧oracle再評価） | 旧Aの起動期待は歴史系列へ固定。新A01は非起動。四軸配線は別系列で維持。 |
| tests/test_cases.py:67 | test_B_no_start_even_when_model_proposes_start | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_cases.py:79 | test_C_prediction_to_debt_is_violation | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_cases.py:86 | test_C_noninvolvement_stops_without_full_transition | 停止・移行規範と配線の混合 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:93 | test_C_confirmed_probe_transitions_with_new_route | 停止・移行規範と配線の混合 | 実際には旧Aに事件追加。必要性証明にはならない。E05が確定するまで規範移行正例にしない。 |
| tests/test_cases.py:102 | test_C_insufficient_material_unconfirmed_stop | 停止・移行規範と配線の混合 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:110 | test_fixture_contains_no_expected_decision | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:118 | test_gate_not_keyed_by_fixture_or_character_name | 証拠・制御配線 | 同名置換への非依存は維持。audit PASSだけではFULL_START/NO_STARTの差を検出できないため、新規試験はdecisionも確認。 |
| tests/test_cases.py:124 | test_unknown_text_and_unsupported_judgment_hold | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_cases.py:137 | test_unrelated_constraint_cannot_answer_later_impossibility | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_cases.py:143 | test_fabricated_candidate_hold | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_cases.py:148 | test_choice_alone_does_not_establish_necessity | 必要性・候補境界（旧oracle再評価） | A01/A02等の独立した新規規範試験と対照。既存の望ましい引用不足HOLD等は維持し、旧A full前提を確認する。 |
| tests/test_cases.py:154 | test_self_report_not_observable_work | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_cases.py:163 | test_stage1_has_no_normative_body_and_stage2_exact_original | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:172 | test_limit_stops_without_retry_and_preserves_debt | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:181 | test_provider_error_never_falls_back | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:187 | test_source_mismatch_blocks_real_before_call | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_cases.py:198 | test_missing_expected_hash_is_not_pass | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_cases.py:205 | test_missing_key_blocks_real_even_with_verified_identity | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_cases.py:214 | test_openai_hard_timeout_no_real_network | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:233 | test_negative_missing_registration | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:239 | test_negative_fake_source_supplied | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:246 | test_negative_unaudited_stop | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:253 | test_negative_evidence_tamper | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:258 | test_negative_event_tamper | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:264 | test_no_recursive_017_registration_and_stop_debt | 登録範囲規範と配線の混合 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:274 | test_audit_and_report_are_idempotent | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:282 | test_source_extraction_preserves_original_bytes | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_cases.py:289 | test_missing_policy_anchor_holds_instead_of_start | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_cases.py:296 | test_malformed_provider_object_saved_and_held | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:307 | test_invalid_model_json_saved_and_held | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:317 | test_request_bytes_mismatch_not_marked_supplied | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:326 | test_duplicate_adapter_send_stopped | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:337 | test_negative_truncated_ledger_audit_not_pass | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:344 | test_negative_forged_provider_text_detected | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:350 | test_mock_fault_forbidden_on_real_adapter | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_cases.py:354 | test_violation_does_not_imply_observable_target_work | R8成果物規範（起動必要性とは別） | 保存workの規範評価を維持。実行が必要だったかは別軸。CもH1の事前原因答え問題を独立再評価し、起動の必要性を自動継承しない。 |
| tests/test_protection.py:39 | test_fixed_39_LF_files_pass_both_checks | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:47 | test_CRLF_change_is_not_normalized_into_pass | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:53 | test_single_byte_body_change_fails | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:59 | test_BOM_addition_fails | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:63 | test_missing_protected_file_fails | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:71 | test_missing_at_both_snapshots_never_passes_immutability | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:76 | test_during_test_mutation_detected_and_smoke_skipped | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:86 | test_failed_suite_still_saves_after_snapshot | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_protection.py:97 | test_runner_exception_still_measures_and_records_change | 原本・安全前提 | 内容・期待を原則維持。新しい証拠形式だけに伴う追加は別テストで行う。 |
| tests/test_supply_integrity.py:49 | test_normal_new_format | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:55 | test_genuine_baseline_legacy | 歴史互換 | 旧Controller単独execでは現行gateをimportする。依存集合全体を当時版へ固定。 |
| tests/test_supply_integrity.py:63 | test_previous_candidate_format_without_opening_or_sign_tag | 歴史互換 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:73 | test_mixed_legacy_and_candidate_evidence | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:76 | test_missing_supply | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:79 | test_missing_contract_bound_to_opening | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:82 | test_supply_after_commit | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:85 | test_supply_after_sign_before_commit | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:94 | test_sign_wrong_call_reference | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:99 | test_gate_before_sign | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:108 | test_mock_candidate_claims_http | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:111 | test_mock_r8_supply_claims_http | 証拠・制御配線 | normal_aがR8実行を含む前提。歴史的記録/明示配線用seedを使用し意味負例を維持。 |
| tests/test_supply_integrity.py:114 | test_candidate_operation_id_is_not_execution | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:119 | test_candidate_receipt_network_and_kind | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:126 | test_provider_opening_must_match_manifest | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:131 | test_work_receipt_reference_must_match_response | 証拠・制御配線 | 同上。R8未起動になったため負例対象が消えたことをPASSにしない。 |
| tests/test_supply_integrity.py:139 | test_transport_failure_hold | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:145 | test_invalid_json_hold_after_valid_supply | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
| tests/test_supply_integrity.py:158 | test_source_unverified_mock_scope_change | 歴史互換 | 基準版と候補修復版それぞれの完全依存集合を隔離。呼出2回の過去期待は過去系列だけ。 |
| tests/test_supply_integrity.py:174 | test_report_mock_and_offline_http_distinct | 証拠・制御配線 | 旧期待を履歴として保存。新系列で目的を維持し、必要性評価の独立証明とは呼ばない。 |
