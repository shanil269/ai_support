"""Runtime configuration. Only non-secret values come from the environment; secrets and
the live flag are read from SSM at runtime and cached briefly."""

import os
from dataclasses import dataclass

from app.params import ParameterStore

SECRET_NAMES = ("token-key", "code-key", "ip-key")
CACHE_SECONDS = 60


@dataclass(frozen=True)
class Settings:
    app_env: str
    ssm_prefix: str
    table_name: str
    site_origin: str
    chat_model_id: str = ""
    embedding_model_id: str = ""

    @property
    def production(self) -> bool:
        return self.app_env == "production"

    @staticmethod
    def from_env() -> "Settings":
        return Settings(
            app_env=os.environ.get("APP_ENV", "production"),
            ssm_prefix=os.environ.get("SSM_PREFIX", "/support-desk"),
            table_name=os.environ.get("TABLE_NAME", ""),
            site_origin=os.environ.get("SITE_ORIGIN", ""),
            chat_model_id=os.environ.get("CHAT_MODEL_ID", ""),
            embedding_model_id=os.environ.get("EMBEDDING_MODEL_ID", ""),
        )


@dataclass(frozen=True)
class Keys:
    token: bytes
    code: bytes
    ip: bytes


class RuntimeConfig:
    """Secrets and the live flag from SSM. Secrets are cached; the flag is re-read every
    CACHE_SECONDS so the emergency switch takes effect within that window."""

    def __init__(self, store: ParameterStore, prefix: str) -> None:
        self._store = store
        self._prefix = prefix.rstrip("/")
        self._keys: Keys | None = None
        self._live: bool = False
        self._live_read_at: int | None = None

    def keys(self) -> Keys:
        if self._keys is None:
            values = {}
            for name in SECRET_NAMES:
                value = self._store.get(f"{self._prefix}/secrets/{name}")
                if not value or len(value) < 32:
                    raise RuntimeError("missing or short secret")
                values[name] = value.encode()
            self._keys = Keys(
                token=values["token-key"], code=values["code-key"], ip=values["ip-key"]
            )
        return self._keys

    def live_enabled(self, now: int) -> bool:
        if self._live_read_at is None or now - self._live_read_at >= CACHE_SECONDS:
            # Missing or unreadable flag means off (fail closed).
            try:
                self._live = self._store.get(f"{self._prefix}/live-flag") == "on"
            except Exception:
                self._live = False
            self._live_read_at = now
        return self._live
