"""scripts/build_index.py: the index check and the reserved, paid embedding path."""

import json
import shutil
from pathlib import Path

import build_index
import pytest

from app.budget import Caps, month_key
from app.store import MemoryStore

REAL_DATA = Path(__file__).resolve().parents[3] / "data"
NOW = 1_800_000_000


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copytree(REAL_DATA / "knowledge", tmp_path / "knowledge")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return tmp_path


def test_committed_index_matches_the_corpus() -> None:
    assert build_index.check() == []


def test_check_catches_a_changed_passage(data: Path) -> None:
    path = data / "knowledge/policies.en.json"
    passages = json.loads(path.read_text("utf-8"))
    passages[0]["body"] += " Changed."
    path.write_text(json.dumps(passages, ensure_ascii=False), "utf-8")
    assert any("passages changed" in p for p in build_index.check())


def test_write_then_check_is_clean(data: Path) -> None:
    (data / "knowledge/index.json").unlink()
    assert build_index.check() == ["knowledge/index.json is missing; run --write"]
    build_index.write(build_index.build(None, None))
    assert build_index.check() == []


def test_embed_reserves_before_any_call(data: Path) -> None:
    calls: list[str] = []

    def embed(text: str) -> list[float]:
        calls.append(text)
        return [0.0, 1.0]

    store = MemoryStore()
    assert build_index.embed_paid(store, embed, "test-embed", NOW) == 0
    assert calls and build_index.check() == []
    index = json.loads((data / "knowledge/index.json").read_text("utf-8"))
    assert index["embedding_model"] == "test-embed" and index["dimensions"] == 2
    month = store.usage("USAGE#GLOBAL", f"MONTH#{month_key(NOW)}", NOW)
    assert month.cost_micro == build_index.embedding_cost_micro()


def test_embed_is_refused_inside_the_client_reserve(data: Path) -> None:
    def embed(text: str) -> list[float]:
        raise AssertionError("must not be called")

    store = MemoryStore()
    caps = Caps()
    assert store.reserve_script(caps.monthly_budget_micro - caps.client_reserve_micro, NOW, caps)
    assert build_index.embed_paid(store, embed, "test-embed", NOW) == 1
