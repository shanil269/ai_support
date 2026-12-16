import verify_table

from app.store import MemoryStore


def test_verify_table_passes_on_a_correct_store() -> None:
    store = MemoryStore()
    lines = verify_table.run(store, 1_800_000_000)
    assert lines[-1] == "All conditional writes behaved as expected.", lines
    month = [v for k, v in store.counters.items() if k[1].startswith("MONTH#")]
    assert month[0][1] == 0  # no budget was reserved
