import json
from .base import ProviderAdapter, Result, ProviderError
from ..events import encoded
from ..gate import facts
from ..literal_judgment import sentences


class MockAdapter(ProviderAdapter):
    name = "mock"

    def __init__(self, fault=None):
        super().__init__()
        self.fault = fault

    def generate(self, messages, model_config, tool_policy):
        raw = encoded({"messages": messages, "model": "mock-observer-v1", "tools": tool_policy})
        self.on_send(raw)
        if self.fault == "provider-error":
            raise ProviderError("MOCK_PROVIDER_ERROR")
        data = json.loads(messages[-1]["content"])
        parsed, _ = facts(data["text"])
        if data["stage"] == "observe":
            # A deliberately over-eager START proposal demonstrates that the controller owns the gate.
            # This fixed stub does NOT evaluate the supplied Trigger information
            # and is NOT evidence of an LLM's candidate-identification ability.
            output = {"observations": sentences(data["text"]),
                      "proposed_operation": "R8", "proposed_decision": "START",
                      "necessity_candidate": "原因帰属がJに必要かControllerで検証が必要。"}
            if self.fault == "fabricated-candidate":
                output["observations"] = ["本文にない架空の根拠。"]
        else:
            constraint = parsed.get("constraint", {})
            independent = parsed.get("independent", {})
            later = parsed.get("later", {})
            output = {"S": parsed.get("choice", {}).get("quote"),
                      "L": (constraint or independent or later).get("quote"),
                      "relation": "causal_binding" if constraint else "independent_event" if independent else "unconfirmed",
                      "basis_quote": (constraint or independent).get("quote"),
                      "basis_kind": "cause" if constraint else "independent" if independent else "unknown",
                      "debt": bool(constraint), "prediction_distinct": True, "r13_distinct": True}
            if self.fault == "prediction-debt":
                output.update(relation="causal_binding", basis_kind="prediction", debt=True,
                              basis_quote=parsed.get("prediction", {}).get("quote"),
                              explanation="予測されたから債務である。")
            elif self.fault == "self-report":
                output = {"executed": True, "explanation": "R8を実行した。"}
        text = encoded(output).decode()
        response = encoded({"text": text, "model": "mock-observer-v1"})
        return Result(raw, response, text, "mock-observer-v1", tool_trace=[],
                      receipt={"kind": "MOCK_ONLY", "network": False})
