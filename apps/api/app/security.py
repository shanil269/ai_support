"""HMAC helpers: code and IP hashing, session tokens, history signatures, draft digests.

All comparisons of secret-derived values use hmac.compare_digest (constant time).
"""

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from typing import Any

# Crockford-style alphabet without I, L, O, U: easy to read and type.
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_GROUPS = 3
CODE_GROUP_LEN = 5  # 15 characters, 75 bits


def _mac(key: bytes, *parts: str) -> str:
    message = "\x1f".join(parts).encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def new_invite_code() -> str:
    groups = (
        "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_GROUP_LEN))
        for _ in range(CODE_GROUPS)
    )
    return "-".join(groups)


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def hash_code(key: bytes, code: str) -> str:
    return _mac(key, "invite", normalize_code(code))


def hash_ip(key: bytes, ip: str) -> str:
    return _mac(key, "ip", ip)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@dataclass(frozen=True)
class TokenClaims:
    session_id: str
    invite_id: str
    issued_at: int
    expires_at: int


TOKEN_PREFIX = "v1"  # noqa: S105 - format marker, not a secret


def sign_token(key: bytes, claims: TokenClaims) -> str:
    payload = _b64(
        json.dumps(
            {
                "sid": claims.session_id,
                "iid": claims.invite_id,
                "iat": claims.issued_at,
                "exp": claims.expires_at,
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
    )
    return f"{TOKEN_PREFIX}.{payload}.{_mac(key, 'token', payload)}"


def verify_token(key: bytes, token: str, now: int) -> TokenClaims | None:
    """Returns the claims of a well-formed, correctly signed, unexpired token, else None."""
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != TOKEN_PREFIX:
        return None
    _, payload, signature = parts
    if not equal(signature, _mac(key, "token", payload)):
        return None
    try:
        data: dict[str, Any] = json.loads(_unb64(payload))
        claims = TokenClaims(
            session_id=str(data["sid"]),
            invite_id=str(data["iid"]),
            issued_at=int(data["iat"]),
            expires_at=int(data["exp"]),
        )
    except (ValueError, KeyError, TypeError):
        return None
    if claims.expires_at <= now:
        return None
    return claims


def sign_message(key: bytes, session_id: str, turn: int, text: str) -> str:
    digest = hashlib.sha256(text.encode()).hexdigest()
    return _mac(key, "history", session_id, str(turn), digest)


def draft_digest(key: bytes, session_id: str, draft: dict[str, Any]) -> str:
    canonical = json.dumps(draft, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _mac(key, "draft", session_id, canonical)
