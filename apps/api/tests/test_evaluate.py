"""scripts/evaluate.py with a fake model: every case reserved first, no network."""

import re
from typing import Any

import evaluate

from app.bedrock import ModelReply, ToolCall
from app.budget import Caps, month_key, worst_case_turn_micro
from app.store import MemoryStore

NOW = 1_800_000_000


class CiteFirstPassage:
    """Answers with the first passage it was given; counts its calls."""

    def __init__(self) -> None:
        self.calls = 0

    def send(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelReply:
        self.calls += 1
        found = re.findall(r'source_id="([^"]+)"', messages[-1]["content"][0]["text"])
        args = {"answer": "Answer.", "source_ids": found[:1]}
        return ModelReply("tool_use", "", [ToolCall("f", "final_answer", args)], [], 100, 20)


def test_every_case_is_reserved_before_it_runs() -> None:
    cases = evaluate.load_cases()
    store = MemoryStore()
    out: list[str] = []
    results = evaluate.run(cases, CiteFirstPassage(), None, store, lambda: NOW, out)
    assert len(results) == len(cases) == 12 and out == []
    month = store.usage("USAGE#GLOBAL", f"MONTH#{month_key(NOW)}", NOW)
    assert month.cost_micro == 12 * worst_case_turn_micro()
    summary = evaluate.summary(results)
    assert summary["by_language"]["en"]["cases"] == 6
    assert summary["input_tokens"] == 100 * sum(r["model_calls"] for r in results)


def test_run_stops_when_the_reservation_is_refused() -> None:
    caps = Caps()
    store = MemoryStore()
    room = 2 * worst_case_turn_micro()
    assert store.reserve_script(
        caps.monthly_budget_micro - caps.client_reserve_micro - room, NOW, caps
    )
    model = CiteFirstPassage()
    out: list[str] = []
    results = evaluate.run(evaluate.load_cases(), model, None, store, lambda: NOW, out)
    assert len(results) == 2 and "refused" in out[0]


def test_only_the_development_split_is_loaded() -> None:
    assert evaluate.CASES.parent.name == "development"
    assert all(c["case_id"].startswith("dev-") for c in evaluate.load_cases())
