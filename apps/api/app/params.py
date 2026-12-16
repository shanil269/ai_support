"""SSM Parameter Store access behind a small interface, with an in-memory fake."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from mypy_boto3_ssm import SSMClient


class ParameterUnavailableError(Exception):
    """SSM could not be read. Callers fail closed."""


class ParameterStore(Protocol):
    def get(self, name: str) -> str | None: ...
    def get_by_path(self, path: str) -> dict[str, str]: ...
    def put(self, name: str, value: str, *, secure: bool, overwrite: bool) -> None: ...
    def delete(self, name: str) -> None: ...


class SsmParameterStore:
    def __init__(self, client: "SSMClient") -> None:
        self._client = client

    def get(self, name: str) -> str | None:
        try:
            response = self._client.get_parameter(Name=name, WithDecryption=True)
        except self._client.exceptions.ParameterNotFound:
            return None
        except Exception as exc:  # network, throttling, permissions
            raise ParameterUnavailableError from exc
        return response["Parameter"].get("Value")

    def get_by_path(self, path: str) -> dict[str, str]:
        result: dict[str, str] = {}
        try:
            pages = self._client.get_paginator("get_parameters_by_path").paginate(
                Path=path, Recursive=False, WithDecryption=True
            )
            for page in pages:
                for parameter in page["Parameters"]:
                    result[parameter["Name"]] = parameter["Value"]
        except Exception as exc:
            raise ParameterUnavailableError from exc
        return result

    def put(self, name: str, value: str, *, secure: bool, overwrite: bool) -> None:
        self._client.put_parameter(
            Name=name,
            Value=value,
            Type="SecureString" if secure else "String",
            Tier="Standard",
            Overwrite=overwrite,
        )

    def delete(self, name: str) -> None:
        self._client.delete_parameter(Name=name)


@dataclass
class MemoryParameterStore:
    values: dict[str, str] = field(default_factory=dict)
    secure: set[str] = field(default_factory=set)
    fail: bool = False

    def _check(self) -> None:
        if self.fail:
            raise ParameterUnavailableError

    def get(self, name: str) -> str | None:
        self._check()
        return self.values.get(name)

    def get_by_path(self, path: str) -> dict[str, str]:
        self._check()
        prefix = path.rstrip("/") + "/"
        return {
            k: v
            for k, v in self.values.items()
            if k.startswith(prefix) and "/" not in k[len(prefix) :]
        }

    def put(self, name: str, value: str, *, secure: bool, overwrite: bool) -> None:
        self._check()
        if name in self.values and not overwrite:
            raise ValueError(f"parameter exists: {name}")
        self.values[name] = value
        if secure:
            self.secure.add(name)

    def delete(self, name: str) -> None:
        self._check()
        self.values.pop(name, None)
        self.secure.discard(name)

    def __iter__(self) -> Iterator[str]:
        return iter(self.values)
