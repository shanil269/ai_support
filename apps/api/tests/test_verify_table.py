import verify_table

from app.store import MemoryStore


def test_verify_table_passes_on_a_correct_store() -> None:
    store = MemoryStore()
    lines = verify_table.run(store, 1_800_000_000)
    assert lines[-1] == "All conditional writes behaved as expected.", lines
    month = [v for k, v in store.counters.items() if k[1].startswith("MONTH#")]
    assert month[0][1] == 0  # no budget was reserved


def test_verify_table_counts_conflicts_as_refused() -> None:
    import threading

    from app.store import StoreUnavailableError

    class ConflictingStore(MemoryStore):
        """Cancels some parallel transactions, as real DynamoDB may."""

        def __init__(self) -> None:
            super().__init__()
            self.seen = 0
            self.guard = threading.Lock()

        def reserve_turn(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            with self.guard:
                self.seen += 1
                conflict = self.seen in (4, 5, 7)
            if conflict:
                raise StoreUnavailableError
            return super().reserve_turn(*args, **kwargs)

    lines = verify_table.run(ConflictingStore(), 1_800_000_000)
    assert lines[-1] == "All conditional writes behaved as expected.", lines
    assert "cancelled by conflict" in lines[0]
