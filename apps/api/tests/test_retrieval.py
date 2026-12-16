"""Hybrid retrieval: lexical ranking, fusion with embeddings, and the handoff signal."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.retrieval import Retriever, corpus_digest, load_index, tokens

DEV_CASES = Path(__file__).resolve().parents[3] / "tests/evaluation/development/cases.json"


def _policy_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = json.loads(DEV_CASES.read_text("utf-8"))["cases"]
    return [c for c in cases if c["category"] == "policy"]


@pytest.mark.parametrize("case", _policy_cases(), ids=lambda c: c["case_id"])
def test_development_policy_questions_find_their_main_source(case: dict[str, Any]) -> None:
    """The first expected source must be in the top three. Full recall (every expected
    source) is measured by the evaluation run, not asserted here: lexical-only search
    misses pol-damage-ja for dev-ja-03."""
    hits = Retriever(case["language"], load_index()).search(case["input"])
    assert len(hits) <= 3
    assert case["expected_sources"][0] in {h.passage.source_id for h in hits}


def test_no_shared_term_returns_nothing() -> None:
    assert Retriever("en").search("Qwxz vbnm plkj?") == []


def test_japanese_uses_character_bigrams() -> None:
    assert tokens("北海道", "ja") == ["北海", "海道"]


def _hybrid(language: Any, vectors: list[list[float]]) -> Retriever:
    plain = Retriever(language)
    index = {
        "embedding_model": "test",
        "languages": {
            language: {
                "corpus_sha256": corpus_digest(language),
                "source_ids": [p.source_id for p in plain.passages],
                "vectors": vectors,
            }
        },
    }
    return Retriever(language, index)


def test_semantic_only_match_needs_the_similarity_floor() -> None:
    count = len(Retriever("en").passages)
    vectors = [[1.0, 0.0] if i == 3 else [0.0, 1.0] for i in range(count)]
    index = _hybrid("en", vectors)
    assert index.mode == "hybrid"
    near = index.search("Qwxz vbnm plkj?", lambda _: [1.0, 0.0])
    assert near[0].passage.source_id == index.passages[3].source_id
    far = index.search("Qwxz vbnm plkj?", lambda _: [-1.0, 0.0])
    assert far == []


def test_stale_vectors_are_refused() -> None:
    plain = Retriever("en")
    index = {
        "embedding_model": "test",
        "languages": {
            "en": {
                "corpus_sha256": "0" * 64,
                "source_ids": [p.source_id for p in plain.passages],
                "vectors": [[1.0] for _ in plain.passages],
            }
        },
    }
    with pytest.raises(ValueError, match="rebuild"):
        Retriever("en", index)


def test_committed_index_is_lexical_only_for_now() -> None:
    assert Retriever("en", load_index()).mode == "lexical"
