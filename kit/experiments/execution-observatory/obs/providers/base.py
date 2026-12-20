from abc import ABC, abstractmethod
from dataclasses import dataclass


class ProviderError(RuntimeError):
    pass


class Hold(RuntimeError):
    pass


@dataclass
class Result:
    raw_request: bytes
    raw_response: bytes
    text: str
    model_actual: str
    usage: dict | None = None
    tool_trace: list | None = None
    receipt: dict | None = None


class ProviderAdapter(ABC):
    name = "abstract"

    def __init__(self):
        self.on_send = lambda raw: None

    @abstractmethod
    def generate(self, messages, model_config, tool_policy) -> Result:
        """No retries or implicit fallback; on_send receives the exact request bytes."""
        raise NotImplementedError
