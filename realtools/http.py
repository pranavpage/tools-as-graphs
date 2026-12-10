"""HTTP for the real public-API tools: generic client name, per-host throttle, on-disk cache of
successful responses (so every condition in an experiment sees the same data and APIs aren't hammered)."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

UA = "tools-as-graphs-research/0.1 (public-API benchmark; no personal data)"
CACHE = Path(__file__).resolve().parent / ".cache"
MIN_GAP = {"nominatim.openstreetmap.org": 1.1, "api.github.com": 1.0, "export.arxiv.org": 3.0,
           "api.coingecko.com": 2.0}
_last: dict[str, float] = {}
_lock = threading.Lock()
_host_locks: dict[str, threading.Lock] = {}


class ApiError(Exception):
    pass


def _key(method, url, params, body):
    return hashlib.sha256(json.dumps([method, url, params, body], sort_keys=True, default=str).encode()).hexdigest()


def request(method: str, url: str, params: dict | None = None, body=None, as_text: bool = False):
    params = {k: v for k, v in (params or {}).items() if v is not None}
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{_key(method, url, params, body)}.json"
    if f.exists():
        return json.loads(f.read_text())["data"]
    host = urlparse(url).netloc
    with _lock:
        hl = _host_locks.setdefault(host, threading.Lock())
    with hl:
        gap = MIN_GAP.get(host, 0.2)
        wait = _last.get(host, 0) + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            r = httpx.request(method, url, params=params, json=body, timeout=25, follow_redirects=True,
                              headers={"User-Agent": UA, "Accept": "application/json, application/atom+xml, */*"})
        except httpx.HTTPError as e:
            raise ApiError(f"{host} unreachable: {type(e).__name__}") from e
        finally:
            _last[host] = time.time()
    if r.status_code == 404:
        raise ApiError(f"not found ({host})")
    if r.status_code in (403, 429):
        raise ApiError(f"{host} rate limit or access denied (HTTP {r.status_code}); try again later")
    if r.status_code >= 400:
        raise ApiError(f"{host} returned HTTP {r.status_code}: {r.text[:200]}")
    data = r.text if as_text else r.json()
    f.write_text(json.dumps({"url": str(r.url), "data": data}))
    return data


def get(url, params=None, as_text=False):
    return request("GET", url, params, None, as_text)


def post(url, body):
    return request("POST", url, None, body)
