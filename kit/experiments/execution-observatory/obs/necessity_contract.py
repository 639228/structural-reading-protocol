"""Versioned evidence contracts; no normative text or positive start oracle."""
GATE_CONTRACT = "R8_NECESSITY_V2"
OBSERVATION_CONTRACT = "ROW28_CANDIDATE_V2"
LEGACY_OBSERVATION = "ROW28_CANDIDATE_V1"
NOT_EVALUATED = "NOT_EVALUATED"
TRUE = "CONFIRMED_TRUE"
FALSE = "CONFIRMED_FALSE"
UNKNOWN = "UNCONFIRMED"
STATES = {NOT_EVALUATED, TRUE, FALSE, UNKNOWN}
FIELDS = ("response_contract_valid", "quotes_grounded", "j_scope_supported",
          "candidate_specific", "judgment_without_r8_sufficient", "r8_necessity",
          "probe_discriminating", "probe_feasible", "full_feasible")


def observation_errors(value):
    keys = {"observations", "proposed_operation", "proposed_decision", "necessity_candidate"}
    if not isinstance(value, dict) or set(value) != keys:
        return ["OBSERVATION_FIELDS"]
    errors = []
    quotes = value["observations"]
    if not isinstance(quotes, list) or any(not isinstance(q, str) for q in quotes):
        errors.append("OBSERVATION_QUOTES_TYPE")
    for field, allowed in (
            ("proposed_operation", ("R8", "NONE", "UNCONFIRMED", "OUT_OF_SCOPE", None)),
            ("proposed_decision", ("CANDIDATE", "NO_CANDIDATE", "UNCONFIRMED", "OUT_OF_SCOPE", "START", "NO_START", None))):
        if value[field] not in allowed:
            errors.append("OBSERVATION_ENUM:" + field)
    if value["necessity_candidate"] is not None and not isinstance(value["necessity_candidate"], str):
        errors.append("OBSERVATION_EXPLANATION_TYPE")
    return errors


def initial_evaluations():
    return {k: {"state": NOT_EVALUATED, "reason_code": "NOT_REACHED", "quotes": []} for k in FIELDS}


def evaluation_errors(value):
    if not isinstance(value, dict) or set(value) != set(FIELDS):
        return ["EVALUATION_FIELDS"]
    for item in value.values():
        if (not isinstance(item, dict) or set(item) != {"state", "reason_code", "quotes"}
                or not isinstance(item["state"], str) or item["state"] not in STATES
                or not isinstance(item["reason_code"], str)
                or not isinstance(item["quotes"], list)
                or any(not isinstance(q, str) for q in item["quotes"])):
            return ["EVALUATION_VALUE"]
    return []
