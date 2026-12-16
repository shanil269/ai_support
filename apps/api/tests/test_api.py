import importlib
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.contracts import ErrorCode

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(main.app)


def test_health_returns_status_and_version_only(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": main.APP_VERSION}


def test_validation_error_is_400_and_does_not_echo_input(client: TestClient) -> None:
    secret_text = "x" * 900
    response = client.post("/chat", json={"language": "en", "message": secret_text})
    assert response.status_code == 400
    body = response.json()
    assert body["error"] == "invalid_request"
    assert set(body) == {"error", "message", "request_id"}
    assert secret_text not in response.text


def test_unknown_field_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/orders/lookup",
        json={"order_id": "YZ-24001", "verification_code": "4821", "extra": 1},
    )
    assert response.status_code == 400


def test_live_endpoints_answer_live_disabled(client: TestClient) -> None:
    response = client.post("/sessions", json={"invite_code": "ABCDE-FGHIJ"})
    assert response.status_code == 503
    assert response.json()["error"] == "live_disabled"
    assert response.headers["cache-control"] == "no-store"


def test_unknown_path_uses_the_error_shape(client: TestClient) -> None:
    response = client.get("/nope")
    assert response.status_code == 404
    assert set(response.json()) == {"error", "message", "request_id"}


def test_docs_are_off_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    prod = importlib.reload(main)
    try:
        client = TestClient(prod.app)
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert client.get(path).status_code == 404
    finally:
        monkeypatch.setenv("APP_ENV", "development")
        importlib.reload(main)


def test_every_error_code_has_ui_copy() -> None:
    copy = json.loads((ROOT / "data" / "ui" / "copy.json").read_text(encoding="utf-8"))
    for code in ErrorCode:
        if code is ErrorCode.INVALID_REQUEST:
            continue
        key = code.value if code.value.startswith("limit_") else f"error_{code.value}"
        assert key in copy["en"], key
        assert key in copy["ja"], key
