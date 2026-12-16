"""Build or check the knowledge index (data/knowledge/index.json).

  uv run python ../../scripts/build_index.py --check     # CI: index matches the corpus
  uv run python ../../scripts/build_index.py --write     # lexical-only index, no model
  AWS_PROFILE=... AWS_REGION=... uv run python ../../scripts/build_index.py \\
      --embed --table <name> --model <embedding-model-id>

--embed is the only paid path. It reserves the bounded cost of embedding every passage
on the month's budget first (refused inside the USD 0.50 client reserve), then calls
the embedding model once per passage and commits the vectors with the model ID,
vector size, and corpus digest. Run it yourself, only when the passages change.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app.budget import Caps, Prices  # noqa: E402
from app.content import data_dir  # noqa: E402
from app.retrieval import corpus_digest  # noqa: E402
from app.store import Store  # noqa: E402

LANGUAGES = ("en", "ja")
INDEX = "knowledge/index.json"


def _passages(language: str) -> list[dict[str, Any]]:
    path = data_dir() / f"knowledge/policies.{language}.json"
    data: list[dict[str, Any]] = json.loads(path.read_text("utf-8"))
    return data


def _corpus_version() -> int:
    manifest = json.loads((data_dir() / "knowledge/manifest.json").read_text("utf-8"))
    return int(manifest["corpus_version"])


def passage_text(passage: dict[str, Any]) -> str:
    return f"{passage['title']}\n{passage['body']}"


def embedding_cost_micro(prices: Prices | None = None) -> int:
    """Upper bound: one token per character (true for these EN and JA texts)."""
    chars = sum(len(passage_text(p)) for lang in LANGUAGES for p in _passages(lang))
    total = Fraction(chars) * (prices or Prices()).embedding_input
    return -(-total.numerator // total.denominator)


def build(embed: Callable[[str], Sequence[float]] | None, model: str | None) -> dict[str, Any]:
    languages: dict[str, Any] = {}
    dims = None
    for lang in LANGUAGES:
        passages = _passages(lang)
        vectors = [list(embed(passage_text(p))) for p in passages] if embed else None
        if vectors:
            dims = len(vectors[0])
        languages[lang] = {
            "corpus_sha256": corpus_digest(lang),  # type: ignore[arg-type]
            "source_ids": [p["source_id"] for p in passages],
            "vectors": vectors,
        }
    return {
        "corpus_version": _corpus_version(),
        "embedding_model": model,
        "dimensions": dims,
        "languages": languages,
    }


def check() -> list[str]:
    path = data_dir() / INDEX
    if not path.exists():
        return [f"{INDEX} is missing; run --write"]
    index = json.loads(path.read_text("utf-8"))
    problems = []
    if index.get("corpus_version") != _corpus_version():
        problems.append("corpus_version differs from data/knowledge/manifest.json")
    for lang in LANGUAGES:
        entry = index["languages"].get(lang, {})
        if entry.get("corpus_sha256") != corpus_digest(lang):  # type: ignore[arg-type]
            problems.append(f"{lang}: passages changed since the index was built")
        if entry.get("source_ids") != [p["source_id"] for p in _passages(lang)]:
            problems.append(f"{lang}: source IDs differ")
        vectors = entry.get("vectors")
        if vectors is not None and (
            len(vectors) != len(entry["source_ids"])
            or any(len(v) != index["dimensions"] for v in vectors)
        ):
            problems.append(f"{lang}: vectors do not match the passages or dimensions")
    return problems


def write(index: dict[str, Any]) -> None:
    (data_dir() / INDEX).write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n")


def embed_paid(store: Store, embed: Callable[[str], Sequence[float]], model: str, now: int) -> int:
    cost = embedding_cost_micro()
    if not store.reserve_script(cost, now, Caps()):
        print("Refused: the reservation would cut into the client reserve this month.")
        return 1
    print(f"Reserved {cost} micro-USD for embedding the corpus.")
    write(build(embed, model))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="build_index.py")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--embed", action="store_true")
    parser.add_argument("--table")
    parser.add_argument("--model")
    args = parser.parse_args()
    if args.check:
        problems = check()
        print("\n".join(problems) if problems else "Index matches the corpus.")
        return 1 if problems else 0
    if args.write:
        write(build(None, None))
        print(f"Wrote a lexical-only {INDEX}.")
        return 0
    if not (args.table and args.model):
        parser.error("--embed needs --table and --model")
    import boto3  # noqa: PLC0415

    from app.bedrock import BedrockEmbedder, bedrock_config  # noqa: PLC0415
    from app.store import DynamoStore  # noqa: PLC0415

    embedder = BedrockEmbedder(boto3.client("bedrock-runtime", config=bedrock_config()), args.model)
    store = DynamoStore(boto3.client("dynamodb"), args.table)
    return embed_paid(store, embedder, args.model, int(time.time()))


if __name__ == "__main__":
    raise SystemExit(main())
