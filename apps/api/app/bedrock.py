"""Amazon Bedrock adapters: the chat model (Converse API) and the embedding model.

Both run only after a cost reservation (app.main.call_provider or a paid script). The
client config allows no retries and a 15-second read timeout, so one turn can never
cost more than its reservation. Model IDs come from the environment, never from code.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, ReadTimeoutError

from app.budget import Bounds
from app.provider import PROVIDER_TIMEOUT_SECONDS, ProviderError, ProviderTimeoutError

DEFAULT_BOUNDS = Bounds()
NORMAL_FINISH = frozenset({"end_turn", "tool_use"})
EMBEDDING_DIMENSIONS = 512


def bedrock_config() -> Config:
    return Config(
        read_timeout=PROVIDER_TIMEOUT_SECONDS,
        connect_timeout=5,
        retries={"max_attempts": 1, "mode": "standard"},  # one attempt: no retries
    )


@dataclass(frozen=True)
class ToolCall:
    tool_use_id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ModelReply:
    stop_reason: str
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    content: list[dict[str, Any]] = field(default_factory=list)  # to send back as history
    input_tokens: int = 0
    output_tokens: int = 0


def input_size(system: str, messages: Sequence[dict[str, Any]]) -> int:
    """Upper bound on input tokens: one per character (true for these EN and JA texts)."""
    return len(system) + len(json.dumps(messages, ensure_ascii=False))


class BedrockChatModel:
    def __init__(self, client: Any, model_id: str, bounds: Bounds = DEFAULT_BOUNDS) -> None:
        self._client = client
        self._model_id = model_id
        self._bounds = bounds

    def send(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelReply:
        if input_size(system, messages) > self._bounds.input_tokens:
            raise ProviderError("input over the per-call bound")
        request: dict[str, Any] = {
            "modelId": self._model_id,
            "system": [{"text": system}],
            "messages": messages,
            "inferenceConfig": {"maxTokens": self._bounds.output_tokens},
            "additionalModelRequestFields": {"thinking": {"type": "disabled"}},
        }
        if tools:
            request["toolConfig"] = {
                "tools": [{"toolSpec": t} for t in tools],
                "toolChoice": {"auto": {}},
            }
        try:
            response = self._client.converse(**request)
        except ReadTimeoutError as exc:
            raise ProviderTimeoutError("provider timeout") from exc
        except (ClientError, BotoCoreError) as exc:
            raise ProviderError(type(exc).__name__) from exc
        stop = str(response.get("stopReason", ""))
        if stop not in NORMAL_FINISH:
            raise ProviderError(f"stop_reason={stop}")
        content: list[dict[str, Any]] = response["output"]["message"]["content"]
        text = "".join(block["text"] for block in content if "text" in block)
        calls = [
            ToolCall(b["toolUse"]["toolUseId"], b["toolUse"]["name"], dict(b["toolUse"]["input"]))
            for b in content
            if "toolUse" in b
        ]
        usage = response.get("usage", {})
        return ModelReply(
            stop_reason=stop,
            text=text,
            tool_calls=calls,
            content=content,
            input_tokens=int(usage.get("inputTokens", 0)),
            output_tokens=int(usage.get("outputTokens", 0)),
        )


class BedrockEmbedder:
    """Titan Text Embeddings V2: normalized vectors of EMBEDDING_DIMENSIONS floats."""

    def __init__(self, client: Any, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    def __call__(self, text: str) -> list[float]:
        body = {"inputText": text, "dimensions": EMBEDDING_DIMENSIONS, "normalize": True}
        try:
            response = self._client.invoke_model(
                modelId=self._model_id,
                body=json.dumps(body),
                contentType="application/json",
                accept="application/json",
            )
        except ReadTimeoutError as exc:
            raise ProviderTimeoutError("embedding timeout") from exc
        except (ClientError, BotoCoreError) as exc:
            raise ProviderError(type(exc).__name__) from exc
        vector = json.loads(response["body"].read())["embedding"]
        return [float(x) for x in vector]
