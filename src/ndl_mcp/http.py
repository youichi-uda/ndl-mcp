"""Polite HTTP access to NDL services.

NDL limits concurrent requests ("同時リクエスト数には制限を設けています") and
publishes no numeric limit, so this client:

* sends one request at a time for the whole process (a single lock shared by
  every NDL host),
* waits at least ``min_interval`` seconds between the end of one request and
  the start of the next,
* backs off and retries on HTTP 429 / 503 (honouring ``Retry-After``),
* caches successful responses in memory and, unless disabled, on disk.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import httpx

from . import __version__

USER_AGENT = os.environ.get("NDL_MCP_USER_AGENT") or f"ndl-mcp/{__version__} (MCP research client; one request at a time)"

DEFAULT_MIN_INTERVAL = 1.5  # seconds between requests
DEFAULT_TTL = 7 * 24 * 3600  # bibliographic data changes slowly
DEFAULT_TIMEOUT = 60.0
RETRY_STATUSES = {429, 502, 503, 504}
MAX_RETRIES = 4
BACKOFF_BASE = 5.0  # 5, 10, 20, 40 s
MAX_PENALTY = 12.0  # extra seconds between requests after repeated 429s


class NDLError(Exception):
    """An error worth showing to the user as-is."""


class NDLBusyError(NDLError):
    """NDL kept answering 429 (too many concurrent requests) after retries."""


@dataclass
class Response:
    url: str
    status: int
    text: str
    from_cache: bool = False

    def json(self):
        return json.loads(self.text)


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def default_cache_dir() -> Path | None:
    value = os.environ.get("NDL_MCP_CACHE_DIR")
    if value is not None:
        if value.strip().lower() in {"", "off", "none", "0"}:
            return None
        return Path(value)
    base = os.environ.get("XDG_CACHE_HOME") or os.environ.get("LOCALAPPDATA")
    root = Path(base) if base else Path.home() / ".cache"
    return root / "ndl-mcp"


class PoliteClient:
    """Serialised, rate-limited, cached GET client."""

    def __init__(
        self,
        *,
        min_interval: float | None = None,
        ttl: float | None = None,
        cache_dir: Path | None | str = "default",
        transport: httpx.AsyncBaseTransport | None = None,
        sleep=asyncio.sleep,
        backoff_base: float = BACKOFF_BASE,
        max_retries: int = MAX_RETRIES,
    ) -> None:
        self.min_interval = (
            min_interval if min_interval is not None else _env_float("NDL_MCP_MIN_INTERVAL", DEFAULT_MIN_INTERVAL)
        )
        # NDL asks for gentle access: never go below 1 request/second.
        self.min_interval = max(self.min_interval, 1.0) if transport is None else self.min_interval
        self.ttl = ttl if ttl is not None else _env_float("NDL_MCP_CACHE_TTL", DEFAULT_TTL)
        self.cache_dir = default_cache_dir() if cache_dir == "default" else (Path(cache_dir) if cache_dir else None)
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last_request_end = 0.0
        self._memory: dict[str, tuple[float, Response]] = {}
        self._sleep = sleep
        self.backoff_base = backoff_base
        self.max_retries = max_retries
        self._penalty = 0.0  # extra spacing after HTTP 429, decays on success
        self.request_count = 0  # network requests actually sent (for tests / diagnostics)

    # -- cache -------------------------------------------------------------
    @staticmethod
    def cache_key(url: str, params: Mapping[str, object] | None) -> str:
        items = sorted((k, str(v)) for k, v in (params or {}).items() if v is not None)
        return url + "?" + json.dumps(items, ensure_ascii=False)

    def _disk_path(self, key: str) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def _cache_get(self, key: str) -> Response | None:
        now = time.time()
        hit = self._memory.get(key)
        if hit and now - hit[0] < self.ttl:
            return Response(hit[1].url, hit[1].status, hit[1].text, from_cache=True)
        path = self._disk_path(key)
        if path and path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if now - data["ts"] < self.ttl:
                    resp = Response(data["url"], data["status"], data["text"], from_cache=True)
                    self._memory[key] = (data["ts"], resp)
                    return resp
            except (OSError, ValueError, KeyError):
                pass
        return None

    def _cache_put(self, key: str, resp: Response) -> None:
        ts = time.time()
        self._memory[key] = (ts, resp)
        if len(self._memory) > 1024:
            oldest = sorted(self._memory.items(), key=lambda kv: kv[1][0])[:256]
            for k, _ in oldest:
                self._memory.pop(k, None)
        path = self._disk_path(key)
        if path:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                payload = {"ts": ts, "url": resp.url, "status": resp.status, "text": resp.text}
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass  # cache is best-effort

    # -- network -----------------------------------------------------------
    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers={"User-Agent": USER_AGENT},
                timeout=DEFAULT_TIMEOUT,
                follow_redirects=True,
                transport=self._transport,
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def get(
        self,
        url: str,
        params: Mapping[str, object] | None = None,
        *,
        cache: bool = True,
        ok_statuses: tuple[int, ...] = (200,),
    ) -> Response:
        """GET ``url``. Returns responses whose status is in ``ok_statuses``; raises NDLError otherwise."""
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        key = self.cache_key(url, clean)
        if cache:
            hit = self._cache_get(key)
            if hit is not None:
                return hit

        async with self._lock:
            if cache:  # another task may have filled it while we waited
                hit = self._cache_get(key)
                if hit is not None:
                    return hit
            client = await self._get_client()
            attempt = 0
            while True:
                wait = self.min_interval + self._penalty - (time.monotonic() - self._last_request_end)
                if wait > 0:
                    await self._sleep(wait)
                try:
                    self.request_count += 1
                    r = await client.get(url, params=clean)
                except httpx.TimeoutException as e:
                    self._last_request_end = time.monotonic()
                    if attempt < 1:  # one retry after a pause; NDL is sometimes slow under load
                        attempt += 1
                        await self._sleep(self.backoff_base * 2)
                        continue
                    raise NDLError(f"NDL did not answer within {DEFAULT_TIMEOUT:.0f}s ({url}). Try again later.") from e
                except httpx.HTTPError as e:
                    raise NDLError(f"Network error talking to NDL ({url}): {e}") from e
                finally:
                    self._last_request_end = time.monotonic()

                if r.status_code == 429:
                    # NDL's concurrency limit is shared by all its users. Slow down for the following
                    # requests too, not just this retry; recover gradually after successes.
                    self._penalty = min(max(self._penalty * 2, 2.0), MAX_PENALTY)
                elif r.status_code == 200 and self._penalty:
                    self._penalty = self._penalty / 2 if self._penalty > 1.0 else 0.0
                if r.status_code in RETRY_STATUSES and attempt < self.max_retries:
                    attempt += 1
                    delay = self._retry_delay(r, attempt)
                    await self._sleep(delay)
                    continue
                if r.status_code == 429:
                    raise NDLBusyError(
                        "NDL is limiting requests right now (HTTP 429: 同時アクセス数の上限). "
                        "This server already retried with back-off; please wait a minute and try again."
                    )
                resp = Response(str(r.url), r.status_code, r.text)
                if r.status_code not in ok_statuses:
                    raise NDLError(f"NDL returned HTTP {r.status_code} for {r.url}")
                if cache and r.status_code == 200:
                    self._cache_put(key, resp)
                return resp

    def _retry_delay(self, r: httpx.Response, attempt: int) -> float:
        retry_after = r.headers.get("Retry-After")
        if retry_after:
            try:
                return min(float(retry_after), 120.0)
            except ValueError:
                pass
        return self.backoff_base * (2 ** (attempt - 1)) + random.uniform(0, 1)
