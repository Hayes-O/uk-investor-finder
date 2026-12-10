"""Shared test helpers: a fake HTTP session so no test touches the network."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


@dataclass
class FakeResponse:
    status_code: int = 200
    payload: Any = None
    content: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)

    def json(self) -> Any:
        return self.payload


class FakeSession:
    """Returns queued or routed responses and records every call."""

    def __init__(self, routes: dict[str, Any] | None = None) -> None:
        self.routes = routes or {}
        self.queue: list[FakeResponse | Exception] = []
        self.calls: list[tuple[str, dict[str, Any] | None]] = []
        self.auth: Any = None

    def get(self, url: str, params=None, headers=None, timeout=None):  # noqa: ANN001
        self.calls.append((url, params))
        if self.queue:
            item = self.queue.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        for suffix, value in self.routes.items():
            if url.endswith(suffix):
                if callable(value):
                    value = value(params or {})
                if isinstance(value, FakeResponse):
                    return value
                return FakeResponse(payload=value)
        return FakeResponse(status_code=404)


@pytest.fixture
def sample_dir() -> Path:
    return SAMPLE_DIR
