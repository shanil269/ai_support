"""Chat provider interface. No real provider exists until milestone 06; tests use a fake.
Whatever a provider returns is validated by the API before it is shown."""

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.contracts import HistoryMessage, Language


@dataclass(frozen=True)
class ProviderAnswer:
    answer: str
    source_ids: list[str]
    actions: list[dict[str, Any]] = field(default_factory=list)


class ProviderError(Exception):
    """Timeout, refusal, cut-off answer, or any other abnormal finish."""


class ChatProvider(Protocol):
    def answer(
        self, language: Language, message: str, history: list[HistoryMessage]
    ) -> ProviderAnswer: ...
