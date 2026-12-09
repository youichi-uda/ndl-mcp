"""Record / replay httpx transports for fixture-based tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "http"


def fixture_name(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:20] + ".json"


class ReplayTransport(httpx.AsyncBaseTransport):
    """Serves recorded responses; fails loudly on any unrecorded request."""

    def __init__(self, directory: Path = FIXTURE_DIR) -> None:
        self.directory = directory
        self.requested: list[str] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.requested.append(url)
        path = self.directory / fixture_name(url)
        if not path.exists():
            raise AssertionError(f"No fixture recorded for {url}")
        data = json.loads(path.read_text(encoding="utf-8"))
        return httpx.Response(
            data["status"],
            headers={"content-type": data.get("content_type", "text/plain; charset=utf-8")},
            content=data["text"].encode("utf-8"),
            request=request,
        )


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self, directory: Path = FIXTURE_DIR) -> None:
        self.directory = directory
        self.inner = httpx.AsyncHTTPTransport()
        self.directory.mkdir(parents=True, exist_ok=True)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        existing = self.directory / fixture_name(str(request.url))
        if existing.exists():  # re-use what is already recorded: fewer requests to NDL
            data = json.loads(existing.read_text(encoding="utf-8"))
            return httpx.Response(data["status"], content=data["text"].encode("utf-8"), request=request)
        resp = await self.inner.handle_async_request(request)
        body = await resp.aread()
        url = str(request.url)
        if resp.status_code != 429:  # never record throttling as a fixture
            payload = {
                "url": url,
                "status": resp.status_code,
                "content_type": resp.headers.get("content-type", ""),
                "text": body.decode("utf-8", errors="replace"),
            }
            (self.directory / fixture_name(url)).write_text(
                json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
            )
        headers = {k: v for k, v in resp.headers.items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")}
        return httpx.Response(resp.status_code, headers=headers, content=body, request=request)
