"""MCP server entry point (stdio)."""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.types import ToolAnnotations
from pydantic import Field

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from .http import NDLError
from .service import NDLService

INSTRUCTIONS = """\
Search the National Diet Library of Japan (国立国会図書館): NDL Search catalogue records, the
Digital Collections (dl.ndl.go.jp) and the NDL Lab full-text index of public-domain books.

Typical flow: search -> get_record (access class + permanent links) -> list_frames (frame links)
-> fulltext_search / get_page_text (public-domain items only) -> format_citation.

Rules this server enforces and you should explain to the user:
- Items are 'internet' (anyone can view), 'transmission' (個人送信 / 図書館送信: registered users in
  Japan or participating libraries) or 'in_library' (NDL premises only). For transmission and
  in-library items, give the user the link. Never try to obtain or reproduce their pages or text.
- OCR text and image links are only available for internet-public, public-domain (PDM) items.
- Each answer that uses these results should say that it used the NDL Search API
  (国立国会図書館サーチ). Quote OCR text as OCR: it may contain recognition errors.
- NDL limits concurrent access. This server sends one request at a time and caches results.
  Prefer one well-targeted search over many broad ones.
"""

mcp = _Server("ndl", instructions=INSTRUCTIONS)
_READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
_LOCAL = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
_service: NDLService | None = None


def service() -> NDLService:
    global _service
    if _service is None:
        _service = NDLService()
    return _service


def _err(e: Exception) -> dict:
    return {"error": str(e)}


Availability = Literal["any", "internet", "transmission", "in_library"]


@mcp.tool(annotations=_READ_ONLY)
async def search(
    keyword: Annotated[str | None, Field(description="Free text over all fields (anywhere).")] = None,
    title: Annotated[str | None, Field(description="Words in the title.")] = None,
    creator: Annotated[str | None, Field(description="Author / editor name.")] = None,
    publisher: str | None = None,
    subject: Annotated[str | None, Field(description="Subject heading words, e.g. 養蚕, 郷土史.")] = None,
    ndc: Annotated[str | None, Field(description="NDC class prefix, e.g. 291 (Japanese geography).")] = None,
    era: Annotated[
        str | None,
        Field(description="Publication era shortcut: edo, meiji, taisho, showa, showa_prewar, showa_postwar, heisei, reiwa (or 明治 etc.)."),
    ] = None,
    from_year: Annotated[int | None, Field(description="Published in or after this year.")] = None,
    until_year: Annotated[int | None, Field(description="Published in or before this year.")] = None,
    availability: Annotated[
        Availability,
        Field(description="Restrict to digitised items of one access class. 'any' includes paper-only records."),
    ] = "any",
    digital_only: Annotated[bool, Field(description="Only records with a Digital Collections copy.")] = False,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
    start: Annotated[int, Field(ge=1, le=500, description="1-based position for paging (NDL stops at 500).")] = 1,
) -> dict:
    """Search NDL Search (books, periodicals, articles, digitised material). Returns bibliographic
    summaries, the access class of each digitised copy where known, and permanent links."""
    try:
        return await service().search(
            keyword=keyword, title=title, creator=creator, publisher=publisher, subject=subject, ndc=ndc,
            era=era, from_year=from_year, until_year=until_year,
            availability=None if availability == "any" else availability,
            digital_only=digital_only, limit=limit, start=start,
        )
    except (NDLError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=_READ_ONLY)
async def get_record(
    identifier: Annotated[
        str,
        Field(description="NDL Search URL or item number (R100000002-I…), Digital Collections PID / URL / DOI, or ISBN."),
    ],
) -> dict:
    """Full bibliographic record, its access class (internet / transmission / in_library) and
    permanent links (NDL Search page, Digital Collections viewer, DOI, frame-link template)."""
    try:
        return await service().get_record(identifier)
    except (NDLError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=_READ_ONLY)
async def list_frames(
    pid: Annotated[str, Field(description="Digital Collections PID or URL, e.g. 1311050.")],
    start: Annotated[int, Field(ge=1)] = 1,
    count: Annotated[int, Field(ge=1, le=200)] = 20,
) -> dict:
    """Frame (コマ) list with a permanent link per frame, for internet-public items. For public-domain
    items also IIIF image URLs. For other items returns only the link template (no frame count)."""
    try:
        return await service().list_frames(pid, start=start, count=count)
    except (NDLError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=_READ_ONLY)
async def fulltext_search(
    keyword: Annotated[str, Field(description="Words to find in the OCR text (old and new kanji forms match each other).")],
    pid: Annotated[str | None, Field(description="Search inside this one book only (returns matching frames).")] = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
    start: Annotated[int, Field(ge=0, description="0-based offset.")] = 0,
    classical_only: Annotated[bool | None, Field(description="True: only 古典籍 (pre-modern); False: exclude them.")] = None,
    ndc: Annotated[str | None, Field(description="NDC prefix filter, e.g. 6 (industry).")] = None,
    sort: Annotated[
        Literal["relevance", "publishyear", "publishyear:desc"], Field(description="Sort order.")
    ] = "relevance",
    locate_frames: Annotated[
        int, Field(ge=0, le=10, description="For the top N books, look up which frames match (one extra request each).")
    ] = 3,
) -> dict:
    """Full-text search of public-domain books via NDL Lab's 次世代デジタルライブラリー (experimental).
    Returns OCR snippets with frame numbers and links. Copyrighted material is not in this index."""
    try:
        return await service().fulltext_search(
            keyword, pid=pid, limit=limit, start=start, classic=classical_only, ndc=ndc,
            sort=None if sort == "relevance" else sort, locate_frames=locate_frames,
        )
    except (NDLError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=_READ_ONLY)
async def get_page_text(
    pid: Annotated[str, Field(description="Digital Collections PID.")],
    frame: Annotated[int, Field(ge=1, description="Frame (コマ) number.")],
) -> dict:
    """OCR text of one frame — only for internet-public, public-domain items (checked against NDL's
    IIIF service first). Refuses for anything else and returns the link instead."""
    try:
        return await service().get_page_text(pid, frame)
    except (NDLError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=_READ_ONLY)
async def format_citation(
    identifier: Annotated[str, Field(description="Same identifiers as get_record.")],
    style: Literal["sist02", "chicago"] = "sist02",
    lang: Literal["ja", "en"] = "ja",
    frame: Annotated[int | None, Field(ge=1, description="Cite a specific frame (コマ).")] = None,
    accessed: Annotated[str | None, Field(description="Access date YYYY-MM-DD (default: today).")] = None,
) -> dict:
    """Format a citation in SIST 02 or Chicago (bibliography) style, in Japanese or English
    (English uses Hepburn romanization generated from NDL's kana reading)."""
    try:
        return await service().cite(identifier, style=style, lang=lang, frame=frame, accessed=accessed)
    except (NDLError, ValueError) as e:
        return _err(e)


@mcp.tool(annotations=_LOCAL)
async def explain_availability(
    availability: Annotated[
        Literal["all", "internet", "transmission", "in_library", "not_digitised"],
        Field(description="Which access class to explain."),
    ] = "all",
) -> dict:
    """Explain the NDL access classes: who can read the item, where, what may be reused, and what
    this server will and will not return. No network access."""
    try:
        return NDLService.explain_availability(None if availability == "all" else availability)
    except ValueError as e:
        return _err(e)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
