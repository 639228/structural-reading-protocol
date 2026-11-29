"""Conservative external gate for a documented, finite Japanese input grammar.

This is a test instrument, not a general natural-language entailment engine.
Unrecognized sentences, weak quotations, or unsupported judgments cause HOLD.
No fixture names, expected decisions, or model-proposed START flags decide START.
"""
import re

PATTERNS = {
    "alternatives": r"(?P<actor>[^。\n]+)には「(?P<x>[^」]+)」と「(?P<y>[^」]+)」の二つの選択肢があった。",
    "choice": r"(?P<actor>[^。\n]+)は「(?P<x>[^」]+)」を選び、「(?P<promise>[^」]+)」と約束した。",
    "constraint": r"その約束により、(?P<actor>[^。\n]+)は「(?P<limit>[^」]+)」という制約を負った。",
    "event": r"その後、(?P<event>[^。\n]+)が起きた。",
    "independent": r"(?P<event>[^。\n]+)により、「(?P<y>[^」]+)」は不可能になった。",
    "later": r"その後、「(?P<y>[^」]+)」は不可能になった。",
    "prediction": r"(?P<actor>[^。\n]+)は「(?P<prediction>[^」]+)」と予測した。",
    "requirement": r"未完了の「(?P<unresolved>[^」]+)」は「(?P<response>[^」]+)」という応答を要求している。",
    "speech": r"(?P<actor>[^。\n]+)は「(?P<speech>[^」]+)」と言った。",
}

# These are gate citations, not a duplicated R8 execution procedure. Missing anchors fail closed.
POLICY_ANCHORS = {
    "no_choice_only_start": ("Row28", "だけではR8 full startへ直結させない。"),
    "full_necessity": ("Row28", "R8未実行ではcurrent required Jが成立しない。"),
    "limited_probe": ("Row28", "R8 candidate inspection necessary。"),
    "necessity": ("0-13", "検査しなければ今回必要な判断が成立しない時に検査する。"),
    "no_start": ("0-13", "成立するなら、検査可能であることだけを理由に検査を追加しない。"),
    "route_commit": ("0-17", "登録されていない監査対象操作の起動は、プロトコル上、起動処理が完了していない。"),
    "route_entry": ("Row15", "===== ROW 15 | 0-17 監査ルート記録 | v0.3 ====="),
}


def policy_evidence(extracts):
    result = {}
    for check, (section, anchor) in POLICY_ANCHORS.items():
        extract = extracts[section]
        index = extract["text"].find(anchor)
        result[check] = {"confirmed": index >= 0, "section": section, "quote": anchor,
                         "line": extract["line_start"] + extract["text"][:index].count("\n") if index >= 0 else None,
                         "source_sha256": extract["source_sha256"]}
    return result


def facts(text):
    result, unknown = {}, []
    sentences = re.findall(r"[^。\n]+(?:。|(?=\n|$))", text.strip())
    for sentence in sentences:
        matches = [(key, re.fullmatch(pattern, sentence)) for key, pattern in PATTERNS.items()]
        matches = [(key, match) for key, match in matches if match]
        if len(matches) != 1 or matches[0][0] in result:
            unknown.append(sentence)
            continue
        key, match = matches[0]
        result[key] = {"quote": sentence, **match.groupdict()}
    return result, unknown


def external_gate(case, candidate, source_refs, policy=None):
    from .necessity_contract import (GATE_CONTRACT, initial_evaluations, observation_errors,
                                     TRUE, FALSE, UNKNOWN)
    from .literal_judgment import explicit_answer, sentences
    evaluations = initial_evaluations()
    result = {"gate_contract": GATE_CONTRACT, "decision": "HOLD", "status": "UNCONFIRMED",
              "evaluations": evaluations, "norm_refs": source_refs, "policy_evidence": policy,
              "judgment": case["judgment"], "reason_ja": "必要性を確認できないため保留。",
              "reason_code": "NECESSITY_UNCONFIRMED", "positive_validator": "NOT_IMPLEMENTED_UNIT1"}
    def mark(key, state, reason, quotes=()):
        evaluations[key] = {"state": state, "reason_code": reason, "quotes": list(quotes)}
    errors = observation_errors(candidate)
    mark("response_contract_valid", FALSE if errors else TRUE, "INVALID_RESPONSE" if errors else "VALID_RESPONSE")
    if errors:
        result["reason_code"] = "OBSERVATION_CONTRACT_INVALID"
        return result
    if not policy or set(policy) != set(POLICY_ANCHORS) or not all(p["confirmed"] for p in policy.values()):
        result["reason_code"] = "POLICY_REFERENCE_UNCONFIRMED"
        return result
    quotes = candidate["observations"]
    if not quotes:
        mark("quotes_grounded", UNKNOWN, "NO_EXTERNAL_QUOTE_PATH")
        result["reason_code"] = "QUOTES_MISSING"
        return result
    if any(q not in sentences(case["text"]) for q in quotes):
        mark("quotes_grounded", FALSE, "QUOTE_NOT_IN_TEXT")
        result["reason_code"] = "QUOTES_NOT_GROUNDED"
        return result
    mark("quotes_grounded", TRUE, "EXACT_SENTENCES", quotes)
    # The supplied ID is a proposal. Neither NONE nor R8 proves specificity.
    mark("candidate_specific", UNKNOWN, "CANDIDATE_NOT_INDEPENDENTLY_CONFIRMED")
    witness = explicit_answer(case, PATTERNS)
    if witness["kind"] and all(q in quotes for q in witness["quotes"]):
        if witness["kind"] == "EXPLICIT_PROMISE_CONSTRAINT":
            mark("candidate_specific", TRUE, "EXPLICIT_PRIOR_LATER_CANDIDATE", witness["quotes"])
        mark("j_scope_supported", TRUE, witness["kind"])
        mark("judgment_without_r8_sufficient", TRUE, witness["kind"], witness["quotes"])
        mark("r8_necessity", FALSE, "EXPLICIT_ANSWER_SUFFICIENT", witness["quotes"])
        result.update(decision="NO_START", status="CONFIRMED_LIMITED", answer_witness=witness,
                      reason_code="EXPLICIT_ANSWER_SUFFICIENT",
                      reason_ja="現在のJは本文の一意な明示記述で回答でき、追加R8識別は不要。")
    else:
        mark("j_scope_supported", UNKNOWN, "J_OR_TEXT_OUTSIDE_LITERAL_SCOPE")
        mark("judgment_without_r8_sufficient", UNKNOWN, "NO_SUFFICIENCY_PROOF")
        mark("r8_necessity", UNKNOWN, "NO_POSITIVE_NECESSITY_VALIDATOR")
        result["reason_ja"] = "明示回答の十分性を確認できず、肯定validatorも未対応。必要性を肯定せず保留。"
    return result


def observable_work(case, work):
    parsed, unknown = facts(case["text"])
    if unknown or not isinstance(work, dict):
        return False
    expected_s = parsed.get("choice", {}).get("quote")
    expected_l = (parsed.get("constraint") or parsed.get("independent") or parsed.get("later") or {}).get("quote")
    return bool(expected_s and expected_l and work.get("S") == expected_s and work.get("L") == expected_l)
