"""Permanent link and identifier helpers."""

from __future__ import annotations

import re

NDLSEARCH_BOOK = "https://ndlsearch.ndl.go.jp/books/{itemno}"
DL_ITEM = "https://dl.ndl.go.jp/pid/{pid}"
DL_FRAME = "https://dl.ndl.go.jp/pid/{pid}/1/{frame}"
DOI_URL = "https://doi.org/10.11501/{pid}"
IIIF_MANIFEST = "https://dl.ndl.go.jp/api/iiif/{pid}/manifest.json"

_PID_RE = re.compile(r"(?:info:ndljp/pid/|dl\.ndl\.go\.jp/(?:info:ndljp/)?pid/|10\.11501/)(\d+)")
_ITEMNO_RE = re.compile(r"(R\d{9}-I[0-9A-Za-z_\-]+)")


def parse_pid(value: str) -> str | None:
    """Return the numeric Digital Collections PID in ``value``, or None.

    Accepts ``1311050``, ``info:ndljp/pid/1311050``, ``https://dl.ndl.go.jp/pid/1311050/1/5``,
    ``10.11501/1311050`` and DOI URLs.
    """
    value = value.strip()
    if value.isdigit():
        return value
    m = _PID_RE.search(value)
    return m.group(1) if m else None


def parse_itemno(value: str) -> str | None:
    """Return an NDL Search item number such as ``R100000002-I000002596122``."""
    m = _ITEMNO_RE.search(value.strip())
    return m.group(1) if m else None


def item_links(pid: str) -> dict[str, str]:
    return {
        "viewer": DL_ITEM.format(pid=pid),
        "doi": DOI_URL.format(pid=pid),
        "info_uri": f"info:ndljp/pid/{pid}",
    }


def frame_link(pid: str, frame: int) -> str:
    if frame < 1:
        raise ValueError("frame numbers start at 1")
    return DL_FRAME.format(pid=pid, frame=frame)


def ndlsearch_link(itemno: str) -> str:
    return NDLSEARCH_BOOK.format(itemno=itemno)
