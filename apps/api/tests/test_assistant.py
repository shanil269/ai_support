"""GroundedAssistant with a scripted model: no network, no cost."""

from dataclasses import replace
from typing import Any, Literal

import pytest
from conftest import Env, auth

from app.assistant import GroundedAssistant, handoff
from app.bedrock import ModelReply, ToolCall
from app.budget import month_key
from app.contracts import HistoryMessage
from app.main import bedrock_provider
from app.settings import Settings


class ScriptedModel:
    def __init__(self, *replies: ModelReply) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []

    def send(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelReply:
        self.requests.append({"system": system, "messages": messages, "tools": tools})
        return self.replies.pop(0)


def final(answer: str, source_ids: list[str], action: dict[str, Any] | None = None) -> ModelReply:
    args: dict[str, Any] = {"answer": answer, "source_ids": source_ids}
    if action:
        args["action"] = action
    block = {"toolUse": {"toolUseId": "f1", "name": "final_answer", "input": args}}
    return ModelReply("tool_use", "", [ToolCall("f1", "final_answer", args)], [block])


def lookup(order_id: str, code: str) -> ModelReply:
    args = {"order_id": order_id, "verification_code": code}
    block = {"toolUse": {"toolUseId": "l1", "name": "lookup_order", "input": args}}
    return ModelReply("tool_use", "", [ToolCall("l1", "lookup_order", args)], [block])


POLICY_Q = "How long does delivery to Hokkaido take after my order ships?"


def test_no_evidence_hands_off_without_a_model_call() -> None:
    model = ScriptedModel()
    answer = GroundedAssistant(model).answer("en", "Qwxz vbnm plkj?", [])
    assert answer == handoff("en") and answer.source_ids == []
    assert model.requests == []


def test_policy_answer_cites_a_retrieved_passage() -> None:
    model = ScriptedModel(final("Usually 2–3 days.", ["pol-delivery-estimates-en"]))
    answer = GroundedAssistant(model).answer("en", POLICY_Q, [])
    assert answer.source_ids == ["pol-delivery-estimates-en"]
    request = model.requests[0]
    assert "pol-delivery-estimates-en" in request["messages"][-1]["content"][0]["text"]
    assert [t["name"] for t in request["tools"]] == ["lookup_order", "final_answer"]


def test_citing_a_passage_not_supplied_this_turn_is_malformed() -> None:
    model = ScriptedModel(final("Returns are free.", ["pol-returns-en"]))
    answer = GroundedAssistant(model).answer("en", POLICY_Q, [])
    assert answer.answer == ""  # the API turns this into malformed_response


def test_plain_text_without_final_answer_is_malformed() -> None:
    model = ScriptedModel(ModelReply("end_turn", "Sure!", [], [{"text": "Sure!"}]))
    assert GroundedAssistant(model).answer("en", POLICY_Q, []).answer == ""


def test_order_lookup_adds_the_status_policy_as_trusted_context() -> None:
    model = ScriptedModel(
        lookup("YZ-24004", "2048"),
        final("Your order is delayed.", ["pol-delays-en"]),
    )
    answer = GroundedAssistant(model).answer("en", "Where is order YZ-24004? Code 2048.", [])
    assert answer.source_ids == ["pol-delays-en"]
    assert len(model.requests) == 2
    second = model.requests[1]
    assert [t["name"] for t in second["tools"]] == ["final_answer"]
    result = second["messages"][-1]["content"][0]["toolResult"]["content"][0]["text"]
    assert '"status":"delayed"' in result and "pol-delays-en" in result
    assert "verification_code" not in result  # the code never goes back to the model


def test_wrong_code_returns_not_found_and_no_extra_source() -> None:
    model = ScriptedModel(
        lookup("YZ-24004", "0000"),
        final("I couldn't find that order.", []),
    )
    answer = GroundedAssistant(model).answer("en", "Where is order YZ-24004? Code 0000.", [])
    result = model.requests[1]["messages"][-1]["content"][0]["toolResult"]["content"][0]["text"]
    assert result == "<order>not_found</order>"
    assert answer.source_ids == []


def test_second_lookup_is_not_allowed() -> None:
    model = ScriptedModel(lookup("YZ-24004", "2048"), lookup("YZ-24001", "4821"))
    answer = GroundedAssistant(model).answer("en", "Order YZ-24004 code 2048", [])
    assert answer.answer == "" and len(model.requests) == 2


def test_unknown_tool_is_malformed() -> None:
    reply = ModelReply("tool_use", "", [ToolCall("x", "run_sql", {"q": "drop"})], [])
    model = ScriptedModel(reply)
    assert GroundedAssistant(model).answer("en", POLICY_Q, []).answer == ""


def test_ticket_draft_action_is_passed_on() -> None:
    action = {"type": "ticket_draft", "order_id": "YZ-24003", "summary": "Mug arrived broken."}
    model = ScriptedModel(final("I drafted a request.", ["pol-damage-en"], action))
    answer = GroundedAssistant(model).answer("en", "My mug arrived damaged and broken.", [])
    assert answer.actions == [action]


def test_japanese_turn_uses_japanese_passages() -> None:
    model = ScriptedModel(final("2〜3日です。", ["pol-delivery-estimates-ja"]))
    answer = GroundedAssistant(model).answer("ja", "北海道への配送は何日かかりますか？", [])
    assert answer.source_ids == ["pol-delivery-estimates-ja"]
    assert "Japanese" in model.requests[0]["system"]


ROLES: list[Literal["user", "assistant"]] = ["user", "assistant"]


def test_history_is_trimmed_to_fit_and_starts_with_user() -> None:
    long = "x" * 790
    history = [
        HistoryMessage(
            role=r, text=long, turn=i // 2 + 1, signature="s" if r == "assistant" else None
        )
        for i, r in enumerate(ROLES * 6)
    ]
    model = ScriptedModel(final("Usually 2–3 days.", ["pol-delivery-estimates-en"]))
    GroundedAssistant(model).answer("en", POLICY_Q, history)
    messages = model.requests[0]["messages"]
    assert messages[0]["role"] == "user" and len(messages) < 13
    roles = [m["role"] for m in messages]
    assert all(a != b for a, b in zip(roles, roles[1:], strict=False))


@pytest.mark.parametrize("bad", ["../etc", "YZ-1", "YZ-240041"])
def test_invalid_order_id_is_not_looked_up(bad: str) -> None:
    model = ScriptedModel(lookup(bad, "2048"), final("Please check the number.", []))
    GroundedAssistant(model).answer("en", "Order YZ-24004 code 2048", [])
    result = model.requests[1]["messages"][-1]["content"][0]["toolResult"]["content"][0]["text"]
    assert result == "<order>not_found</order>"


# --- through the API: reserved first, validated after -----------------------------


def _chat(env: Env, message: str) -> Any:
    _, code = env.add_invite()
    token = env.start(code)
    env.clock.advance(5)
    return env.client.post(
        "/chat", headers=auth(token), json={"language": "en", "message": message, "history": []}
    )


def test_api_hands_off_with_a_reserved_turn_and_no_model_call(env: Env) -> None:
    model = ScriptedModel()
    env.services.provider = GroundedAssistant(model)
    response = _chat(env, "Qwxz vbnm plkj?")
    assert response.status_code == 200
    assert response.json()["source_ids"] == [] and model.requests == []
    month = env.store.usage("USAGE#GLOBAL", f"MONTH#{month_key(env.clock())}", env.clock())
    assert month.turns == 1


def test_api_answers_with_a_valid_citation(env: Env) -> None:
    env.services.provider = GroundedAssistant(
        ScriptedModel(final("Usually 2–3 days.", ["pol-delivery-estimates-en"]))
    )
    response = _chat(env, POLICY_Q)
    assert response.status_code == 200
    assert response.json()["source_ids"] == ["pol-delivery-estimates-en"]


def test_api_rejects_an_unsupplied_citation(env: Env) -> None:
    env.services.provider = GroundedAssistant(
        ScriptedModel(final("Returns are free.", ["pol-returns-en"]))
    )
    response = _chat(env, POLICY_Q)
    assert response.status_code == 503
    assert response.json()["error"] == "malformed_response"


def test_bedrock_provider_only_with_a_configured_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-northeast-1")
    base = Settings(app_env="development", ssm_prefix="/p", table_name="", site_origin="")
    assert bedrock_provider(base) is None
    provider = bedrock_provider(replace(base, chat_model_id="test-chat"))
    assert isinstance(provider, GroundedAssistant)
