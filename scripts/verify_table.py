"""Check the deployed `data` table's conditional writes, without any model call.

Run it yourself with short-lived SSO credentials after deploying the data stack:

  cd apps/api
  AWS_PROFILE=... AWS_REGION=... uv run python ../../scripts/verify_table.py --table <name>

It creates throwaway sessions (24-hour expiry) and makes reservations at cost 0, so the
month's reserved budget does not change; it adds at most 3 turns to today's global and
monthly turn counters. It shows that a second turn inside the rate window is refused,
that a throwaway invite with a daily limit of 1 is refused on its second turn, that 8
parallel reservations on an invite limited to 2 per day never let more than 2 through
and leave the counter equal to the number admitted (real DynamoDB isolation; calls
cancelled by a transaction conflict fail closed and count as refused), and that the
script reservation refuses a cost that would cut into the client reserve. Nothing
calls Bedrock.
"""

import argparse
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app.budget import Caps, Reservation, day_key, month_key  # noqa: E402
from app.store import (  # noqa: E402
    SESSION_TTL,
    DynamoStore,
    SessionRecord,
    Store,
    StoreUnavailableError,
    counter_keys,
)


def run(store: Store, now: int) -> list[str]:
    caps = Caps()
    invite_id = "inv_verify_" + secrets.token_hex(4)
    first, second = "verify-" + secrets.token_hex(8), "verify-" + secrets.token_hex(8)
    for sid in (first, second):
        store.create_session(SessionRecord(sid, invite_id, 0, 0, 0, False, now + SESSION_TTL))
    results = [
        ("first turn", store.reserve_turn(first, invite_id, 1, 0, now, caps), Reservation.OK),
        (
            "same session inside the rate window",
            store.reserve_turn(first, invite_id, 9, 0, now + 1, caps),
            Reservation.RATE_LIMIT,
        ),
        (
            "second turn on an invite limited to 1 per day",
            store.reserve_turn(second, invite_id, 1, 0, now, caps),
            Reservation.INVITE_DAILY,
        ),
    ]
    parallel_invite = "inv_verify_" + secrets.token_hex(4)
    parallel = ["verify-" + secrets.token_hex(8) for _ in range(8)]
    for sid in parallel:
        store.create_session(SessionRecord(sid, parallel_invite, 0, 0, 0, False, now + SESSION_TTL))

    def attempt(sid: str) -> str:
        try:
            return store.reserve_turn(sid, parallel_invite, 2, 0, now, caps).value
        except StoreUnavailableError:
            return "conflict"  # fails closed: no model call would happen

    with ThreadPoolExecutor(len(parallel)) as pool:
        outcomes = list(pool.map(attempt, parallel))
    admitted = outcomes.count(Reservation.OK.value)
    key = counter_keys(parallel_invite, day_key(now), month_key(now))["invite_day"]
    counted = store.usage(*key, now).turns
    lines = []
    failed = not (1 <= admitted <= 2 and counted == admitted)
    lines.append(
        f"{'PASS' if not failed else 'FAIL'}  8 parallel turns on an invite limited to 2: "
        f"{admitted} admitted, counter {counted}, "
        f"{outcomes.count('conflict')} cancelled by conflict"
    )
    for label, got, expected in results:
        ok = got is expected
        failed |= not ok
        lines.append(f"{'PASS' if ok else 'FAIL'}  {label}: {got.value}")
    too_big = caps.monthly_budget_micro - caps.client_reserve_micro + 1
    refused = not store.reserve_script(too_big, now, caps)
    failed |= not refused
    lines.append(
        f"{'PASS' if refused else 'FAIL'}  script reservation over the client reserve refused"
    )
    for sid in (first, second, *parallel):
        store.end_session(sid)
    lines.append("FAILED" if failed else "All conditional writes behaved as expected.")
    return lines


def main() -> int:
    import boto3  # noqa: PLC0415

    parser = argparse.ArgumentParser(prog="verify_table.py")
    parser.add_argument("--table", required=True)
    args = parser.parse_args()
    lines = run(DynamoStore(boto3.client("dynamodb"), args.table), int(time.time()))
    print("\n".join(lines))
    return 1 if lines[-1] == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
