import pytest
import requests

from leak_watch.http import SourceError
from tests.conftest import FakeResponse

URL = "https://api.test.invalid/search?q=x"


def test_cache_hit_avoids_second_call(make_client):
    client, session = make_client([FakeResponse(data={"ok": 1})])
    assert client.get_json(URL) == {"ok": 1}
    assert client.get_json(URL) == {"ok": 1}
    assert len(session.calls) == 1


def test_expired_cache_is_refetched(make_client, clock):
    client, session = make_client([FakeResponse(data={"v": 1}), FakeResponse(data={"v": 2})], ttl=60)
    assert client.get_json(URL) == {"v": 1}
    clock.now += 61
    assert client.get_json(URL) == {"v": 2}
    assert len(session.calls) == 2


def test_no_cache_flag_always_fetches(make_client):
    client, session = make_client([FakeResponse(data={"v": 1}), FakeResponse(data={"v": 2})], use_cache=False)
    client.get_json(URL)
    assert client.get_json(URL) == {"v": 2}


def test_429_retries_after_waiting(make_client, clock):
    client, session = make_client([
        FakeResponse(429, headers={"Retry-After": "7"}, content_type="text/plain"),
        FakeResponse(data={"ok": True}),
    ])
    assert client.get_json(URL) == {"ok": True}
    assert 7 in clock.sleeps
    assert len(session.calls) == 2


def test_gives_up_after_retries(make_client):
    client, session = make_client([FakeResponse(503, content_type="text/html")] * 4, retries=3)
    with pytest.raises(SourceError, match="gave up after 4 tries"):
        client.get_json(URL)
    assert len(session.calls) == 4


def test_network_error_is_retried(make_client):
    client, _ = make_client([requests.ConnectionError("boom"), FakeResponse(data=[1])])
    assert client.get_json(URL) == [1]


def test_html_404_means_source_unavailable(make_client):
    client, _ = make_client([FakeResponse(404, content_type="text/html")])
    with pytest.raises(SourceError, match="404"):
        client.get_json(URL)


def test_json_404_means_no_record(make_client):
    client, _ = make_client([FakeResponse(404, data={"error": "not found"})])
    assert client.get_json(URL) is None


def test_html_200_is_rejected(make_client):
    client, _ = make_client([FakeResponse(200, content_type="text/html")])
    with pytest.raises(SourceError, match="not JSON"):
        client.get_json(URL)


def test_rate_limit_waits_between_calls_to_same_host(make_client, clock):
    client, _ = make_client([FakeResponse(data=1), FakeResponse(data=2)], min_interval=1.5)
    client.get_json("https://api.test.invalid/a")
    client.get_json("https://api.test.invalid/b")
    assert clock.sleeps == [1.5]


def test_no_wait_between_different_hosts(make_client, clock):
    client, _ = make_client([FakeResponse(data=1), FakeResponse(data=2)], min_interval=1.5)
    client.get_json("https://one.test.invalid/a")
    client.get_json("https://two.test.invalid/a")
    assert clock.sleeps == []
