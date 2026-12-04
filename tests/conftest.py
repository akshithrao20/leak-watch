import json
import os

import pytest

from leak_watch.http import HttpClient

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load_fixture(name):
    with open(os.path.join(FIXTURES, name)) as f:
        return json.load(f)


class FakeResponse:
    def __init__(self, status=200, data=None, headers=None, content_type="application/json"):
        self.status_code = status
        self._data = data
        self.headers = {"Content-Type": content_type, **(headers or {})}

    def json(self):
        if self._data is None:
            raise ValueError("no JSON")
        return self._data


class FakeSession:
    """Plays back queued responses; records every URL asked for. Never touches the network."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class FakeClock:
    def __init__(self):
        self.now = 1_000_000.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def make_client(tmp_path, clock):
    def make(responses, **kw):
        session = FakeSession(responses)
        client = HttpClient(cache_dir=str(tmp_path / "cache"), session=session,
                            sleep=clock.sleep, clock=clock.time, **kw)
        return client, session
    return make
