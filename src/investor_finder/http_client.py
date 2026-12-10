"""A polite HTTP client: rate limiting, retries with backoff, and a disk cache.

Companies House allows 600 requests per 5 minutes per API key. The
:class:`RateLimiter` keeps a sliding window of recent request times and waits
when the window is full, so a long run never trips the limit. Responses are
cached on disk so re-running the tool does not repeat requests.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class RateLimiter:
    """Allow at most ``max_calls`` calls in any rolling ``period`` seconds."""

    def __init__(
        self,
        max_calls: int = 600,
        period: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_calls < 1 or period <= 0:
            raise ValueError("max_calls must be >= 1 and period > 0")
        self.max_calls = max_calls
        self.period = period
        self._clock = clock
        self._sleep = sleep
        self._calls: deque[float] = deque()

    def wait(self) -> None:
        """Block until another call is allowed, then record it."""

        now = self._clock()
        while self._calls and now - self._calls[0] >= self.period:
            self._calls.popleft()
        if len(self._calls) >= self.max_calls:
            delay = self.period - (now - self._calls[0])
            logger.info("Rate limit reached; waiting %.1f s", delay)
            self._sleep(delay)
            now = self._clock()
            while self._calls and now - self._calls[0] >= self.period:
                self._calls.popleft()
        self._calls.append(now)


class DiskCache:
    """Store responses as files, keyed by a hash of the request."""

    def __init__(self, directory: str | Path, ttl_seconds: float | None = 7 * 24 * 3600) -> None:
        self.directory = Path(directory)
        self.ttl_seconds = ttl_seconds

    @staticmethod
    def key(url: str, params: dict[str, Any] | None = None) -> str:
        """A stable key for a URL and its query parameters."""

        raw = json.dumps([url, sorted((params or {}).items())], default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _path(self, key: str, suffix: str) -> Path:
        return self.directory / key[:2] / f"{key}{suffix}"

    def _fresh(self, path: Path) -> bool:
        if not path.is_file():
            return False
        if self.ttl_seconds is None:
            return True
        return (time.time() - path.stat().st_mtime) < self.ttl_seconds

    def get_json(self, key: str) -> Any | None:
        path = self._path(key, ".json")
        return json.loads(path.read_text(encoding="utf-8")) if self._fresh(path) else None

    def set_json(self, key: str, value: Any) -> None:
        path = self._path(key, ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def get_bytes(self, key: str) -> bytes | None:
        path = self._path(key, ".bin")
        return path.read_bytes() if self._fresh(path) else None

    def set_bytes(self, key: str, value: bytes) -> None:
        path = self._path(key, ".bin")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)


class HttpError(RuntimeError):
    """A request failed after all retries."""


class ApiClient:
    """GET JSON or bytes with rate limiting, retries and caching."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        session: requests.Session | None = None,
        limiter: RateLimiter | None = None,
        cache: DiskCache | None = None,
        max_retries: int = 5,
        backoff_seconds: float = 1.0,
        timeout: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        if api_key:
            # Companies House uses HTTP basic auth with the key as the username.
            self.session.auth = (api_key, "")
        self.limiter = limiter or RateLimiter()
        self.cache = cache
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.timeout = timeout
        self._sleep = sleep
        self.request_count = 0

    def _url(self, path_or_url: str) -> str:
        if path_or_url.startswith(("http://", "https://")):
            return path_or_url
        return f"{self.base_url}/{path_or_url.lstrip('/')}"

    def _request(
        self, url: str, params: dict[str, Any] | None, headers: dict[str, str] | None
    ) -> requests.Response | None:
        """Send a GET with retries. Returns None for 404."""

        for attempt in range(self.max_retries + 1):
            self.limiter.wait()
            self.request_count += 1
            try:
                response = self.session.get(
                    url, params=params, headers=headers, timeout=self.timeout
                )
            except requests.RequestException as exc:
                if attempt == self.max_retries:
                    raise HttpError(f"GET {url} failed: {exc}") from exc
                delay = self.backoff_seconds * 2**attempt
                logger.warning("Network error (%s); retrying in %.1f s", exc, delay)
                self._sleep(delay)
                continue

            if response.status_code == 404:
                return None
            if response.status_code in RETRY_STATUSES and attempt < self.max_retries:
                retry_after = response.headers.get("Retry-After")
                delay = (
                    float(retry_after)
                    if retry_after and retry_after.isdigit()
                    else self.backoff_seconds * 2**attempt
                )
                logger.warning(
                    "HTTP %s from %s; retrying in %.1f s", response.status_code, url, delay
                )
                self._sleep(delay)
                continue
            if response.status_code >= 400:
                raise HttpError(f"GET {url} returned HTTP {response.status_code}")
            return response

        raise HttpError(f"GET {url} failed after {self.max_retries} retries")

    def get_json(self, path: str, params: dict[str, Any] | None = None) -> Any | None:
        """GET a JSON resource. Returns None if it does not exist (404)."""

        url = self._url(path)
        key = DiskCache.key(url, params)
        if self.cache and (cached := self.cache.get_json(key)) is not None:
            return cached
        response = self._request(url, params, {"Accept": "application/json"})
        if response is None:
            return None
        data = response.json()
        if self.cache:
            self.cache.set_json(key, data)
        return data

    def get_bytes(self, url: str, accept: str = "application/pdf") -> bytes | None:
        """GET a binary resource such as a PDF. Returns None for 404."""

        url = self._url(url)
        key = DiskCache.key(url, {"accept": accept})
        if self.cache and (cached := self.cache.get_bytes(key)) is not None:
            return cached
        response = self._request(url, None, {"Accept": accept})
        if response is None:
            return None
        if self.cache:
            self.cache.set_bytes(key, response.content)
        return response.content
