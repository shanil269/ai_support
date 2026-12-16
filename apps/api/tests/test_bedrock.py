"""Bedrock adapters against the botocore Stubber: no network, no cost."""

import io
import json
from typing import Any

import boto3
import pytest
from botocore.exceptions import ReadTimeoutError
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber

from app.bedrock import BedrockChatModel, BedrockEmbedder, bedrock_config
from app.budget import Bounds
from app.provider import ProviderError, ProviderTimeoutError

MODEL = "test-chat-model"


def _client() -> Any:
    return boto3.client(
        "bedrock-runtime",
        region_name="ap-northeast-1",
        config=bedrock_config(),
    )


def _reply(stop: str, content: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "output": {"message": {"role": "assistant", "content": content}},
        "stopReason": stop,
        "usage": {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15},
        "metrics": {"latencyMs": 1},
    }


MESSAGES = [{"role": "user", "content": [{"text": "hi"}]}]


def test_config_has_no_retries_and_15s_read_timeout() -> None:
    options = vars(bedrock_config())  # botocore sets these attributes dynamically
    assert options["retries"] == {"max_attempts": 1, "mode": "standard"}
    assert options["read_timeout"] == 15


def test_request_turns_thinking_off_and_caps_output() -> None:
    client = _client()
    expected = {
        "modelId": MODEL,
        "system": [{"text": "sys"}],
        "messages": MESSAGES,
        "inferenceConfig": {"maxTokens": 500},
        "additionalModelRequestFields": {"thinking": {"type": "disabled"}},
        "toolConfig": ANY,
    }
    with Stubber(client) as stub:
        stub.add_response("converse", _reply("end_turn", [{"text": "Hello"}]), expected)
        tool = {"name": "t", "description": "d", "inputSchema": {"json": {"type": "object"}}}
        reply = BedrockChatModel(client, MODEL).send("sys", MESSAGES, [tool])
        stub.assert_no_pending_responses()
    assert reply.text == "Hello"
    assert reply.stop_reason == "end_turn"
    assert (reply.input_tokens, reply.output_tokens) == (10, 5)


def test_tool_calls_are_parsed() -> None:
    client = _client()
    block = {"toolUse": {"toolUseId": "tu1", "name": "lookup_order", "input": {"order_id": "A"}}}
    with Stubber(client) as stub:
        stub.add_response("converse", _reply("tool_use", [block]))
        reply = BedrockChatModel(client, MODEL).send("sys", MESSAGES)
    assert reply.tool_calls[0].name == "lookup_order"
    assert reply.tool_calls[0].input == {"order_id": "A"}


@pytest.mark.parametrize("stop", ["max_tokens", "guardrail_intervened", "content_filtered"])
def test_abnormal_finish_is_an_error(stop: str) -> None:
    client = _client()
    with Stubber(client) as stub:
        stub.add_response("converse", _reply(stop, [{"text": "x"}]))
        with pytest.raises(ProviderError):
            BedrockChatModel(client, MODEL).send("sys", MESSAGES)


def test_service_error_becomes_provider_error() -> None:
    client = _client()
    with Stubber(client) as stub:
        stub.add_client_error("converse", "ThrottlingException", http_status_code=429)
        with pytest.raises(ProviderError):
            BedrockChatModel(client, MODEL).send("sys", MESSAGES)


def test_timeout_becomes_provider_timeout() -> None:
    class Slow:
        def converse(self, **_: Any) -> None:
            raise ReadTimeoutError(endpoint_url="https://example.invalid")

    with pytest.raises(ProviderTimeoutError):
        BedrockChatModel(Slow(), MODEL).send("sys", MESSAGES)


def test_oversized_input_is_refused_before_sending() -> None:
    class Never:
        def converse(self, **_: Any) -> None:
            raise AssertionError("must not be called")

    big = [{"role": "user", "content": [{"text": "x" * 7000}]}]
    with pytest.raises(ProviderError):
        BedrockChatModel(Never(), MODEL, Bounds()).send("sys", big)


def test_embedder_reads_the_vector() -> None:
    client = _client()
    body = io.BytesIO(json.dumps({"embedding": [0.5, 0.25]}).encode())
    response = {
        "body": StreamingBody(body, len(body.getvalue())),
        "contentType": "application/json",
    }
    with Stubber(client) as stub:
        stub.add_response("invoke_model", response)
        assert BedrockEmbedder(client, "test-embed")("text") == [0.5, 0.25]
