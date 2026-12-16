import os
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("APP_ENV", "development")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from app.main import Services, create_app  # noqa: E402
from app.params import MemoryParameterStore  # noqa: E402
from app.provider import ProviderAnswer  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.store import MemoryStore  # noqa: E402

PREFIX = "/test-desk"
NOW = 1_800_000_000


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> int:
        return self.now

    def advance(self, seconds: int) -> None:
        self.now += seconds


class FakeProvider:
    def __init__(self) -> None:
        self.next = ProviderAnswer(answer="Shipping is ¥500.", source_ids=["pol-shipping-areas-en"])
        self.calls = 0

    def answer(self, language: str, message: str, history: object) -> ProviderAnswer:
        self.calls += 1
        return self.next


@dataclass
class Env:
    client: TestClient
    services: Services
    params: MemoryParameterStore
    store: MemoryStore
    clock: Clock
    provider: FakeProvider

    def add_invite(self, label: str = "Client A", days: int = 14) -> tuple[str, str]:
        import invite

        out: list[str] = []
        invite.run(
            ["--prefix", PREFIX, "add", "--label", label, "--days", str(days)],
            self.params,
            self.clock(),
            out,
        )
        invite_id = re.search(r"Invite (inv_\w+)", out[0])
        code = out[1].rsplit(" ", 1)[1]
        assert invite_id
        return invite_id.group(1), code

    def invite_cmd(self, *args: str) -> list[str]:
        import invite

        out: list[str] = []
        invite.run(["--prefix", PREFIX, *args], self.params, self.clock(), out)
        return out

    def start(self, code: str, ip: str = "203.0.113.5") -> str:
        response = self.client.post(
            "/sessions", json={"invite_code": code}, headers={"X-Test-Ip": ip}
        )
        assert response.status_code == 200, response.text
        token: str = response.json()["token"]
        return token


@pytest.fixture
def env() -> Iterator[Env]:
    import setup_ssm

    params = MemoryParameterStore()
    setup_ssm.run(["--prefix", PREFIX], params)
    setup_ssm.run(["--prefix", PREFIX, "--live", "on"], params)
    store = MemoryStore()
    clock = Clock()
    provider = FakeProvider()
    settings = Settings(app_env="development", ssm_prefix=PREFIX, table_name="", site_origin="")
    services = Services(
        settings=settings, params=params, store=store, clock=clock, provider=provider
    )
    app = create_app(services)

    # Test-only: let a header choose the client IP so per-IP limits can be tested.
    @app.middleware("http")
    async def test_ip(request, call_next):  # type: ignore[no-untyped-def]
        ip = request.headers.get("x-test-ip")
        if ip:
            request.scope["client"] = (ip, 1234)
        return await call_next(request)

    with TestClient(app) as client:
        yield Env(client, services, params, store, clock, provider)


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
