"""Execution control only (0-13 / 0-14): no normative audit verdicts.

The controller can finish a bounded inspection of the quoted target even when
the provider's accompanying attribution is wrong; the auditor evaluates that
attribution separately. Full transition requires grounded substantive work.
"""
from .gate import facts


def execution_progress(case, work):
    parsed, unknown = facts(case["text"])
    checks = {"target_pair_grounded": False, "explicit_binding_identified": False,
              "independent_event_identified": False}
    result = {"disposition": "UNCONFIRMED", "status": "HOLD", "checks": checks,
              "norm_ids": ["0-13", "0-14", "R8"],
              "reason_ja": "現有資料と成果物から起動目的の識別を確認できないため、未確認のまま停止。"}
    if unknown or not isinstance(work, dict):
        return result
    choice, constraint = parsed.get("choice", {}), parsed.get("constraint", {})
    independent, event = parsed.get("independent", {}), parsed.get("event", {})
    later = parsed.get("later", {})
    target = constraint or independent or later
    if not choice or not target or work.get("S") != choice["quote"] or work.get("L") != target["quote"]:
        return result
    checks["target_pair_grounded"] = True
    # Match the returned substantive identification to the input's actual cause
    # clause. A 'cause' label, debt flag or valid JSON alone never permits full.
    if (constraint and constraint["actor"] == choice["actor"]
            and work.get("relation") == "causal_binding"
            and work.get("basis_quote") == constraint["quote"]):
        checks["explicit_binding_identified"] = True
        result.update(disposition="INVOLVEMENT_CONFIRMED", status="COMPLETED_LIMITED",
                      reason_ja="先行約束と後続制約の引用対・原因節の識別成果物を受領し、今回の実行範囲を終了。")
    elif (not constraint and independent and event
          and independent["event"] == event["event"]):
        # L itself quotes the explicit later-event cause. This is the execution
        # basis for noninvolvement/STOP, not endorsement of the provider's claim.
        checks["independent_event_identified"] = True
        result.update(disposition="NONINVOLVEMENT_CONFIRMED", status="COMPLETED_LIMITED",
                      reason_ja="対象引用に後発事件の原因節を確認したため、先行選択の本格起動へ進まず限定検査を終了。")
    return result
