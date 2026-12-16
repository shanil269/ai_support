"""The DynamoDB and SSM implementations, against moto (no AWS account, no network)."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import boto3
import pytest
from moto import mock_aws

from app.params import SsmParameterStore
from app.store import DynamoStore, SessionRecord, TicketRecord, TicketResult, TurnResult

NOW = 1_800_000_000


@pytest.fixture
def aws(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")  # moto only; never real credentials
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-northeast-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    with mock_aws():
        yield


@pytest.fixture
def store(aws: None) -> DynamoStore:
    client = boto3.client("dynamodb")
    client.create_table(
        TableName="t",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "pk", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "pk", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
    )
    return DynamoStore(client, "t")


def session(sid: str = "s1", **changes: Any) -> SessionRecord:
    values: dict[str, Any] = dict(
        session_id=sid,
        invite_id="inv_1",
        turn_count=0,
        ticket_count=0,
        last_turn_at=0,
        ended=False,
        expires_at=NOW + 86400,
    )
    values.update(changes)
    return SessionRecord(**values)


def ticket(key: str, sid: str = "s1", digest: str = "d1") -> TicketRecord:
    return TicketRecord(
        ticket_id=f"DEMO-{key}",
        session_id=sid,
        idempotency_key=key,
        language="en",
        order_id="YZ-24005",
        summary="s",
        digest=digest,
        status="created",
        created_at=NOW,
        expires_at=NOW + 86400,
    )


def test_session_round_trip_and_end(store: DynamoStore) -> None:
    store.create_session(session())
    assert store.get_session("s1", NOW) == session()
    store.end_session("s1")
    record = store.get_session("s1", NOW)
    assert record is not None and record.ended
    assert store.get_session("s1", NOW + 86400) is None  # expired before TTL cleanup
    store.end_session("missing")  # no error


def test_turn_limits(store: DynamoStore) -> None:
    store.create_session(session())
    assert store.record_turn("s1", NOW, 2, 3) is TurnResult.OK
    assert store.record_turn("s1", NOW + 1, 2, 3) is TurnResult.RATE
    assert store.record_turn("s1", NOW + 5, 2, 3) is TurnResult.OK
    assert store.record_turn("s1", NOW + 10, 2, 3) is TurnResult.LIMIT
    store.end_session("s1")
    assert store.record_turn("s1", NOW + 20, 9, 3) is TurnResult.ENDED
    assert store.record_turn("nope", NOW, 9, 3) is TurnResult.ENDED


def test_parallel_turns_never_exceed_the_limit(store: DynamoStore) -> None:
    store.create_session(session())
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda i: store.record_turn("s1", NOW + 100 * i, 3, 0), range(10)))
    assert results.count(TurnResult.OK) == 3
    record = store.get_session("s1", NOW)
    assert record is not None and record.turn_count == 3


def test_tickets_idempotent_limited_and_deleted(store: DynamoStore) -> None:
    store.create_session(session())
    store.create_session(session("s2"))
    assert store.create_ticket(ticket("a"), 2, NOW)[0] is TicketResult.CREATED
    result, existing = store.create_ticket(ticket("a", digest="other"), 2, NOW)
    assert result is TicketResult.EXISTS and existing and existing.digest == "d1"
    assert store.create_ticket(ticket("b"), 2, NOW)[0] is TicketResult.CREATED
    assert store.create_ticket(ticket("c"), 2, NOW)[0] is TicketResult.LIMIT
    # Same key in another session is a separate ticket.
    assert store.create_ticket(ticket("a", sid="s2"), 2, NOW)[0] is TicketResult.CREATED
    assert store.delete_tickets("s1") == 2
    assert store.get_ticket("s1", "a", NOW) is None
    assert store.get_ticket("s2", "a", NOW) is not None
    assert store.get_ticket("s2", "a", NOW + 86400) is None
    store.end_session("s2")
    assert store.create_ticket(ticket("z", sid="s2"), 9, NOW)[0] is TicketResult.ENDED


def test_parallel_duplicate_confirms_create_one_ticket(store: DynamoStore) -> None:
    store.create_session(session())
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: store.create_ticket(ticket("k"), 3, NOW), range(6)))
    assert [r for r, _ in results].count(TicketResult.CREATED) == 1
    record = store.get_session("s1", NOW)
    assert record is not None and record.ticket_count == 1


def test_failed_attempt_counter(store: DynamoStore) -> None:
    for _ in range(3):
        store.add_failed_attempt("hash", "2027011500", NOW)
    assert store.failed_attempts("hash", "2027011500", NOW) == 3
    assert store.failed_attempts("hash", "2027011501", NOW) == 0
    assert store.failed_attempts("hash", "2027011500", NOW + 86400) == 0


def test_ssm_store(aws: None) -> None:
    ssm = SsmParameterStore(boto3.client("ssm"))
    assert ssm.get("/app/missing") is None
    ssm.put("/app/invites/inv_1", "{}", secure=True, overwrite=False)
    ssm.put("/app/invites/inv_2", "{}", secure=True, overwrite=False)
    ssm.put("/app/live-flag", "on", secure=False, overwrite=False)
    assert set(ssm.get_by_path("/app/invites")) == {"/app/invites/inv_1", "/app/invites/inv_2"}
    described = boto3.client("ssm").describe_parameters()["Parameters"]
    types = {p["Name"]: p["Type"] for p in described}
    assert types["/app/invites/inv_1"] == "SecureString" and types["/app/live-flag"] == "String"
    ssm.delete("/app/invites/inv_1")
    assert set(ssm.get_by_path("/app/invites")) == {"/app/invites/inv_2"}
