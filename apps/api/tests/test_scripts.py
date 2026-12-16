"""scripts/invite.py and scripts/setup_ssm.py against the in-memory SSM fake."""

import invite
import pytest
import setup_ssm

from app.invites import Invite, invites_path, load_invites
from app.params import MemoryParameterStore
from app.security import hash_code

PREFIX = "/p"
NOW = 1_800_000_000


@pytest.fixture
def params() -> MemoryParameterStore:
    store = MemoryParameterStore()
    setup_ssm.run(["--prefix", PREFIX], store)
    return store


def test_setup_creates_secrets_once_and_flag_off(params: MemoryParameterStore) -> None:
    keys = {k: v for k, v in params.values.items() if "/secrets/" in k}
    assert len(keys) == 3 and all(len(v) == 64 for v in keys.values())
    assert keys.keys() <= params.secure
    assert params.values[f"{PREFIX}/live-flag"] == "off"
    setup_ssm.run(["--prefix", PREFIX], params)
    assert {k: params.values[k] for k in keys} == keys  # kept
    setup_ssm.run(["--prefix", PREFIX, "--rotate"], params)
    assert all(params.values[k] != v for k, v in keys.items())
    setup_ssm.run(["--prefix", PREFIX, "--live", "on"], params)
    assert params.values[f"{PREFIX}/live-flag"] == "on"


def test_invite_round_trip(
    params: MemoryParameterStore, capsys: pytest.CaptureFixture[str]
) -> None:
    out: list[str] = []
    invite.run(["--prefix", PREFIX, "add", "--label", "Proposal 7"], params, NOW, out)
    code = out[1].rsplit(" ", 1)[1]
    assert len(code.replace("-", "")) == 15
    stored = next(iter(params.get_by_path(invites_path(PREFIX)).values()))
    assert code not in stored and code.replace("-", "") not in stored  # only the hash
    record = Invite.from_json(stored)
    assert record.code_hash == hash_code(params.values[f"{PREFIX}/secrets/code-key"].encode(), code)
    assert (record.daily_limit, record.expires_at - NOW) == (10, 14 * 86400)

    listed: list[str] = []
    invite.run(["--prefix", PREFIX, "list"], params, NOW, listed)
    assert record.invite_id in listed[0] and "active" in listed[0] and code not in listed[0]

    invite.run(["--prefix", PREFIX, "revoke", record.invite_id], params, NOW, [])
    assert load_invites(params, PREFIX)[0].state(NOW) == "revoked"

    pruned: list[str] = []
    invite.run(["--prefix", PREFIX, "prune"], params, NOW + 86400, pruned)
    assert pruned == ["Pruned 0 invite(s)."]  # too recent
    invite.run(["--prefix", PREFIX, "prune"], params, NOW + 8 * 86400, pruned)
    assert pruned[-1] == "Pruned 1 invite(s)." and load_invites(params, PREFIX) == []


def test_daily_limit_cannot_exceed_ten(params: MemoryParameterStore) -> None:
    with pytest.raises(SystemExit):
        invite.run(["--prefix", PREFIX, "add", "--label", "x", "--daily-limit", "11"], params, NOW)
    invite.run(["--prefix", PREFIX, "add", "--label", "x", "--daily-limit", "3"], params, NOW, [])
    assert load_invites(params, PREFIX)[0].daily_limit == 3


def test_tampered_registry_records_never_grant_access(params: MemoryParameterStore) -> None:
    params.put(f"{PREFIX}/invites/inv_bad", '{"daily_limit": 50}', secure=True, overwrite=False)
    params.put(f"{PREFIX}/invites/inv_bad2", "not json", secure=True, overwrite=False)
    assert load_invites(params, PREFIX) == []
