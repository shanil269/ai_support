"""Lexical-only vs hybrid retrieval on the development questions and spike paraphrases.

Lexical: BM25 over English words; BM25 over Japanese character bigrams.
Semantic: intfloat/multilingual-e5-small (free, local), cosine similarity.
Hybrid: reciprocal rank fusion (k=60) of the two rankings.

Reads only data/knowledge and tests/evaluation/development. Never reads held-out cases.
Run: uv run python compare.py
"""

import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[2]
MODEL = "intfloat/multilingual-e5-small"
RRF_K = 60
LANGUAGES = ("en", "ja")
EN_STOP = set("a an the and or of to in on for is are was it i my me you your we our can do does with at by be this that have has from as if not".split())


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def tokens(text, lang):
    if lang == "en":
        return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in EN_STOP]
    chars = re.sub(r"[\s、。「」（）・：？！,.]", "", text)
    return [chars[i:i + 2] for i in range(len(chars) - 1)]


def rrf(*rankings, weights=None):
    weights = weights or [1.0] * len(rankings)
    scores = {}
    for ranking, weight in zip(rankings, weights):
        for rank, idx in enumerate(ranking):
            scores[idx] = scores.get(idx, 0.0) + weight / (RRF_K + rank + 1)
    return sorted(scores, key=scores.get, reverse=True)


def main():
    model = SentenceTransformer(MODEL)
    queries = load(Path(__file__).with_name("queries.json"))
    development = load(ROOT / "tests/evaluation/development/cases.json")["cases"]
    report = {"model": MODEL, "languages": {}}

    for lang in LANGUAGES:
        passages = load(ROOT / f"data/knowledge/policies.{lang}.json")
        docs = [f"{p['title']} {p['body']}" for p in passages]
        ids = [p["source_id"] for p in passages]
        bm25 = BM25Okapi([tokens(d, lang) for d in docs])
        doc_vecs = model.encode([f"passage: {d}" for d in docs], normalize_embeddings=True)

        cases = [
            {"set": "development", "id": c["case_id"], "query": c["input"], "expected": c["expected_sources"]}
            for c in development if c["language"] == lang and c["category"] == "policy"
        ] + [
            {"set": "paraphrase", "id": f"para-{lang}-{topic}", "query": q, "expected": [f"pol-{topic}-{lang}"]}
            for topic, q in queries["paraphrases"][lang].items()
        ]

        rows, summary = [], {}
        for case in cases:
            lexical = sorted(range(len(docs)), key=lambda i: -bm25.get_scores(tokens(case["query"], lang))[i])
            q_vec = model.encode(f"query: {case['query']}", normalize_embeddings=True)
            sims = doc_vecs @ q_vec
            semantic = sorted(range(len(docs)), key=lambda i: -sims[i])
            hybrid = rrf(lexical, semantic)
            weighted = rrf(lexical, semantic, weights=[0.3, 1.0])
            row = {"id": case["id"], "set": case["set"]}
            for name, ranking in (("lexical", lexical), ("semantic", semantic), ("hybrid", hybrid), ("hybrid_w0.3", weighted)):
                top3 = [ids[i] for i in ranking[:3]]
                hit1 = top3[0] in case["expected"]
                hit3 = any(s in case["expected"] for s in top3)
                row[name] = {"top3": top3, "hit1": hit1, "hit3": hit3}
                key = (case["set"], name)
                s = summary.setdefault(key, {"n": 0, "hit1": 0, "hit3": 0})
                s["n"] += 1
                s["hit1"] += hit1
                s["hit3"] += hit3
            row["best_cosine"] = round(float(sims.max()), 3)
            rows.append(row)

        unsupported = []
        for q in queries["unsupported"][lang]:
            sims = doc_vecs @ model.encode(f"query: {q}", normalize_embeddings=True)
            unsupported.append({"query": q, "best_cosine": round(float(sims.max()), 3), "best": ids[int(sims.argmax())]})

        report["languages"][lang] = {
            "summary": {f"{k[0]}/{k[1]}": v for k, v in summary.items()},
            "rows": rows,
            "unsupported": unsupported,
            "answerable_min_cosine": min(r["best_cosine"] for r in rows),
        }

    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
