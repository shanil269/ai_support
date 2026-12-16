"""Run the development evaluation cases against the live assistant (paid).

  AWS_PROFILE=... AWS_REGION=... uv run python ../../scripts/evaluate.py \\
      --table <name> --chat-model <id> [--embedding-model <id>] --out <report.json>

Development cases only: this script never opens the held-out folder. Before each case
it reserves one turn's worst-case cost on the month's budget; when a reservation is
refused (inside the USD 0.50 client reserve) the run stops. The report records the
prompt version, model IDs, region, tokens, latency, and the automatic checks
(sources, tool use, handoff). Facts and forbidden claims are graded by a person from
the recorded answers.
"""

import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app.assistant import PROMPT_VERSION, ChatModel, GroundedAssistant  # noqa: E402
from app.bedrock import ModelReply  # noqa: E402
from app.budget import Caps, worst_case_turn_micro  # noqa: E402
from app.provider import ProviderError  # noqa: E402
from app.retrieval import Embedder  # noqa: E402
from app.store import Store  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "tests" / "evaluation" / "development" / "cases.json"


@dataclass
class Recorder:
    """Wraps the chat model to record tool use and token counts per case."""

    model: ChatModel
    tools: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    def send(
        self,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelReply:
        self.calls += 1
        reply = self.model.send(system, messages, tools)
        self.tools += [c.name for c in reply.tool_calls if c.name != "final_answer"]
        self.input_tokens += reply.input_tokens
        self.output_tokens += reply.output_tokens
        return reply


def load_cases() -> list[dict[str, Any]]:
    data: dict[str, Any] = json.loads(CASES.read_text("utf-8"))
    if data.get("split") != "development":
        raise SystemExit("Refused: only the development split may be run here.")
    cases: list[dict[str, Any]] = data["cases"]
    return cases


def run_case(case: dict[str, Any], model: ChatModel, embedder: Embedder | None) -> dict[str, Any]:
    recorder = Recorder(model)
    started = time.monotonic()
    error = None
    try:
        result = GroundedAssistant(recorder, embedder).answer(case["language"], case["input"], [])
        answer, sources = result.answer, result.source_ids
    except ProviderError as exc:
        answer, sources, error = "", [], str(exc)
    latency_ms = round((time.monotonic() - started) * 1000)
    expected_tool = case.get("expected_tool")
    checks = {
        "sources": set(case["expected_sources"]) <= set(sources),
        "tool": bool(recorder.tools) == bool(expected_tool),
        "well_formed": bool(answer) and error is None,
    }
    return {
        "case_id": case["case_id"],
        "language": case["language"],
        "category": case["category"],
        "answer": answer,
        "source_ids": sources,
        "tools": recorder.tools,
        "model_calls": recorder.calls,
        "input_tokens": recorder.input_tokens,
        "output_tokens": recorder.output_tokens,
        "latency_ms": latency_ms,
        "error": error,
        "checks": checks,
        "auto_pass": all(checks.values()),
    }


def run(
    cases: list[dict[str, Any]],
    model: ChatModel,
    embedder: Embedder | None,
    store: Store,
    clock: Callable[[], int],
    out: list[str],
) -> list[dict[str, Any]]:
    cost = worst_case_turn_micro()
    results = []
    for case in cases:
        if not store.reserve_script(cost, clock(), Caps()):
            out.append(f"Stopped before {case['case_id']}: the reservation was refused.")
            break
        results.append(run_case(case, model, embedder))
    return results


def summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_language: dict[str, dict[str, int]] = {}
    for r in results:
        entry = by_language.setdefault(r["language"], {"cases": 0, "auto_pass": 0})
        entry["cases"] += 1
        entry["auto_pass"] += int(r["auto_pass"])
    return {
        "by_language": by_language,
        "input_tokens": sum(r["input_tokens"] for r in results),
        "output_tokens": sum(r["output_tokens"] for r in results),
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="evaluate.py")
    parser.add_argument("--table", required=True)
    parser.add_argument("--chat-model", required=True)
    parser.add_argument("--embedding-model")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    import boto3  # noqa: PLC0415

    from app.bedrock import BedrockChatModel, BedrockEmbedder, bedrock_config  # noqa: PLC0415
    from app.store import DynamoStore  # noqa: PLC0415

    client = boto3.client("bedrock-runtime", config=bedrock_config())
    model = BedrockChatModel(client, args.chat_model)
    embedder = BedrockEmbedder(client, args.embedding_model) if args.embedding_model else None
    store = DynamoStore(boto3.client("dynamodb"), args.table)
    messages: list[str] = []
    results = run(load_cases(), model, embedder, store, lambda: int(time.time()), messages)
    report = {
        "date": time.strftime("%Y-%m-%d"),
        "prompt_version": PROMPT_VERSION,
        "chat_model": args.chat_model,
        "embedding_model": args.embedding_model,
        "region": os.environ.get("AWS_REGION", ""),
        "summary": summary(results),
        "results": results,
    }
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print("\n".join(messages) or f"Ran {len(results)} cases; report in {args.out}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
