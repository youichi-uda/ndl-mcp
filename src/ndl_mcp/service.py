"""The operations behind the MCP tools. Every result is a plain JSON-able dict.

Content policy, enforced here and not left to the model:

* Bibliographic records and links are returned for everything.
* OCR text and IIIF image URLs are returned only when NDL marks the item as
  internet-public **and** Public Domain (IIIF manifest "Access Restrictions" =
  PDM). Transmission-service and in-library items get links only; their pages
  and text are never requested.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import asdict

from . import availability as av
from . import iiif, lab
from .citation import format_citation, full_title
from .http import NDLError, PoliteClient
from .links import IIIF_MANIFEST, frame_link, item_links, parse_itemno, parse_pid
from .sru import SRU_URL, Record, build_cql, era_range, parse_response, sru_params
from .sru import _quote as _quote_value

ATTRIBUTION = {
    "ja": "このサービスは、国立国会図書館サーチのAPIを用いています。",
    "en": "This service uses the NDL Search API (国立国会図書館サーチ), National Diet Library, Japan.",
}
LAB_ATTRIBUTION = (
    "Full text: NDL Lab 次世代デジタルライブラリー (experimental), Public Domain Mark. "
    "OCR may contain errors; check the page image."
)
DL_ATTRIBUTION = "出典：国立国会図書館デジタルコレクション / Source: National Diet Library Digital Collections"

MAX_LIMIT = 50
MAX_PIDS = 20


def _availability_block(cls: str) -> dict:
    return {
        "class": cls,
        "label_ja": av.LABELS[cls]["ja"],
        "label_en": av.LABELS[cls]["en"],
        "content_returned_by_this_server": av.CONTENT_ALLOWED[cls],
    }


def _classify(rec: Record, access_filter: str | None) -> str:
    if access_filter:
        return access_filter
    if rec.access_rights:
        mapped = av.from_access_rights(rec.access_rights)
        if mapped:
            return mapped
    return av.UNRESOLVED if rec.digital_pids else av.NOT_DIGITISED


def _summary(rec: Record, cls: str) -> dict:
    out = {
        "title": full_title(rec),
        "creators": rec.creators or ([rec.creator_statement] if rec.creator_statement else []),
        "date": rec.date or rec.year,
        "year": rec.year,
        "publisher": rec.publisher,
        "series": rec.series,
        "material_types": rec.material_types,
        "availability": cls,
        "availability_label": av.LABELS[cls]["en"],
        "ndlsearch_url": rec.ndlsearch_url,
        "itemno": rec.itemno,
    }
    if rec.publication_name:
        out["published_in"] = rec.publication_name
    if rec.digital_pids:
        out["digital"] = [{"pid": p, **item_links(p)} for p in rec.digital_pids[:5]]
        if len(rec.digital_pids) > 5:
            out["digital_more"] = len(rec.digital_pids) - 5
    ids = {k: v for k, v in (("isbn", rec.isbn), ("ndl_bib_id", rec.ndl_bib_id), ("jpno", rec.jpno)) if v}
    if ids:
        out["identifiers"] = ids
    return {k: v for k, v in out.items() if v not in ("", [], None)}


class NDLService:
    def __init__(self, client: PoliteClient | None = None) -> None:
        self.client = client or PoliteClient()

    # -- search ------------------------------------------------------------
    async def search(
        self,
        keyword: str | None = None,
        title: str | None = None,
        creator: str | None = None,
        publisher: str | None = None,
        subject: str | None = None,
        ndc: str | None = None,
        era: str | None = None,
        from_year: int | None = None,
        until_year: int | None = None,
        availability: str | None = None,
        digital_only: bool = False,
        limit: int = 10,
        start: int = 1,
    ) -> dict:
        access = av.normalise(availability)
        if era:
            e_from, e_until = era_range(era)
            from_year = from_year if from_year is not None else e_from
            until_year = until_year if until_year is not None else e_until
        limit = max(1, min(int(limit), MAX_LIMIT))
        cql = build_cql(
            keyword=keyword, title=title, creator=creator, publisher=publisher, subject=subject, ndc=ndc,
            from_year=from_year, until_year=until_year,
            access_code=av.AR_CODES[access] if access else None, digital_only=digital_only,
        )
        resp = await self.client.get(SRU_URL, sru_params(cql, start, limit))
        result = parse_response(resp.text)
        fallback = None
        if result.total == 0 and subject and (digital_only or access):
            # Subject headings in NDL Search come almost only from catalogue records (NDL's and other
            # libraries'), which are not the records that carry the Digital Collections copy: NDL's
            # digitised pre-war books have no subject headings. So `subject AND dpid=…` is often empty
            # (e.g. 養蚕 + Meiji: 489 subject hits, none digitised). Retry in titles, then in all fields.
            subject_clause = f"subject={_quote_value(subject)}"
            for index, how in (("title", "in titles"), ("anywhere", "in all fields (title, contents, notes)")):
                retry_cql = cql.replace(subject_clause, f"{index}={_quote_value(subject)}", 1)
                if retry_cql == cql:
                    break
                resp = await self.client.get(SRU_URL, sru_params(retry_cql, start, limit))
                retry = parse_response(resp.text)
                fallback = {
                    "reason": (
                        "No digitised record matched the subject heading: NDL's digitised items (especially "
                        f"pre-war ones) usually carry no subject headings. Searched the term {how} instead."
                        + (" Results can include works that only mention it." if index == "anywhere" else "")
                    ),
                    "original_query": cql,
                    "original_total": 0,
                }
                if retry.total > 0 or index == "anywhere":
                    cql, result = retry_cql, retry
                    break
        total = result.total
        merged = [_summary(r, _classify(r, access)) for r in result.records]
        out = {
            "query": cql,
            "total": total,
            "returned": len(merged),
            "start": start,
            "next_start": result.next_position if result.next_position and result.next_position <= 500 else None,
            "records": merged,
            "attribution": ATTRIBUTION,
        }
        if fallback:
            out["fallback"] = fallback
        if total > 500:
            out["note"] = "NDL Search returns at most the first 500 hits. Narrow the search (title, era, subject) to see the rest."
        if any(r["availability"] == av.UNRESOLVED for r in merged):
            out["availability_note"] = (
                "Records marked 'unresolved' have a digitised copy whose access class was not checked. "
                "Call get_record, or search again with availability='internet' / 'transmission' / 'in_library'."
            )
        return out

    # -- records -----------------------------------------------------------
    async def _fetch_record(self, identifier: str) -> tuple[Record, str | None]:
        ident = identifier.strip()
        pid = None
        itemno = parse_itemno(ident)
        if not itemno:
            pid = parse_pid(ident)
            if pid:
                itemno = f"R100000039-I{pid}"
        if itemno:
            cql = build_cql(itemno=itemno)
        else:
            digits = ident.replace("-", "")
            if digits.isdigit() and len(digits) in (10, 13):
                cql = f'isbn="{digits}"'
            else:
                raise ValueError(
                    "Give an NDL Search URL or item number (R…-I…), a Digital Collections PID / URL / DOI "
                    "(e.g. 1311050, https://dl.ndl.go.jp/pid/1311050), or an ISBN."
                )
        resp = await self.client.get(SRU_URL, sru_params(cql, 1, 1))
        result = parse_response(resp.text)
        if not result.records:
            raise NDLError(f"No NDL Search record found for '{identifier}'.")
        return result.records[0], pid

    async def resolve_class(self, rec: Record) -> str:
        cls = _classify(rec, None)
        if cls != av.UNRESOLVED:
            return cls
        # A digitised copy is internet, transmission or in-library. Check the first two and conclude the third
        # by elimination: the ARkannai query is very slow on NDL's side (it timed out at 60 s in testing).
        for cand in (av.INTERNET, av.TRANSMISSION):
            cql = build_cql(itemno=rec.itemno, access_code=av.AR_CODES[cand])
            resp = await self.client.get(SRU_URL, sru_params(cql, 1, 1))
            if parse_response(resp.text).total > 0:
                return cand
        return av.IN_LIBRARY

    async def get_record(self, identifier: str) -> dict:
        rec, focus_pid = await self._fetch_record(identifier)
        cls = await self.resolve_class(rec)
        data = {k: v for k, v in asdict(rec).items() if v not in ("", [], None)}
        pids = rec.digital_pids[:MAX_PIDS]
        if focus_pid and focus_pid not in pids:
            pids.insert(0, focus_pid)
        digital = []
        for p in pids:
            entry = {"pid": p, **item_links(p), "frame_link_template": frame_link(p, 1).replace("/1/1", "/1/{frame}")}
            if cls == av.INTERNET:
                entry["iiif_manifest"] = IIIF_MANIFEST.format(pid=p)
            digital.append(entry)
        out = {
            "record": data,
            "availability": _availability_block(cls),
            "how_to_access": av.EXPLANATIONS.get(cls, {}),
            "digital": digital,
            "attribution": ATTRIBUTION,
        }
        if len(rec.digital_pids) > MAX_PIDS:
            out["digital_more"] = len(rec.digital_pids) - MAX_PIDS
        if cls == av.INTERNET and len(pids) > 1:
            out["note"] = (
                "Access class is given per record. Volumes can differ; list_frames checks each PID "
                "against NDL's IIIF service before returning any image link."
            )
        return out

    # -- frames ------------------------------------------------------------
    async def list_frames(self, pid: str, start: int = 1, count: int = 20) -> dict:
        p = parse_pid(pid)
        if not p:
            raise ValueError("Give a Digital Collections PID, e.g. 1311050 or https://dl.ndl.go.jp/pid/1311050.")
        m = await iiif.fetch_manifest(self.client, p)
        base = {"pid": p, **item_links(p), "attribution": ATTRIBUTION}
        if not m.available:
            return {
                **base,
                "internet_public": False,
                "frame_link_template": f"https://dl.ndl.go.jp/pid/{p}/1/{{frame}}",
                "note": (
                    "NDL's IIIF service does not serve this item, so it is not internet-public "
                    "(transmission-service or in-library only, or restricted). Frame count is not available here. "
                    "Use the frame link template with a frame number you already know; the page opens for users "
                    "who have access. This server does not fetch its pages."
                ),
                "how_to_access": av.EXPLANATIONS[av.TRANSMISSION],
            }
        count = max(1, min(int(count), 200))
        start = max(1, int(start))
        frames = []
        for f in m.frames[start - 1 : start - 1 + count]:
            entry = {"frame": f.number, "label": f.label, "link": frame_link(p, f.number)}
            if m.is_public_domain:
                entry["iiif_image"] = iiif.image_url(f)
            frames.append(entry)
        out = {
            **base,
            "internet_public": True,
            "public_domain": m.is_public_domain,
            "access_restrictions": m.access_restrictions,
            "title": m.label,
            "total_frames": len(m.frames),
            "frames": frames,
            "credit": DL_ATTRIBUTION,
        }
        if not m.is_public_domain:
            out["note"] = (
                "Internet-public but not marked Public Domain (e.g. public by permission or by an orphan-works "
                "ruling). Reuse needs the rights holder's permission, so no image URLs are returned."
            )
        if start - 1 + count < len(m.frames):
            out["next_start"] = start + count
        return out

    # -- full text (NDL Lab, public-domain corpus only) ---------------------
    async def fulltext_search(
        self,
        keyword: str,
        pid: str | None = None,
        limit: int = 10,
        start: int = 0,
        classic: bool | None = None,
        ndc: str | None = None,
        sort: str | None = None,
        locate_frames: int = 3,
    ) -> dict:
        if not keyword or not keyword.strip():
            raise ValueError("keyword is required")
        keyword = keyword.strip()
        limit = max(1, min(int(limit), MAX_LIMIT))
        common = {
            "keyword": keyword,
            "scope": "NDL Lab full-text index: public-domain books (~280,000) and classical works (~80,000) only. "
                     "Transmission-service and in-library items are not in this index.",
            "attribution": {**ATTRIBUTION, "full_text": LAB_ATTRIBUTION},
            "tip": "OCR text contains recognition errors. Short keywords find more; check quotes against the page image.",
        }
        if pid:
            p = parse_pid(pid)
            if not p:
                raise ValueError("pid must be a Digital Collections PID")
            total, hits = await lab.search_pages(self.client, p, keyword, size=limit, start=start)
            return {
                **common,
                "pid": p,
                **item_links(p),
                "total": total,
                "pages": [{"frame": h.frame, "snippet": h.snippet, "link": frame_link(p, h.frame)} for h in hits if h.frame],
            }
        total, books = await lab.search_books(
            self.client, keyword, size=limit, start=start, classic=classic, ndc=ndc, sort=sort
        )
        results = []
        locate_frames = max(0, min(int(locate_frames), 10))
        for n, b in enumerate(books):
            hit_frames = []
            if n < locate_frames and not any(sn.frame for sn in b.snippets):
                # Body-text highlights carry no frame number; one in-book search finds the frames.
                _, pages = await lab.search_pages(self.client, b.pid, keyword, size=3)
                hit_frames = [
                    {"frame": h.frame, "snippet": h.snippet, "link": frame_link(b.pid, h.frame)} for h in pages if h.frame
                ]
            results.append({
                "pid": b.pid,
                "title": b.title if (not b.volume or b.volume in b.title) else f"{b.title} {b.volume}",
                "responsibility": b.responsibility,
                "publisher": b.publisher,
                "published": b.published,
                "frames": b.pages,
                "classical": b.is_classic,
                **item_links(b.pid),
                "snippets": [
                    {"text": s.text, "frame": s.frame, "link": frame_link(b.pid, s.frame) if s.frame else None}
                    for s in b.snippets
                ],
                **({"matching_frames": hit_frames} if hit_frames else {}),
            })
        return {**common, "total": total, "start": start, "results": results}

    async def get_page_text(self, pid: str, frame: int) -> dict:
        p = parse_pid(pid)
        if not p:
            raise ValueError("pid must be a Digital Collections PID")
        frame = int(frame)
        if frame < 1:
            raise ValueError("frame numbers start at 1")
        m = await iiif.fetch_manifest(self.client, p)
        if not m.available or not m.is_public_domain:
            return {
                "pid": p,
                "frame": frame,
                "link": frame_link(p, frame),
                "text": None,
                "refused": True,
                "reason": (
                    "This item is not internet-public with expired copyright (Public Domain Mark), so this server "
                    "does not fetch or return its text. Open the link instead if you have access."
                ),
                "attribution": ATTRIBUTION,
            }
        if m.frames and frame > len(m.frames):
            raise ValueError(f"PID {p} has {len(m.frames)} frames; frame {frame} does not exist.")
        text = await lab.page_text(self.client, p, frame)
        return {
            "pid": p,
            "frame": frame,
            "link": frame_link(p, frame),
            "public_domain": True,
            "text": text,
            "note": None if text else "NDL Lab has no OCR text for this frame (not every public-domain item is in the Lab index).",
            "attribution": {**ATTRIBUTION, "full_text": LAB_ATTRIBUTION, "source": DL_ATTRIBUTION},
        }

    # -- citations ---------------------------------------------------------
    async def cite(
        self, identifier: str, style: str = "sist02", lang: str = "ja", frame: int | None = None,
        accessed: str | None = None,
    ) -> dict:
        rec, focus_pid = await self._fetch_record(identifier)
        if focus_pid and not rec.pid:
            # cite the digitised volume the user asked about
            rec.pid = focus_pid
        when = _dt.date.fromisoformat(accessed) if accessed else None
        text = format_citation(rec, style=style, lang=lang, frame=frame, accessed=when)
        out = {"citation": text, "style": style, "lang": lang, "attribution": ATTRIBUTION}
        if lang == "en" and rec.title_reading:
            out["note"] = "Romanization is generated from NDL's kana reading; check particles and long vowels."
        return out

    @staticmethod
    def explain_availability(cls: str | None = None) -> dict:
        if cls:
            key = av.normalise(cls) if cls not in (av.NOT_DIGITISED, av.UNRESOLVED) else cls
            classes = [key] if key else list(av.CLASSES)
        else:
            classes = [*av.CLASSES, av.NOT_DIGITISED]
        return {
            "classes": {
                c: {"label": av.LABELS[c], "explanation": av.EXPLANATIONS.get(c, {}),
                    "content_returned_by_this_server": av.CONTENT_ALLOWED[c]}
                for c in classes
            },
            "news": (
                "On 2026-12-04 NDL moved about 520,000 items from in-library-only to the transmission services; "
                "about 2.78 million items can now be read through them. Some newly added items are not yet "
                "full-text searchable. https://www.ndl.go.jp/news/fy2026/261204_01"
            ),
            "individual_service": "https://www.ndl.go.jp/use/digital_transmission_individuals",
        }
