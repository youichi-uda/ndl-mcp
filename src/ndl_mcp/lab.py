"""NDL Lab "Next-Generation Digital Library" (次世代デジタルライブラリー) full-text API.

Experimental service by NDL Lab. It covers only material whose copyright has
expired (about 280,000 books and 80,000 classical works), published under the
Public Domain Mark. Use without application is allowed except use that is both
commercial and continuous. Docs: https://lab.ndl.go.jp/service/tsugidigi/apiinfo/
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field

from .http import NDLError, PoliteClient

LAB_BASE = "https://lab.ndl.go.jp/dl/api"
_FRAME_RE = re.compile(r"\((\d{4,})\.jp2\)")
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class Snippet:
    text: str
    frame: int | None


@dataclass
class BookHit:
    pid: str
    title: str
    volume: str
    responsibility: str
    publisher: str
    published: str
    pages: int | None
    is_classic: bool
    snippets: list[Snippet] = field(default_factory=list)


@dataclass
class PageHit:
    pid: str
    frame: int
    snippet: str


def clean_highlight(raw: str) -> Snippet:
    text = html.unescape(raw)
    frame = None
    m = _FRAME_RE.search(text)
    if m:
        frame = int(m.group(1))
        text = _FRAME_RE.sub("", text)
    text = text.replace("<em>", "【").replace("</em>", "】")
    text = _TAG_RE.sub("", text).strip().rstrip("/").strip()
    return Snippet(text=text, frame=frame)


def window(contents: str, keyword: str, width: int = 60) -> str:
    """A short window of OCR text around the first occurrence of ``keyword``."""
    contents = " ".join(contents.split())
    i = contents.find(keyword) if keyword else -1
    if i < 0:
        return contents[: width * 2] + ("…" if len(contents) > width * 2 else "")
    start = max(0, i - width)
    end = min(len(contents), i + len(keyword) + width)
    body = contents[start:i] + "【" + keyword + "】" + contents[i + len(keyword) : end]
    return ("…" if start > 0 else "") + body + ("…" if end < len(contents) else "")


def _json(resp, what: str):
    try:
        return resp.json()
    except ValueError as e:
        raise NDLError(f"NDL Lab returned an unreadable answer for {what}.") from e


async def search_books(
    client: PoliteClient,
    keyword: str,
    *,
    size: int = 10,
    start: int = 0,
    classic: bool | None = None,
    ndc: str | None = None,
    sort: str | None = None,
    content_only: bool = True,
) -> tuple[int, list[BookHit]]:
    params: dict[str, object] = {"keyword": keyword, "size": max(1, min(size, 50)), "from": max(0, start)}
    if content_only:
        params["searchfield"] = "contentonly"
    if classic is not None:
        params["fc-isClassic"] = "true" if classic else "false"
    if ndc:
        params["f-ndc"] = ndc if ndc.endswith("*") else ndc + "*"
    if sort:
        params["sort"] = sort
    resp = await client.get(f"{LAB_BASE}/book/search", params)
    data = _json(resp, "full-text search")
    hits = []
    for b in data.get("list", []) or []:
        hits.append(
            BookHit(
                pid=str(b.get("id", "")),
                title=b.get("title", "") or "",
                volume=b.get("volume", "") or "",
                responsibility=b.get("responsibility", "") or "",
                publisher=b.get("publisher", "") or "",
                published=str(b.get("published", "") or ""),
                pages=b.get("page"),
                is_classic=bool(b.get("isClassic")),
                snippets=[clean_highlight(h) for h in (b.get("highlights") or [])],
            )
        )
    return int(data.get("hit", 0) or 0), hits


async def search_pages(
    client: PoliteClient, pid: str, keyword: str, *, size: int = 10, start: int = 0
) -> tuple[int, list[PageHit]]:
    params = {"f-book": pid, "q-contents": keyword, "size": max(1, min(size, 50)), "from": max(0, start)}
    resp = await client.get(f"{LAB_BASE}/page/search", params, ok_statuses=(200, 404))
    if resp.status == 404:
        return 0, []
    data = _json(resp, "in-book search")
    hits = []
    for p in data.get("list", []) or []:
        hits.append(PageHit(pid=str(p.get("book", pid)), frame=int(p.get("page", 0) or 0),
                            snippet=window(p.get("contents", "") or "", keyword)))
    return int(data.get("hit", 0) or 0), hits


async def page_text(client: PoliteClient, pid: str, frame: int) -> str | None:
    resp = await client.get(f"{LAB_BASE}/page/{pid}_{frame}", ok_statuses=(200, 404))
    if resp.status == 404:
        return None
    data = _json(resp, "page text")
    if not isinstance(data, dict):
        return None
    text = data.get("contents")
    if not text and data.get("coordjson"):
        # The single-page endpoint leaves "contents" empty and gives OCR lines with coordinates,
        # in NDL's reading order.
        try:
            lines = json.loads(data["coordjson"])
            text = "\n".join(str(x.get("contenttext", "")) for x in lines if x.get("contenttext"))
        except (ValueError, TypeError, AttributeError):
            text = None
    return text.strip() if text else None
