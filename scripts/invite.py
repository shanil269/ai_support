"""Manage invite codes in SSM Parameter Store: add, list, expire, revoke, prune.

Run it yourself in your own terminal, never inside an AI coding session: `add` prints
the new code once, and the code is never stored anywhere in plain form.

  cd apps/api
  AWS_PROFILE=... AWS_REGION=... uv run python ../../scripts/invite.py add --label "Client A"
  uv run python ../../scripts/invite.py list
  uv run python ../../scripts/invite.py revoke inv_0123456789ab
"""

import argparse
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app.invites import (  # noqa: E402
    DEFAULT_DAILY_LIMIT,
    DEFAULT_DAYS,
    MAX_DAILY_LIMIT,
    Invite,
    invites_path,
    load_invites,
    new_invite_id,
)
from app.params import ParameterStore  # noqa: E402
from app.security import hash_code, new_invite_code  # noqa: E402

DEFAULT_PREFIX = "/support-desk"
PRUNE_AFTER_DAYS = 7


def _code_key(store: ParameterStore, prefix: str) -> bytes:
    value = store.get(f"{prefix}/secrets/code-key")
    if not value:
        raise SystemExit("The code-hashing secret is missing. Run scripts/setup_ssm.py first.")
    return value.encode()


def _when(epoch: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(epoch))


def _find(store: ParameterStore, prefix: str, invite_id: str) -> Invite:
    for invite in load_invites(store, prefix):
        if invite.invite_id == invite_id:
            return invite
    raise SystemExit(f"No invite with ID {invite_id}.")


def _save(store: ParameterStore, prefix: str, invite: Invite, *, new: bool) -> None:
    name = f"{invites_path(prefix)}/{invite.invite_id}"
    store.put(name, invite.to_json(), secure=True, overwrite=not new)


def run(argv: list[str], store: ParameterStore, now: int, out: list[str] | None = None) -> int:
    def say(line: str) -> None:
        if out is not None:
            out.append(line)
        print(line)

    parser = argparse.ArgumentParser(prog="invite.py", description=__doc__.splitlines()[0])
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="create an invite and show its code once")
    add.add_argument("--label", required=True, help="owner-only note, e.g. the proposal")
    add.add_argument("--days", type=int, default=DEFAULT_DAYS)
    add.add_argument("--daily-limit", type=int, default=DEFAULT_DAILY_LIMIT)
    sub.add_parser("list", help="list invites (never shows codes)")
    for name in ("expire", "revoke"):
        command = sub.add_parser(name)
        command.add_argument("invite_id")
    sub.add_parser("prune", help=f"delete invites expired or revoked over {PRUNE_AFTER_DAYS} days")
    args = parser.parse_args(argv)
    prefix = args.prefix.rstrip("/")

    if args.command == "add":
        if not 1 <= args.daily_limit <= MAX_DAILY_LIMIT:
            raise SystemExit(f"--daily-limit must be 1 to {MAX_DAILY_LIMIT}.")
        if not 1 <= args.days <= 60:
            raise SystemExit("--days must be 1 to 60.")
        code = new_invite_code()
        invite = Invite(
            invite_id=new_invite_id(),
            code_hash=hash_code(_code_key(store, prefix), code),
            label=args.label,
            created_at=now,
            expires_at=now + args.days * 86400,
            daily_limit=args.daily_limit,
            status="active",
        )
        _save(store, prefix, invite, new=True)
        say(f"Invite {invite.invite_id} expires {_when(invite.expires_at)}.")
        say(f"Code (shown once, put it only in this client's proposal): {code}")
    elif args.command == "list":
        for invite in sorted(load_invites(store, prefix), key=lambda i: i.created_at):
            say(
                f"{invite.invite_id}  {invite.state(now):8}  expires {_when(invite.expires_at)}"
                f"  limit {invite.daily_limit}/day  {invite.label}"
            )
    elif args.command in ("expire", "revoke"):
        invite = _find(store, prefix, args.invite_id)
        if args.command == "expire":
            invite = replace(invite, expires_at=min(invite.expires_at, now))
        else:
            invite = replace(invite, status="revoked", expires_at=min(invite.expires_at, now))
        _save(store, prefix, invite, new=False)
        say(f"{invite.invite_id} is now {invite.state(now)}.")
        say("Active sessions stop within 60 seconds.")
    elif args.command == "prune":
        removed = 0
        cutoff = now - PRUNE_AFTER_DAYS * 86400
        for invite in load_invites(store, prefix):
            if invite.state(now) != "active" and invite.expires_at <= cutoff:
                store.delete(f"{invites_path(prefix)}/{invite.invite_id}")
                removed += 1
        say(f"Pruned {removed} invite(s).")
    return 0


def main() -> int:
    import boto3  # noqa: PLC0415

    from app.params import SsmParameterStore  # noqa: PLC0415

    return run(sys.argv[1:], SsmParameterStore(boto3.client("ssm")), int(time.time()))


if __name__ == "__main__":
    raise SystemExit(main())
