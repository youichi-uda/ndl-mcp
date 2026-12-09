"""IIIF Presentation manifests from the NDL Digital Collections.

NDL serves manifests only for internet-public items; any other PID answers
``{"checkResult": "NG"}``. A manifest is metadata (labels, frame list), not
page content. Image URLs are passed on only for Public Domain (PDM) items.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .http import NDLError, PoliteClient
from .links import IIIF_MANIFEST


@dataclass
class Frame:
    number: int  # 1-based frame (コマ) number
    label: str
    width: int | None
    height: int | None
    image_service: str  # IIIF Image API base URL


@dataclass
class Manifest:
    pid: str
    available: bool  # False when NDL answered checkResult NG (not internet-public)
    label: str = ""
    access_restrictions: str = ""  # e.g. "PDM"
    attribution: str = ""
    metadata: dict[str, str] = field(default_factory=dict)
    frames: list[Frame] = field(default_factory=list)

    @property
    def is_public_domain(self) -> bool:
        return self.access_restrictions.strip().upper() == "PDM"


def _label(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        first = value[0]
        return first.get("@value", "") if isinstance(first, dict) else str(first)
    if isinstance(value, dict):
        return value.get("@value", "")
    return ""


def parse_manifest(pid: str, text: str) -> Manifest:
    try:
        data = json.loads(text)
    except ValueError as e:
        raise NDLError(f"The IIIF manifest for PID {pid} could not be read ({e}).") from e
    if data.get("checkResult") == "NG" or "sequences" not in data:
        return Manifest(pid=pid, available=False)
    meta = {}
    for m in data.get("metadata", []) or []:
        meta[_label(m.get("label"))] = _label(m.get("value"))
    frames: list[Frame] = []
    for seq in data.get("sequences", [])[:1]:
        for i, canvas in enumerate(seq.get("canvases", []), start=1):
            service = ""
            images = canvas.get("images") or []
            if images:
                res = images[0].get("resource", {})
                service = (res.get("service") or {}).get("@id", "")
            frames.append(
                Frame(
                    number=i,
                    label=_label(canvas.get("label")),
                    width=canvas.get("width"),
                    height=canvas.get("height"),
                    image_service=service,
                )
            )
    return Manifest(
        pid=pid,
        available=True,
        label=_label(data.get("label")),
        access_restrictions=meta.get("Access Restrictions", ""),
        attribution=_label(data.get("attribution")),
        metadata=meta,
        frames=frames,
    )


async def fetch_manifest(client: PoliteClient, pid: str) -> Manifest:
    resp = await client.get(IIIF_MANIFEST.format(pid=pid), ok_statuses=(200, 403, 404))
    if resp.status != 200:
        return Manifest(pid=pid, available=False)
    return parse_manifest(pid, resp.text)


def image_url(frame: Frame, size: str = "!1024,1024") -> str:
    """IIIF Image API URL for a frame (NDL caps sizes at 5000 px)."""
    return f"{frame.image_service}/full/{size}/0/default.jpg" if frame.image_service else ""
