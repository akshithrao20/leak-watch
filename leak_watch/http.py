"""Polite HTTP for free public APIs: a local cache, a per-site rate limit, and retries.

Why each piece exists:
- Cache: the same question asked twice in a day is answered from disk, so we don't
  hammer free services and repeat runs are instant.
- Rate limit: at most one request every `min_interval` seconds per site.
- Retries: HTTP 429 (too many requests) and 5xx errors are retried with a growing wait,
  honouring the server's Retry-After header. After that we give up with a clear error
  instead of crashing the whole run.
"""
import hashlib
import json
import os
import time
from urllib.parse import urlparse

import requests

USER_AGENT = "leak-watch/0.1 (personal threat-intel portfolio project)"
MAX_WAIT = 60  # never sleep longer than this for one retry


class SourceError(Exception):
    """A source could not answer (down, blocked, bad data, or out of retries)."""


class HttpClient:
    def __init__(self, cache_dir=".cache", ttl=24 * 3600, min_interval=1.5, retries=3,
                 use_cache=True, session=None, sleep=time.sleep, clock=time.time):
        self.cache_dir = cache_dir
        self.ttl = ttl
        self.min_interval = min_interval
        self.retries = retries
        self.use_cache = use_cache
        self.session = session or requests.Session()
        self.sleep = sleep
        self.clock = clock
        self._last_call = {}  # host -> time of last request

    # ---- cache -------------------------------------------------------------
    def _cache_path(self, url):
        return os.path.join(self.cache_dir, hashlib.sha256(url.encode()).hexdigest() + ".json")

    def _cache_read(self, url):
        if not self.use_cache:
            return None
        try:
            with open(self._cache_path(url)) as f:
                entry = json.load(f)
        except (OSError, ValueError):
            return None
        if self.clock() - entry.get("saved", 0) > self.ttl:
            return None
        return entry

    def _cache_write(self, url, data):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._cache_path(url), "w") as f:
            json.dump({"url": url, "saved": self.clock(), "data": data}, f)

    # ---- rate limit --------------------------------------------------------
    def _wait_turn(self, host):
        last = self._last_call.get(host)
        if last is not None:
            gap = self.clock() - last
            if gap < self.min_interval:
                self.sleep(self.min_interval - gap)
        self._last_call[host] = self.clock()

    @staticmethod
    def _retry_after(resp, attempt):
        value = resp.headers.get("Retry-After", "")
        if value.isdigit():
            return min(int(value), MAX_WAIT)
        return min(2 * 2 ** attempt, MAX_WAIT)  # 2, 4, 8 ... seconds

    # ---- main entry --------------------------------------------------------
    def get_json(self, url):
        """Return parsed JSON for `url`. Raises SourceError if it can't."""
        cached = self._cache_read(url)
        if cached is not None:
            return cached["data"]

        host = urlparse(url).netloc
        last_problem = "no attempt made"
        for attempt in range(self.retries + 1):
            self._wait_turn(host)
            try:
                resp = self.session.get(url, timeout=20, headers={
                    "User-Agent": USER_AGENT, "Accept": "application/json"})
            except requests.RequestException as e:
                last_problem = f"network error: {e.__class__.__name__}"
                self.sleep(min(2 * 2 ** attempt, MAX_WAIT))
                continue

            is_json = "json" in resp.headers.get("Content-Type", "")
            if resp.status_code == 429 or resp.status_code >= 500:
                last_problem = f"HTTP {resp.status_code}"
                if attempt < self.retries:
                    self.sleep(self._retry_after(resp, attempt))
                continue
            if resp.status_code == 404:
                if is_json:  # the API itself says "no such record": an empty answer
                    self._cache_write(url, None)
                    return None
                raise SourceError("endpoint unavailable (HTTP 404)")
            if resp.status_code >= 400:
                raise SourceError(f"HTTP {resp.status_code}")
            if not is_json:
                raise SourceError("answer was not JSON (blocked or changed?)")
            try:
                data = resp.json()
            except ValueError:
                raise SourceError("answer was not valid JSON")
            self._cache_write(url, data)
            return data

        raise SourceError(f"gave up after {self.retries + 1} tries ({last_problem})")
