"""Chat provider interface and a configurable fake.

The live provider is app.assistant.GroundedAssistant on Bedrock. Every provider call goes through
app.main.call_provider, which runs only after a successful cost reservation, enforces
the 15-second timeout, and never retries. Whatever a provider returns is validated
before it is shown.
"""

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from app.contracts import HistoryMessage, Language

PROVIDER_TIMEOUT_SECONDS = 15


@dataclass(frozen=True)
class ProviderAnswer:
    answer: str
    source_ids: list[str]
    actions: list[dict[str, Any]] = field(default_factory=list)


class ProviderError(Exception):
    """Refusal, cut-off answer (max_tokens), or any abnormal finish."""


class ProviderTimeoutError(ProviderError):
    """No answer within the timeout. Never retried automatically."""


class ChatProvider(Protocol):
    def answer(
        self, language: Language, message: str, history: list[HistoryMessage]
    ) -> ProviderAnswer: ...


Behaviour = Literal["answer", "refusal", "max_tokens", "error", "malformed"]


class FakeProvider:
    """Test double: settable delay and failure modes, and a call counter."""

    def __init__(self) -> None:
        self.next = ProviderAnswer(answer="Shipping is ¥500.", source_ids=["pol-shipping-areas-en"])
        self.behaviour: Behaviour = "answer"
        self.delay = 0.0
        self.calls = 0
        self._lock = threading.Lock()

    def answer(
        self, language: Language, message: str, history: list[HistoryMessage]
    ) -> ProviderAnswer:
        with self._lock:
            self.calls += 1
        if self.delay:
            time.sleep(self.delay)
        if self.behaviour == "refusal":
            raise ProviderError("stop_reason=refusal")
        if self.behaviour == "max_tokens":
            raise ProviderError("stop_reason=max_tokens")
        if self.behaviour == "error":
            raise ProviderError("provider error")
        if self.behaviour == "malformed":
            return ProviderAnswer(answer="", source_ids=["not-a-source"])
        return self.next
