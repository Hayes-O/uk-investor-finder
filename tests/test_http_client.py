import pytest
import requests

from investor_finder.http_client import ApiClient, DiskCache, HttpError, RateLimiter
from tests.conftest import FakeResponse, FakeSession


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def make_client(session: FakeSession, cache=None) -> ApiClient:
    clock = FakeClock()
    return ApiClient(
        "https://api.example.test",
        api_key="dummy",
        session=session,
        limiter=RateLimiter(max_calls=1000, period=300, clock=clock.time, sleep=clock.sleep),
        cache=cache,
        backoff_seconds=0.01,
        sleep=lambda s: None,
    )


def test_rate_limiter_waits_when_window_is_full():
    clock = FakeClock()
    limiter = RateLimiter(max_calls=3, period=10, clock=clock.time, sleep=clock.sleep)
    for _ in range(3):
        limiter.wait()
    assert clock.slept == []
    limiter.wait()  # fourth call in the same window must wait for the oldest to expire
    assert clock.slept == [10]


def test_rate_limiter_allows_calls_after_window_passes():
    clock = FakeClock()
    limiter = RateLimiter(max_calls=2, period=10, clock=clock.time, sleep=clock.sleep)
    limiter.wait()
    limiter.wait()
    clock.now = 11
    limiter.wait()
    assert clock.slept == []


def test_api_key_is_sent_as_basic_auth_username():
    session = FakeSession()
    make_client(session)
    assert session.auth == ("dummy", "")


def test_retries_on_429_then_succeeds():
    session = FakeSession()
    session.queue = [FakeResponse(status_code=429), FakeResponse(payload={"ok": True})]
    assert make_client(session).get_json("/thing") == {"ok": True}
    assert len(session.calls) == 2


def test_retries_on_network_error():
    session = FakeSession()
    session.queue = [requests.ConnectionError("down"), FakeResponse(payload=[1])]
    assert make_client(session).get_json("/thing") == [1]


def test_gives_up_after_max_retries():
    session = FakeSession()
    session.queue = [FakeResponse(status_code=503)] * 10
    client = make_client(session)
    client.max_retries = 2
    with pytest.raises(HttpError):
        client.get_json("/thing")
    assert len(session.calls) == 3


def test_404_returns_none():
    assert make_client(FakeSession()).get_json("/missing") is None


def test_client_error_raises():
    session = FakeSession()
    session.queue = [FakeResponse(status_code=401)]
    with pytest.raises(HttpError):
        make_client(session).get_json("/thing")


def test_cache_prevents_repeat_requests(tmp_path):
    session = FakeSession(routes={"/thing": {"value": 1}})
    client = make_client(session, cache=DiskCache(tmp_path))
    assert client.get_json("/thing", {"a": 1}) == {"value": 1}
    assert client.get_json("/thing", {"a": 1}) == {"value": 1}
    assert len(session.calls) == 1


def test_cache_bytes(tmp_path):
    session = FakeSession(routes={"/doc": FakeResponse(content=b"%PDF-1.4")})
    client = make_client(session, cache=DiskCache(tmp_path))
    assert client.get_bytes("/doc") == b"%PDF-1.4"
    assert client.get_bytes("/doc") == b"%PDF-1.4"
    assert len(session.calls) == 1
