"""Hybrid retrieval over the approved passages of one language, all in memory.

Lexical: BM25 over English words, or over Japanese character bigrams.
Semantic: cosine similarity between the query embedding and the committed passage
embeddings (data/knowledge/index.json), when an embedder and vectors exist.
Fusion: weighted reciprocal rank fusion (lexical 0.3, semantic 1.0; milestone 02).
At most three passages are returned. Without embeddings this is lexical-only and is
reported as such; it is never called vector search.
"""

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from typing import Any

from app.content import data_dir
from app.contracts import Language

RRF_K = 60
LEXICAL_WEIGHT = 0.3
SEMANTIC_WEIGHT = 1.0
TOP_K = 3
# With no shared term, a passage must be at least this close in meaning (cosine of
# normalized vectors). A starting value; tuned on the development cases with real
# embeddings.
MIN_SIMILARITY = 0.35
BM25_K1 = 1.5
BM25_B = 0.75
EN_STOP = frozenset(
    "a an the and or of to in on for is are was it i my me you your we our can do does "
    "with at by be this that have has from as if not".split()
)
JA_DROP = re.compile(r"[\s、。「」『』（）()・：:？?！!,.，．]")

Embedder = Callable[[str], Sequence[float]]


@dataclass(frozen=True)
class Passage:
    source_id: str
    topic_id: str
    title: str
    body: str
    version: int


@dataclass(frozen=True)
class Hit:
    passage: Passage
    lexical_score: float


def tokens(text: str, language: Language) -> list[str]:
    if language == "en":
        return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in EN_STOP]
    chars = JA_DROP.sub("", text.lower())
    return [chars[i : i + 2] for i in range(len(chars) - 1)]


class Bm25:
    def __init__(self, documents: list[list[str]]) -> None:
        self.docs = [Counter(d) for d in documents]
        self.lengths = [len(d) for d in documents]
        self.average = sum(self.lengths) / max(len(documents), 1)
        frequency: Counter[str] = Counter()
        for doc in self.docs:
            frequency.update(doc.keys())
        n = len(documents)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in frequency.items()}

    def scores(self, query: list[str]) -> list[float]:
        result = []
        for doc, length in zip(self.docs, self.lengths, strict=True):
            score = 0.0
            for term in query:
                tf = doc.get(term, 0)
                if tf:
                    norm = tf + BM25_K1 * (1 - BM25_B + BM25_B * length / self.average)
                    score += self.idf[term] * tf * (BM25_K1 + 1) / norm
            result.append(score)
        return result


def corpus_digest(language: Language) -> str:
    raw = (data_dir() / f"knowledge/policies.{language}.json").read_bytes()
    return hashlib.sha256(raw).hexdigest()


def _rank(scores: Sequence[float]) -> list[int]:
    return sorted(range(len(scores)), key=lambda i: -scores[i])


def _fuse(lexical: list[int], semantic: list[int]) -> list[int]:
    fused: dict[int, float] = {}
    for ranking, weight in ((lexical, LEXICAL_WEIGHT), (semantic, SEMANTIC_WEIGHT)):
        for rank, index in enumerate(ranking):
            fused[index] = fused.get(index, 0.0) + weight / (RRF_K + rank + 1)
    return sorted(fused, key=lambda i: -fused[i])


class Retriever:
    def __init__(self, language: Language, index: dict[str, Any] | None = None) -> None:
        raw = json.loads((data_dir() / f"knowledge/policies.{language}.json").read_text("utf-8"))
        self.language: Language = language
        self.passages = [
            Passage(p["source_id"], p["topic_id"], p["title"], p["body"], p["version"]) for p in raw
        ]
        self.bm25 = Bm25([tokens(f"{p.title} {p.body}", language) for p in self.passages])
        self.vectors: list[list[float]] | None = None
        self.embedding_model: str | None = None
        entry = (index or {}).get("languages", {}).get(language)
        if entry and entry.get("vectors"):
            if entry["corpus_sha256"] != corpus_digest(language):
                raise ValueError("index does not match the corpus; rebuild it")
            by_id = dict(zip(entry["source_ids"], entry["vectors"], strict=True))
            self.vectors = [by_id[p.source_id] for p in self.passages]
            self.embedding_model = str(index["embedding_model"]) if index else None

    @property
    def mode(self) -> str:
        return "hybrid" if self.vectors is not None else "lexical"

    def search(self, query: str, embedder: Embedder | None = None) -> list[Hit]:
        """Top passages. Empty when no passage shares a single term with the query:
        the caller then hands off without calling the chat model."""
        lexical_scores = self.bm25.scores(tokens(query, self.language))
        lexical_match = max(lexical_scores, default=0.0) > 0.0
        if not lexical_match and (embedder is None or self.vectors is None):
            return []
        lexical = _rank(lexical_scores)
        order = lexical
        if embedder is not None and self.vectors is not None:
            q = list(embedder(query))
            norm = math.sqrt(sum(x * x for x in q)) or 1.0
            sims = [sum(a * b for a, b in zip(q, v, strict=True)) / norm for v in self.vectors]
            if not lexical_match and max(sims, default=0.0) < MIN_SIMILARITY:
                return []  # nothing close in meaning either: hand off
            order = _fuse(lexical, _rank(sims))
        return [Hit(self.passages[i], lexical_scores[i]) for i in order[:TOP_K]]


def load_index() -> dict[str, Any] | None:
    path = data_dir() / "knowledge/index.json"
    if not path.exists():
        return None
    data: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return data


@cache
def retriever(language: Language) -> Retriever:
    return Retriever(language, load_index())
