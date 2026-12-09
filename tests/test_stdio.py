"""Start the real server over stdio and talk MCP to it (no NDL traffic: offline tool only)."""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED = {
    "search", "get_record", "list_frames", "fulltext_search", "get_page_text", "format_citation",
    "explain_availability",
}


def test_stdio_server_lists_tools_and_answers():
    params = StdioServerParameters(command=sys.executable, args=["-m", "ndl_mcp.server"])

    async def go():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                tools = await session.list_tools()
                result = await session.call_tool("explain_availability", {"availability": "transmission"})
                return init, tools, result

    init, tools, result = asyncio.run(asyncio.wait_for(go(), 60))
    assert "国立国会図書館" in (init.instructions or "")
    names = {t.name for t in tools.tools}
    assert names == EXPECTED
    for t in tools.tools:
        ann = t.annotations
        read_only = getattr(ann, "read_only_hint", None)  # mcp 2.x
        if read_only is None:
            read_only = getattr(ann, "readOnlyHint", None)  # mcp 1.x
        assert read_only is True
    text = result.content[0].text
    data = json.loads(text)
    assert data["classes"]["transmission"]["content_returned_by_this_server"] is False
