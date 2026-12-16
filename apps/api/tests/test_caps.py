"""The cost guard at the API: blocked paths make zero provider calls, caps are never
oversubscribed, outages fail closed, and provider failures are safe and not retried."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from conftest import Env, auth

from app.budget import Caps, month_key, worst_case_turn_micro


def chat(env: Env, token: str, message: str = "Do you ship to Okinawa?"):  # type: ignore[no-untyped-def]
    env.clock.advance(5)
    return env.client.post(
        "/chat", headers=auth(token), json={"language": "en", "message": message, "history": []}
    )


def code_of(response) -> str:  # type: ignore[no-untyped-def]
    return str(response.json()["error"])


def month_usage(env: Env) -> tuple[int, int]:
    used = env.store.usage("USAGE#GLOBAL", f"MONTH#{month_key(env.clock())}", env.clock())
    return used.turns, used.cost_micro


def test_a_turn_reserves_the_worst_case_cost(env: Env) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    assert chat(env, token).status_code == 200
    assert month_usage(env) == (1, worst_case_turn_micro())
    assert worst_case_turn_micro() == 1711  # USD 0.001711 with the planning prices


def test_blocked_sessions_make_no_provider_call(env: Env) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    for headers in ({}, {"Authorization": "Bearer v1.bad.token"}):
        r = env.client.post("/chat", headers=headers, json={"language": "en", "message": "hi"})
        assert r.status_code == 401
    env.client.delete("/sessions/current", headers=auth(token))
    assert code_of(chat(env, token)) == "session_ended"
    assert env.provider.calls == 0
    assert month_usage(env) == (0, 0)


def test_flag_off_makes_no_provider_call(env: Env) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    env.params.put("/test-desk/live-flag", "off", secure=False, overwrite=True)
    env.clock.advance(60)
    assert code_of(chat(env, token)) == "live_disabled"
    assert env.provider.calls == 0 and month_usage(env) == (0, 0)


@pytest.mark.parametrize(
    ("caps", "invite_limit", "expected", "allowed"),
    [
        (Caps(session_turns=2), 10, "limit_session_turns", 2),
        (Caps(), 3, "limit_invite_daily", 3),
        (Caps(global_daily_turns=2), 10, "limit_global_daily", 2),
        (Caps(monthly_turns=2), 10, "limit_monthly_turns", 2),
        (Caps(monthly_budget_micro=2 * 1711 + 100), 10, "limit_monthly_budget", 2),
    ],
)
def test_each_cap_stops_before_the_provider(
    env: Env, caps: Caps, invite_limit: int, expected: str, allowed: int
) -> None:
    env.services.caps = caps
    import invite as invite_script

    out: list[str] = []
    invite_script.run(
        ["--prefix", "/test-desk", "add", "--label", "x", "--daily-limit", str(invite_limit)],
        env.params,
        env.clock(),
        out,
    )
    code = out[1].rsplit(" ", 1)[1]
    token = env.start(code)
    statuses = [chat(env, token).status_code for _ in range(allowed)]
    assert statuses == [200] * allowed
    if expected != "limit_session_turns":
        token = env.start(code)  # a new session hits the shared cap too
    blocked = chat(env, token)
    assert (blocked.status_code, code_of(blocked)) == (429, expected)
    assert env.provider.calls == allowed


def test_rate_limit_makes_no_provider_call(env: Env) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    assert chat(env, token).status_code == 200
    r = env.client.post("/chat", headers=auth(token), json={"language": "en", "message": "again"})
    assert code_of(r) == "rate_limit" and env.provider.calls == 1


def test_storage_failure_fails_closed(env: Env) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    env.store.unavailable = True
    r = chat(env, token)
    assert (r.status_code, code_of(r)) == (503, "unavailable")
    assert env.provider.calls == 0


def test_last_session_turn_race_reaches_the_provider_once(env: Env) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    sid = next(iter(env.store.sessions))
    env.store.sessions[sid] = replace(
        env.store.sessions[sid], turn_count=7, last_turn_at=env.clock() - 100
    )
    env.provider.delay = 0.2  # keep the first call in flight while the second arrives

    def send(_: int) -> int:
        response = env.client.post(
            "/chat", headers=auth(token), json={"language": "en", "message": "last"}
        )
        return int(response.status_code)

    with ThreadPoolExecutor(2) as pool:
        statuses = sorted(pool.map(send, range(2)))
    assert statuses == [200, 429]
    assert env.provider.calls == 1


def test_parallel_sessions_never_oversubscribe_the_daily_cap(env: Env) -> None:
    env.services.caps = Caps(global_daily_turns=3)
    codes = [env.add_invite(label=f"c{i}")[1] for i in range(6)]
    tokens = [env.start(code) for code in codes]
    env.clock.advance(5)

    def send(token: str) -> int:
        response = env.client.post(
            "/chat", headers=auth(token), json={"language": "en", "message": "q"}
        )
        return int(response.status_code)

    with ThreadPoolExecutor(6) as pool:
        statuses = list(pool.map(send, tokens))
    assert statuses.count(200) == 3 and statuses.count(429) == 3
    assert env.provider.calls == 3 and month_usage(env)[0] == 3


@pytest.mark.parametrize(
    ("behaviour", "expected"),
    [
        ("refusal", "provider_failure"),
        ("max_tokens", "provider_failure"),
        ("error", "provider_failure"),
        ("malformed", "malformed_response"),
    ],
)
def test_provider_failures_are_safe_and_not_retried(
    env: Env, behaviour: str, expected: str
) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    env.provider.behaviour = behaviour  # type: ignore[assignment]
    r = chat(env, token)
    assert (r.status_code, code_of(r)) == (503, expected)
    assert env.provider.calls == 1
    assert month_usage(env) == (1, worst_case_turn_micro())  # reserved, never refunded
    assert "stop_reason" not in r.text


def test_timeout_is_reported_and_not_retried(env: Env) -> None:
    _, code = env.add_invite()
    token = env.start(code)
    env.services.provider_timeout = 0.1
    env.provider.delay = 0.5
    r = chat(env, token)
    assert (r.status_code, code_of(r)) == (503, "timeout")
    assert env.provider.calls == 1
