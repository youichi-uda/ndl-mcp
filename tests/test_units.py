import asyncio
import datetime as dt

import httpx
import pytest

from ndl_mcp import availability as av
from ndl_mcp.citation import format_citation
from ndl_mcp.http import NDLBusyError, NDLError, PoliteClient
from ndl_mcp.iiif import parse_manifest
from ndl_mcp.lab import clean_highlight, window
from ndl_mcp.links import frame_link, parse_itemno, parse_pid
from ndl_mcp.romanize import romanize, romanize_name
from ndl_mcp.sru import Record, build_cql, era_range, parse_response, sru_params


def run(coro):
    return asyncio.run(coro)


# -- links ---------------------------------------------------------------
@pytest.mark.parametrize(
    "value,pid",
    [
        ("1311050", "1311050"),
        ("info:ndljp/pid/1311050", "1311050"),
        ("https://dl.ndl.go.jp/pid/1311050/1/5", "1311050"),
        ("https://dl.ndl.go.jp/info:ndljp/pid/1311050", "1311050"),
        ("https://doi.org/10.11501/1311050", "1311050"),
        ("R100000002-I000002596122", None),
    ],
)
def test_parse_pid(value, pid):
    assert parse_pid(value) == pid


def test_parse_itemno_and_frame_link():
    assert parse_itemno("https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122") == "R100000002-I000002596122"
    assert frame_link("987190", 6) == "https://dl.ndl.go.jp/pid/987190/1/6"
    with pytest.raises(ValueError):
        frame_link("987190", 0)


# -- CQL -----------------------------------------------------------------
def test_build_cql_combines_with_and_and_quotes():
    q = build_cql(title='江戸"名所', creator="斎藤", from_year=1868, until_year=1912, access_code="ARinternet")
    assert q == 'title="江戸 名所" AND creator="斎藤" AND from="1868" AND until="1912" AND dpid=ARinternet'


def test_build_cql_requires_a_term():
    with pytest.raises(ValueError):
        build_cql(from_year=1900, access_code="ARinternet")


def test_era_range():
    assert era_range("明治") == (1868, 1912)
    assert era_range("showa_prewar") == (1926, 1945)
    with pytest.raises(ValueError):
        era_range("jurassic")


def test_sru_params_respects_500_cap():
    assert sru_params("title=\"x\"", 1, 900)["maximumRecords"] == 500
    with pytest.raises(ValueError):
        sru_params("title=\"x\"", 490, 20)


def test_parse_response_diagnostics():
    no_hit = """<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><diagnostics>
      <diagnostic xmlns="http://www.loc.gov/zing/srw/diagnostic/"><uri>info:srw/diagnostic/1/1</uri>
      <message>Record does not exist</message></diagnostic></diagnostics></searchRetrieveResponse>"""
    assert parse_response(no_hit).total == 0
    bad = no_hit.replace("Record does not exist", "illegal query syntax")
    with pytest.raises(NDLError, match="illegal query syntax"):
        parse_response(bad)
    with pytest.raises(NDLError):
        parse_response("<html>maintenance</html")


# -- availability ----------------------------------------------------------
def test_availability_normalise():
    assert av.normalise("any") is None
    assert av.normalise("個人送信") == av.TRANSMISSION
    assert av.normalise("Internet") == av.INTERNET
    with pytest.raises(ValueError):
        av.normalise("secret")
    assert av.from_access_rights("インターネット公開") == av.INTERNET
    assert av.from_access_rights("図書館・個人送信限定") == av.TRANSMISSION
    assert av.from_access_rights("国立国会図書館内限定") == av.IN_LIBRARY


def test_content_policy_only_internet():
    assert [c for c, ok in av.CONTENT_ALLOWED.items() if ok] == [av.INTERNET]


# -- romanization -----------------------------------------------------------
def test_romanize():
    assert romanize("エド キリエズシュウ") == "Edo kiriezushū"
    assert romanize("トウキョウ") == "Tōkyō"
    assert romanize("ケンイチ") == "Ken'ichi"
    assert romanize("マッチ") == "Matchi"
    assert romanize("ハッポウ") == "Happō"
    assert romanize_name("スズキ, ケンイチ, 1960-") == "Suzuki Ken'ichi"


# -- citations ---------------------------------------------------------------
def _book():
    return Record(
        itemno="R100000002-I000002596122",
        ndlsearch_url="https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122",
        title="江戸切絵図集",
        title_reading="エド キリエズシュウ",
        creators=["市古, 夏生, 1947-", "鈴木, 健一, 1960-"],
        creator_readings=["イチコ, ナツオ, 1947-", "スズキ, ケンイチ, 1960-"],
        creator_statement="市古夏生, 鈴木健一 編",
        publisher="筑摩書房",
        publisher_place="東京",
        date="1997.4",
        year="1997",
        extent="407p ; 15cm",
        series="ちくま学芸文庫. 新訂江戸名所図会 ; 別巻1",
        isbn="4-480-08337-5",
        digital_pids=["14324286"],
    )


ACCESSED = dt.date(2026, 12, 9)


def test_sist02_ja():
    c = format_citation(_book(), style="sist02", lang="ja", accessed=ACCESSED)
    assert c.startswith("市古夏生, 鈴木健一 編. 江戸切絵図集. 筑摩書房, 1997.4, 407p, (ちくま学芸文庫")
    assert "ISBN 4-480-08337-5." in c
    assert "国立国会図書館デジタルコレクション, https://dl.ndl.go.jp/pid/14324286, (参照 2026-12-09)." in c


def test_chicago_en_with_frame():
    c = format_citation(_book(), style="chicago", lang="en", frame=12, accessed=ACCESSED)
    assert c.startswith("Ichiko Natsuo and Suzuki Ken'ichi, eds. Edo kiriezushū 江戸切絵図集. Tokyo: 筑摩書房, 1997.")
    assert "Frame 12." in c
    assert c.endswith("https://dl.ndl.go.jp/pid/14324286/1/12.")


def test_chicago_ja_and_sist_en():
    ja = format_citation(_book(), style="chicago", lang="ja", accessed=ACCESSED)
    assert "『江戸切絵図集』." in ja and "東京: 筑摩書房, 1997.4." in ja
    en = format_citation(_book(), style="sist02", lang="en", accessed=ACCESSED)
    assert en.startswith("Ichiko Natsuo; Suzuki Ken'ichi, eds. Edo kiriezushū 江戸切絵図集.")


def test_citation_paper_only_links_to_ndlsearch():
    rec = _book()
    rec.digital_pids = []
    c = format_citation(rec, style="sist02", lang="ja", accessed=ACCESSED)
    assert "国立国会図書館サーチ, https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122" in c


def test_citation_old_book_shows_era_and_year():
    rec = Record(itemno="R100000039-I1", ndlsearch_url="u", title="江戸名所図会", date="嘉永５", year="1852", pid="1311050")
    c = format_citation(rec, style="sist02", lang="ja", accessed=ACCESSED)
    assert "嘉永5 (1852)" in c


def test_citation_rejects_unknown_style():
    with pytest.raises(ValueError):
        format_citation(_book(), style="apa")


# -- IIIF / Lab parsing --------------------------------------------------------
def test_manifest_ng_means_not_public():
    m = parse_manifest("14324286", '{"itemId": "info:ndljp/pid/14324286", "checkResult": "NG"}')
    assert not m.available and not m.is_public_domain


def test_clean_highlight_extracts_frame():
    s = clean_highlight("第二圖　鸚鵡と<em>ペンギン</em>と鷹 &#x2F; (0006.jp2)")
    assert s.frame == 6
    assert s.text == "第二圖　鸚鵡と【ペンギン】と鷹"


def test_window():
    text = "あ" * 100 + "ペンギン" + "い" * 100
    w = window(text, "ペンギン", width=5)
    assert w == "…あああああ【ペンギン】いいいいい…"


# -- polite client ----------------------------------------------------------------
class CountingTransport(httpx.AsyncBaseTransport):
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.calls = 0
        self.active = 0
        self.max_active = 0

    async def handle_async_request(self, request):
        self.calls += 1
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0.01)
        self.active -= 1
        status = self.statuses.pop(0) if self.statuses else 200
        return httpx.Response(status, text=f"body {request.url.params.get('q')}", request=request)


def _client(transport, **kw):
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(s)

    c = PoliteClient(min_interval=0.5, cache_dir=None, transport=transport, sleep=fake_sleep, **kw)
    return c, sleeps


def test_client_serialises_and_caches():
    t = CountingTransport([])
    c, _ = _client(t)

    async def go():
        r = await asyncio.gather(*(c.get("https://example.test/a", {"q": i % 3}) for i in range(9)))
        await c.aclose()
        return r

    results = run(go())
    assert t.max_active == 1  # never concurrent
    assert t.calls == 3  # 3 distinct URLs, rest from cache
    assert sum(r.from_cache for r in results) == 6


def test_client_retries_429_then_succeeds():
    t = CountingTransport([429, 429, 200])
    c, sleeps = _client(t, backoff_base=2.0)
    r = run(c.get("https://example.test/b"))
    assert r.status == 200 and t.calls == 3
    assert any(s >= 2.0 for s in sleeps)


def test_client_gives_clear_error_when_busy():
    t = CountingTransport([429] * 10)
    c, _ = _client(t, max_retries=2)
    with pytest.raises(NDLBusyError, match="429"):
        run(c.get("https://example.test/c"))
    assert t.calls == 3


def test_client_disk_cache(tmp_path):
    t = CountingTransport([])

    async def fake_sleep(s):
        pass

    c1 = PoliteClient(min_interval=0, cache_dir=tmp_path, transport=t, sleep=fake_sleep)
    run(c1.get("https://example.test/d", {"q": 1}))
    c2 = PoliteClient(min_interval=0, cache_dir=tmp_path, transport=t, sleep=fake_sleep)
    r = run(c2.get("https://example.test/d", {"q": 1}))
    assert r.from_cache and t.calls == 1


def test_real_network_floor_is_one_second(monkeypatch):
    monkeypatch.setenv("NDL_MCP_MIN_INTERVAL", "0.1")
    assert PoliteClient(cache_dir=None).min_interval == 1.0


def test_client_slows_down_after_429_and_recovers():
    t = CountingTransport([429, 200, 200, 200, 200, 200])
    c, sleeps = _client(t, backoff_base=1.0)
    run(c.get("https://example.test/p1"))  # 429 then 200
    assert c._penalty > 0
    sleeps.clear()
    run(c.get("https://example.test/p2"))
    assert sleeps and sleeps[0] > c.min_interval  # spacing includes the penalty
    for i in range(3, 7):
        run(c.get(f"https://example.test/p{i}"))
    assert c._penalty == 0.0
