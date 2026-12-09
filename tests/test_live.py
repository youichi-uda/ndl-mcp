"""Opt-in live tests against the real NDL services.

    NDL_MCP_LIVE=1 uv run pytest -m live

They send about ten requests, one at a time and spaced out. Do not run them in CI loops.
"""

import asyncio
import os

import pytest

from ndl_mcp.http import PoliteClient
from ndl_mcp.service import NDLService

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("NDL_MCP_LIVE") != "1", reason="set NDL_MCP_LIVE=1 to run live tests"),
]


def _svc():
    return NDLService(PoliteClient(min_interval=2.0, cache_dir=None))


def test_live_end_to_end():
    async def go():
        svc = _svc()
        try:
            found = await svc.search(title="江戸名所図会", availability="internet", limit=2)
            assert found["total"] > 0
            rec = found["records"][0]
            assert rec["availability"] == "internet" and rec["digital"]

            pid = rec["digital"][0]["pid"]
            frames = await svc.list_frames(pid, count=2)
            assert frames["internet_public"] is True and frames["total_frames"] >= 1

            ft = await svc.fulltext_search("ペンギン", limit=1)
            assert ft["total"] > 0 and ft["results"][0]["pid"]

            refused = await svc.get_page_text("14324286", 5)  # transmission/in-library item
            assert refused["refused"] is True and refused["text"] is None
        finally:
            await svc.client.aclose()

    asyncio.run(go())


def test_live_subject_with_digital_filter():
    async def go():
        svc = _svc()
        try:
            out = await svc.search(subject="養蚕", era="meiji", digital_only=True, limit=3)
            assert out["total"] > 0 and out["records"]
            assert "fallback" in out  # NDL's digitised records carry no subject headings
            assert all(r.get("digital") for r in out["records"])
        finally:
            await svc.client.aclose()

    asyncio.run(go())
