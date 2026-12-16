from app.security import (
    TokenClaims,
    draft_digest,
    hash_code,
    new_invite_code,
    sign_message,
    sign_token,
    verify_token,
)

KEY = b"k" * 32
CLAIMS = TokenClaims(session_id="s", invite_id="i", issued_at=100, expires_at=200)


def test_token_round_trip_and_expiry() -> None:
    token = sign_token(KEY, CLAIMS)
    assert verify_token(KEY, token, 150) == CLAIMS
    assert verify_token(KEY, token, 200) is None
    assert verify_token(b"x" * 32, token, 150) is None
    assert verify_token(KEY, token + "0", 150) is None
    assert verify_token(KEY, "v2." + token[3:], 150) is None


def test_codes_are_random_and_normalized() -> None:
    codes = {new_invite_code() for _ in range(200)}
    assert len(codes) == 200
    code = codes.pop()
    assert hash_code(KEY, code) == hash_code(KEY, code.lower().replace("-", " "))


def test_signatures_bind_session_turn_and_text() -> None:
    base = sign_message(KEY, "s", 1, "text")
    assert base != sign_message(KEY, "s2", 1, "text")
    assert base != sign_message(KEY, "s", 2, "text")
    assert base != sign_message(KEY, "s", 1, "text!")
    assert draft_digest(KEY, "s", {"a": 1, "b": 2}) == draft_digest(KEY, "s", {"b": 2, "a": 1})
    assert draft_digest(KEY, "s", {"a": 1}) != draft_digest(KEY, "t", {"a": 1})
