"""Citation formatting: SIST 02 and Chicago (bibliography style), Japanese and English."""

from __future__ import annotations

import datetime as _dt
import re
import unicodedata

from .links import DOI_URL, frame_link, item_links
from .romanize import romanize, romanize_name
from .sru import Record

STYLES = ("sist02", "chicago")
LANGS = ("ja", "en")

_PLACES = {
    "東京": "Tokyo", "大阪": "Osaka", "京都": "Kyoto", "江戸": "Edo", "横浜": "Yokohama",
    "名古屋": "Nagoya", "神戸": "Kobe", "札幌": "Sapporo", "仙台": "Sendai", "福岡": "Fukuoka",
    "浪華": "Osaka", "大坂": "Osaka", "京": "Kyoto",
}


def _nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").strip()


def _kanji_name(name: str) -> str:
    """'市古, 夏生, 1947-' -> '市古夏生'."""
    parts = [p.strip() for p in _nfkc(name).split(",")]
    parts = [p for p in parts if p and not re.match(r"^[\d\-\s?]+$", p)]
    if len(parts) >= 2 and all(re.search(r"[぀-ヿ一-鿿]", p) for p in parts[:2]):
        return "".join(parts[:2])
    return ", ".join(parts)


def _year(rec: Record) -> str:
    y = _nfkc(rec.year)
    m = re.match(r"\d{4}", y)
    return m.group(0) if m else ""


def _date_ja(rec: Record) -> str:
    d = _nfkc(rec.date)
    y = _year(rec)
    if d and y and y not in d:
        return f"{d} ({y})"
    return d or y


def _is_editor(rec: Record) -> bool:
    st = rec.creator_statement
    return bool(st) and ("編" in st) and ("著" not in st)


def _pages(rec: Record) -> str:
    m = re.match(r"\s*([\d,]+)\s*[pP]", _nfkc(rec.extent))
    return f"{m.group(1)}p" if m else ""


def _link(rec: Record, frame: int | None) -> str:
    pid = rec.pid or (rec.digital_pids[0] if rec.digital_pids else "")
    if pid and frame:
        return frame_link(pid, frame)
    if pid:
        return DOI_URL.format(pid=pid) if (rec.doi or rec.pid) else item_links(pid)["viewer"]
    return rec.ndlsearch_url


def full_title(rec: Record) -> str:
    """Title plus volume, unless the catalogue title already contains the volume."""
    if rec.volume and _nfkc(rec.volume) not in _nfkc(rec.title):
        return f"{rec.title} {rec.volume}"
    return rec.title


def _is_article(rec: Record) -> bool:
    return bool(rec.publication_name) and ("記事" in rec.material_types or "論文" in " ".join(rec.material_types) or bool(rec.page_range))


def _en_title(rec: Record) -> str:
    if rec.title_reading:
        return f"{romanize(rec.title_reading)} {rec.title}"
    return rec.title


def _en_names(rec: Record) -> list[str]:
    out = []
    for i, name in enumerate(rec.creators):
        reading = rec.creator_readings[i] if i < len(rec.creator_readings) else ""
        out.append(romanize_name(reading) if reading else _kanji_name(name))
    return out


def _join_en(names: list[str]) -> str:
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + ", and " + names[-1]


def _place_en(place: str) -> str:
    p = _nfkc(place)
    return _PLACES.get(p, p)


def format_citation(
    rec: Record,
    *,
    style: str = "sist02",
    lang: str = "ja",
    frame: int | None = None,
    accessed: _dt.date | None = None,
) -> str:
    style = style.lower().replace(" ", "").replace("_", "")
    if style in ("sist", "sist02"):
        style = "sist02"
    if style not in STYLES:
        raise ValueError(f"Unknown style '{style}'. Use sist02 or chicago.")
    if lang not in LANGS:
        raise ValueError("lang must be 'ja' or 'en'.")
    accessed = accessed or _dt.date.today()
    url = _link(rec, frame)
    online = "dl.ndl.go.jp" in url or "doi.org" in url
    if style == "sist02":
        return _sist02(rec, lang, url, online, frame, accessed)
    return _chicago(rec, lang, url, online, frame, accessed)


def _sist02(rec, lang, url, online, frame, accessed) -> str:
    parts: list[str] = []
    if lang == "ja":
        author = rec.creator_statement or ", ".join(_kanji_name(c) for c in rec.creators)
        if author:
            parts.append(author.rstrip(". ") + ".")
        if _is_article(rec):
            parts.append(rec.title.rstrip(". ") + ".")
            journal = [rec.publication_name, _year(rec)]
            vol = ", ".join(x for x in (rec.publication_volume, f"({rec.publication_issue})" if rec.publication_issue else "") if x)
            seg = ", ".join(x for x in journal if x)
            if vol:
                seg += f", {vol}"
            if rec.page_range:
                seg += f", p. {_nfkc(rec.page_range)}"
            parts.append(seg + ".")
        else:
            parts.append(full_title(rec).rstrip(". ") + ".")
            pub = ", ".join(x for x in (rec.edition, rec.publisher, _date_ja(rec), _pages(rec)) if x)
            if rec.series:
                pub += f", ({rec.series})"
            if pub:
                parts.append(pub + ".")
            if rec.isbn:
                parts.append(f"ISBN {rec.isbn}.")
        if online:
            where = "国立国会図書館デジタルコレクション"
            fr = f", コマ {frame}" if frame else ""
            parts.append(f"{where}{fr}, {url}, (参照 {accessed.isoformat()}).")
        else:
            parts.append(f"国立国会図書館サーチ, {url}, (参照 {accessed.isoformat()}).")
        return " ".join(parts)

    # English rendering of the SIST 02 order
    names = _en_names(rec)
    if names:
        role = (", eds" if len(names) > 1 else ", ed") if _is_editor(rec) else ""
        parts.append("; ".join(names) + role + ".")
    parts.append(_en_title(rec).rstrip(". ") + ".")
    if _is_article(rec):
        seg = ", ".join(x for x in (rec.publication_name, _year(rec), rec.publication_volume) if x)
        if rec.publication_issue:
            seg += f"({rec.publication_issue})"
        if rec.page_range:
            seg += f", p. {_nfkc(rec.page_range)}"
        parts.append(seg + ".")
    else:
        publisher = romanize(rec.publisher_reading, capitalize="all") if rec.publisher_reading else rec.publisher
        pub = ", ".join(x for x in (publisher, _year(rec) or _nfkc(rec.date), _pages(rec)) if x)
        if pub:
            parts.append(pub + ".")
        if rec.isbn:
            parts.append(f"ISBN {rec.isbn}.")
    where = "National Diet Library Digital Collections" if online else "NDL Search"
    fr = f", frame {frame}" if frame else ""
    parts.append(f"{where}{fr}, {url}, (accessed {accessed.isoformat()}).")
    return " ".join(parts)


def _chicago(rec, lang, url, online, frame, accessed) -> str:
    if lang == "ja":
        author = ", ".join(_kanji_name(c) for c in rec.creators) or rec.creator_statement
        if author and _is_editor(rec):
            author += "編"
        parts = [author + "." if author else ""]
        if _is_article(rec):
            parts.append(f"「{rec.title}」")
            seg = f"『{rec.publication_name}』"
            if rec.publication_volume:
                seg += f" {rec.publication_volume}"
            if rec.publication_issue:
                seg += f", no. {rec.publication_issue}"
            seg += f" ({_year(rec)})" if _year(rec) else ""
            if rec.page_range:
                seg += f": {_nfkc(rec.page_range)}"
            parts.append(seg + ".")
        else:
            parts.append(f"『{full_title(rec)}』.")
            place = _nfkc(rec.publisher_place)
            pub = f"{place}: " if place else ""
            pub += ", ".join(x for x in (rec.publisher, _date_ja(rec)) if x)
            if pub:
                parts.append(pub + ".")
        if frame:
            parts.append(f"コマ {frame}.")
        parts.append(f"{url} (参照 {accessed.isoformat()}).")
        return " ".join(p for p in parts if p)

    names = _en_names(rec)
    author = _join_en(names)
    if author and _is_editor(rec):
        author += ", eds." if len(names) > 1 else ", ed."
    parts = [author.rstrip(".") + "." if author else ""]
    if _is_article(rec):
        parts.append(f"“{_en_title(rec)}.”")
        seg = rec.publication_name
        if rec.publication_volume:
            seg += f" {rec.publication_volume}"
        if rec.publication_issue:
            seg += f", no. {rec.publication_issue}"
        if _year(rec):
            seg += f" ({_year(rec)})"
        if rec.page_range:
            seg += f": {_nfkc(rec.page_range)}"
        parts.append(seg + ".")
    else:
        vol = rec.volume if rec.volume and _nfkc(rec.volume) not in _nfkc(rec.title) else ""
        parts.append(f"{_en_title(rec)}{(' ' + vol) if vol else ''}.")
        place = _place_en(rec.publisher_place)
        publisher = romanize(rec.publisher_reading, capitalize="all") if rec.publisher_reading else rec.publisher
        pub = f"{place}: " if place else ""
        pub += ", ".join(x for x in (publisher, _year(rec) or _nfkc(rec.date)) if x)
        if pub:
            parts.append(pub + ".")
    if frame:
        parts.append(f"Frame {frame}.")
    where = "National Diet Library Digital Collections. " if online else "NDL Search. "
    parts.append(f"{where}{url}.")
    return " ".join(p for p in parts if p)
