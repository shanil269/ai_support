"""Invite registry: one SecureString per invite under <prefix>/invites/<invite-id>.

A record holds only the HMAC hash of the code, never the code itself.
"""

import json
import secrets
from dataclasses import asdict, dataclass
from typing import Literal

from app.params import ParameterStore, ParameterUnavailableError
from app.security import equal, hash_code

DEFAULT_DAYS = 14
DEFAULT_DAILY_LIMIT = 10
MAX_DAILY_LIMIT = 10
REGISTRY_MAX_AGE = 60  # seconds; revocation takes effect within this window

Status = Literal["active", "revoked"]


@dataclass(frozen=True)
class Invite:
    invite_id: str
    code_hash: str
    label: str  # owner-only; never logged or returned by the API
    created_at: int
    expires_at: int
    daily_limit: int
    status: Status

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)

    @staticmethod
    def from_json(text: str) -> "Invite":
        data = json.loads(text)
        limit = int(data["daily_limit"])
        if not 1 <= limit <= MAX_DAILY_LIMIT:
            raise ValueError("daily limit out of range")
        status = data["status"]
        if status not in ("active", "revoked"):
            raise ValueError("unknown status")
        return Invite(
            invite_id=str(data["invite_id"]),
            code_hash=str(data["code_hash"]),
            label=str(data["label"]),
            created_at=int(data["created_at"]),
            expires_at=int(data["expires_at"]),
            daily_limit=limit,
            status=status,
        )

    def state(self, now: int) -> Literal["active", "expired", "revoked"]:
        if self.status == "revoked":
            return "revoked"
        if self.expires_at <= now:
            return "expired"
        return "active"


def new_invite_id() -> str:
    return "inv_" + secrets.token_hex(6)


def invites_path(prefix: str) -> str:
    return f"{prefix.rstrip('/')}/invites"


def load_invites(store: ParameterStore, prefix: str) -> list[Invite]:
    invites = []
    for value in store.get_by_path(invites_path(prefix)).values():
        try:
            invites.append(Invite.from_json(value))
        except (ValueError, KeyError, TypeError):
            continue  # a malformed record never grants access
    return invites


class InviteRegistry:
    """Cached view of the registry. Fails closed when fresh data cannot be loaded."""

    def __init__(self, store: ParameterStore, prefix: str) -> None:
        self._store = store
        self._prefix = prefix
        self._invites: list[Invite] = []
        self._loaded_at: int | None = None

    def _fresh(self, now: int) -> list[Invite]:
        if self._loaded_at is None or now - self._loaded_at >= REGISTRY_MAX_AGE:
            try:
                self._invites = load_invites(self._store, self._prefix)
                self._loaded_at = now
            except ParameterUnavailableError:
                if self._loaded_at is None or now - self._loaded_at >= REGISTRY_MAX_AGE:
                    raise
        return self._invites

    def find_by_code(self, key: bytes, code: str, now: int) -> Invite | None:
        candidate = hash_code(key, code)
        found = None
        for invite in self._fresh(now):
            # Compare against every record so timing does not depend on the match.
            if equal(invite.code_hash, candidate):
                found = invite
        return found

    def get(self, invite_id: str, now: int) -> Invite | None:
        for invite in self._fresh(now):
            if invite.invite_id == invite_id:
                return invite
        return None
