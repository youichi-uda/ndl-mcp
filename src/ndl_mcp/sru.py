"""NDL Search SRU: CQL query building and DC-NDL (RDF/XML) parsing."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .http import NDLError

SRU_URL = "https://ndlsearch.ndl.go.jp/api/sru"
MAX_RECORDS = 500  # hard limit of the API

NS = {
    "srw": "http://www.loc.gov/zing/srw/",
    "diag": "http://www.loc.gov/zing/srw/diagnostic/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "dcndl": "http://ndl.go.jp/dcndl/terms/",
    "foaf": "http://xmlns.com/foaf/0.1/",
}
RDF_ABOUT = f"{{{NS['rdf']}}}about"
RDF_RESOURCE = f"{{{NS['rdf']}}}resource"
RDF_DATATYPE = f"{{{NS['rdf']}}}datatype"
RDFS_LABEL = f"{{{NS['rdfs']}}}label"

ERAS = {
    "edo": (1603, 1867),
    "meiji": (1868, 1912),
    "taisho": (1912, 1926),
    "showa": (1926, 1989),
    "showa_prewar": (1926, 1945),
    "showa_postwar": (1945, 1989),
    "heisei": (1989, 2019),
    "reiwa": (2019, None),
}
ERA_ALIASES = {
    "江戸": "edo", "明治": "meiji", "大正": "taisho", "昭和": "showa",
    "戦前": "showa_prewar", "戦後": "showa_postwar", "平成": "heisei", "令和": "reiwa",
}

_DL_PID_RE = re.compile(r"dl\.ndl\.go\.jp/(?:info:ndljp/)?pid/(\d+)")
_DL_ITEM_RE = re.compile(r"/books/R100000039-I(\d+)#item")


def era_range(era: str) -> tuple[int, int | None]:
    key = ERA_ALIASES.get(era.strip(), era.strip().lower())
    if key not in ERAS:
        raise ValueError(f"Unknown era '{era}'. Use one of: {', '.join(ERAS)} (or 明治, 大正, 昭和, 江戸 …).")
    return ERAS[key]


def _quote(value: str) -> str:
    v = value.replace("\\", " ").replace('"', " ").strip()
    if not v:
        raise ValueError("empty search value")
    return f'"{v}"'


def build_cql(
    *,
    keyword: str | None = None,
    title: str | None = None,
    creator: str | None = None,
    publisher: str | None = None,
    subject: str | None = None,
    ndc: str | None = None,
    from_year: int | None = None,
    until_year: int | None = None,
    access_code: str | None = None,
    itemno: str | None = None,
    digital_only: bool = False,
) -> str:
    """Build an NDL CQL query. NDL's CQL supports AND only (no OR)."""
    parts: list[str] = []
    if itemno:
        parts.append(f"itemno={_quote(itemno)}")
    if keyword:
        parts.append(f"anywhere={_quote(keyword)}")
    if title:
        parts.append(f"title={_quote(title)}")
    if creator:
        parts.append(f"creator={_quote(creator)}")
    if publisher:
        parts.append(f"publisher={_quote(publisher)}")
    if subject:
        parts.append(f"subject={_quote(subject)}")
    if ndc:
        parts.append(f"ndc={_quote(ndc)}")
    if from_year is not None:
        parts.append(f'from="{int(from_year):04d}"')
    if until_year is not None:
        parts.append(f'until="{int(until_year):04d}"')
    if access_code:
        parts.append(f"dpid={access_code}")
    elif digital_only:
        parts.append("dpid=ndl-dl")
    if not parts:
        raise ValueError("Give at least one search term (keyword, title, creator, publisher, subject or ndc).")
    only_filters = all(p.startswith(("from=", "until=", "dpid=")) for p in parts)
    if only_filters:
        raise ValueError("Give at least one search term besides the year and availability filters.")
    return " AND ".join(parts)


@dataclass
class Record:
    itemno: str
    ndlsearch_url: str
    title: str = ""
    title_reading: str = ""
    volume: str = ""
    creators: list[str] = field(default_factory=list)
    creator_readings: list[str] = field(default_factory=list)
    creator_statement: str = ""
    publisher: str = ""
    publisher_place: str = ""
    publisher_reading: str = ""
    date: str = ""
    year: str = ""
    extent: str = ""
    series: str = ""
    edition: str = ""
    subjects: list[str] = field(default_factory=list)
    ndc: str = ""
    ndlc: str = ""
    material_types: list[str] = field(default_factory=list)
    language: str = ""
    isbn: str = ""
    issn: str = ""
    ndl_bib_id: str = ""
    jpno: str = ""
    doi: str = ""
    pid: str = ""  # PID of this record if it is itself a Digital Collections record
    digital_pids: list[str] = field(default_factory=list)
    part_of_pid: str = ""
    access_rights: str = ""  # raw dcterms:accessRights
    rights: str = ""  # raw dcterms:rights (e.g. PDM)
    publication_name: str = ""  # journal / parent title for articles
    publication_volume: str = ""
    publication_issue: str = ""
    page_range: str = ""
    descriptions: list[str] = field(default_factory=list)

    @property
    def is_public_domain(self) -> bool:
        return self.rights.upper() == "PDM"


@dataclass
class SearchResult:
    total: int
    next_position: int | None
    records: list[Record]


def _text(el: ET.Element | None) -> str:
    return (el.text or "").strip() if el is not None else ""


def _value(el: ET.Element) -> str:
    """Text of a literal or of an rdf:Description/rdf:value or foaf:Agent/foaf:name."""
    if el.text and el.text.strip():
        return el.text.strip()
    for path in ("rdf:Description/rdf:value", "foaf:Agent/foaf:name"):
        v = el.find(path, NS)
        if v is not None and v.text:
            return v.text.strip()
    return ""


def _reading(el: ET.Element) -> str:
    v = el.find("rdf:Description/dcndl:transcription", NS)
    return _text(v)


def _uniq(items):
    seen = set()
    out = []
    for i in items:
        if i and i not in seen:
            seen.add(i)
            out.append(i)
    return out


def parse_rdf(rdf: ET.Element) -> Record | None:
    admin = rdf.find("dcndl:BibAdminResource", NS)
    about = admin.get(RDF_ABOUT, "") if admin is not None else ""
    if not about:
        return None
    itemno = about.rsplit("/", 1)[-1]
    rec = Record(itemno=itemno, ndlsearch_url=about)

    main = None
    for br in rdf.findall("dcndl:BibResource", NS):
        if br.find("dcterms:title", NS) is not None:
            main = br
            break
    if main is None:
        return rec

    rec.title = _text(main.find("dcterms:title", NS))
    t = main.find("dc:title", NS)
    if t is not None:
        rec.title_reading = _reading(t)
    rec.volume = ", ".join(_value(v) for v in main.findall("dcndl:volume", NS) if _value(v))
    rec.edition = _text(main.find("dcndl:edition", NS))
    rec.series = "; ".join(_value(s) for s in main.findall("dcndl:seriesTitle", NS) if _value(s))

    pairs = [(_value(c), _text(c.find("foaf:Agent/dcndl:transcription", NS))) for c in main.findall("dcterms:creator", NS)]
    rec.creator_statement = " ; ".join(_text(c) for c in main.findall("dc:creator", NS) if _text(c))
    if not any(name for name, _ in pairs):
        pairs = [(_text(c), "") for c in main.findall("dc:creator", NS)]
    seen: set[str] = set()
    for name, reading in pairs:
        if name and name not in seen:
            seen.add(name)
            rec.creators.append(name)
            rec.creator_readings.append(reading)

    pub = main.find("dcterms:publisher/foaf:Agent", NS)
    if pub is not None:
        rec.publisher = _text(pub.find("foaf:name", NS))
        rec.publisher_place = _text(pub.find("dcndl:location", NS))
        rec.publisher_reading = _text(pub.find("dcndl:transcription", NS))

    rec.date = _text(main.find("dcterms:date", NS))
    rec.year = _text(main.find("dcterms:issued", NS))
    rec.extent = _text(main.find("dcterms:extent", NS))
    rec.language = _text(main.find("dcterms:language", NS))
    rec.publication_name = _text(main.find("dcndl:publicationName", NS))
    rec.publication_volume = _text(main.find("dcndl:publicationVolume", NS))
    rec.publication_issue = _text(main.find("dcndl:number", NS))
    rec.page_range = _text(main.find("dcndl:pageRange", NS))
    rec.access_rights = _text(main.find("dcterms:accessRights", NS))
    rights = [_text(r) for r in main.findall("dcterms:rights", NS)]
    rec.rights = "PDM" if any(r.upper() == "PDM" for r in rights) else (rights[0] if rights else "")
    rec.descriptions = _uniq(_text(d) for d in main.findall("dcterms:description", NS))

    subjects = []
    for s in main.findall("dcterms:subject", NS):
        res = s.get(RDF_RESOURCE, "")
        if "/class/ndc" in res and not rec.ndc:
            rec.ndc = res.rsplit("/", 1)[-1]
        elif "/class/ndlc/" in res and not rec.ndlc:
            rec.ndlc = res.rsplit("/", 1)[-1]
        else:
            v = _value(s)
            if v:
                subjects.append(v)
    rec.subjects = _uniq(subjects)

    rec.material_types = _uniq(m.get(RDFS_LABEL, "") for m in main.findall("dcndl:materialType", NS))

    for ident in main.findall("dcterms:identifier", NS):
        kind = ident.get(RDF_DATATYPE, "").rsplit("/", 1)[-1]
        val = _text(ident)
        if kind in ("ISBN", "ISBN13") and not rec.isbn:
            rec.isbn = val
        elif kind == "ISSN" and not rec.issn:
            rec.issn = val
        elif kind == "NDLBibID" and not rec.ndl_bib_id:
            rec.ndl_bib_id = val
        elif kind == "JPNO" and not rec.jpno:
            rec.jpno = val
        elif kind == "DOI" and not rec.doi:
            rec.doi = val
        elif kind == "NDLJP":
            rec.pid = val.rsplit("/", 1)[-1]

    part = main.find("dcterms:isPartOf", NS)
    if part is not None:
        m = _DL_PID_RE.search(part.get(RDF_RESOURCE, ""))
        if m:
            rec.part_of_pid = m.group(1)

    pids: list[str] = []
    if rec.pid:
        pids.append(rec.pid)
    for el in rdf.iter():
        tag = el.tag
        res = el.get(RDF_RESOURCE) or el.get(RDF_ABOUT) or ""
        if not res:
            continue
        if tag == f"{{{NS['dcterms']}}}isPartOf":
            continue
        m = _DL_PID_RE.search(res) or _DL_ITEM_RE.search(res)
        if m:
            pids.append(m.group(1))
    rec.digital_pids = _uniq(pids)
    return rec


def parse_response(xml_text: str) -> SearchResult:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise NDLError(f"NDL returned a response this server could not read ({e}).") from e

    diag = root.find("srw:diagnostics/diag:diagnostic", NS)
    if diag is not None:
        message = _text(diag.find("diag:message", NS))
        if "does not exist" in message.lower():
            return SearchResult(0, None, [])
        raise NDLError(f"NDL Search rejected the query: {message or 'unknown error'}")

    total = int(_text(root.find("srw:numberOfRecords", NS)) or 0)
    nxt = _text(root.find("srw:nextRecordPosition", NS))
    records: list[Record] = []
    for rd in root.findall("srw:records/srw:record/srw:recordData", NS):
        rdf = rd.find("rdf:RDF", NS)
        if rdf is None and rd.text and rd.text.strip():
            try:
                rdf = ET.fromstring(rd.text.strip())
            except ET.ParseError:
                continue
        if rdf is None:
            continue
        rec = parse_rdf(rdf)
        if rec is not None:
            records.append(rec)
    return SearchResult(total, int(nxt) if nxt.isdigit() else None, records)


def sru_params(cql: str, start: int = 1, maximum: int = 10) -> dict[str, object]:
    maximum = max(1, min(int(maximum), MAX_RECORDS))
    start = max(1, int(start))
    if start + maximum - 1 > MAX_RECORDS:
        raise ValueError("NDL Search cannot page past the 500th result. Narrow the search instead.")
    return {
        "operation": "searchRetrieve",
        "version": "1.2",
        "recordSchema": "dcndl",
        "recordPacking": "string",
        "query": cql,
        "startRecord": start,
        "maximumRecords": maximum,
    }
