"""Tests that replay real NDL responses recorded on 2026-12-09 (tests/fixtures/http)."""

import asyncio

import pytest
from fixture_transport import ReplayTransport

from ndl_mcp.http import PoliteClient
from ndl_mcp.service import NDLService


def call(method, **kwargs):
    transport = ReplayTransport()

    async def nosleep(_):
        pass

    svc = NDLService(PoliteClient(min_interval=0, cache_dir=None, transport=transport, sleep=nosleep))

    async def go():
        try:
            return await getattr(svc, method)(**kwargs)
        finally:
            await svc.client.aclose()

    return asyncio.run(go()), transport.requested


def assert_no_content_requests(requested):
    """Restricted items: no page text and no image may ever be requested."""
    for url in requested:
        assert "lab.ndl.go.jp" not in url, url
        assert "default.jpg" not in url, url


# -- search ------------------------------------------------------------------
def test_search_meiji_internet():
    out, requested = call("search", keyword="養蚕", era="meiji", availability="internet", limit=4)
    assert out["query"] == 'anywhere="養蚕" AND from="1868" AND until="1912" AND dpid=ARinternet'
    assert out["total"] > 100
    assert out["records"] and all(r["availability"] == "internet" for r in out["records"])
    assert all(r["digital"][0]["viewer"].startswith("https://dl.ndl.go.jp/pid/") for r in out["records"])
    assert out["attribution"]["ja"] == "このサービスは、国立国会図書館サーチのAPIを用いています。"
    assert len(requested) == 1


def test_search_mixed_record_classes():
    out, _ = call("search", title="江戸名所図会", limit=3)
    assert out["total"] > 500 and "note" in out  # 500-hit cap explained
    classes = {r["availability"] for r in out["records"]}
    assert classes <= {"internet", "transmission", "in_library", "not_digitised", "unresolved"}
    assert out["records"][0]["ndlsearch_url"].startswith("https://ndlsearch.ndl.go.jp/books/")


def test_search_transmission_filter():
    out, requested = call("search", title="村誌", era="showa_prewar", availability="transmission", limit=3)
    assert out["total"] > 0
    assert all(r["availability"] == "transmission" for r in out["records"])
    assert "dpid=ARsoshin" in out["query"]
    assert_no_content_requests(requested)


# -- records -----------------------------------------------------------------
def test_get_record_public_domain_pid():
    out, _ = call("get_record", identifier="1311050")
    assert out["availability"]["class"] == "internet"
    assert out["record"]["rights"] == "PDM"  # normalised from NDL's "pdm"
    d = out["digital"][0]
    assert d["pid"] == "1311050"
    assert d["iiif_manifest"] == "https://dl.ndl.go.jp/api/iiif/1311050/manifest.json"
    assert d["doi"] == "https://doi.org/10.11501/1311050"


def test_get_record_transmission():
    out, requested = call("get_record", identifier="1682641")
    assert out["availability"]["class"] == "transmission"
    assert out["availability"]["content_returned_by_this_server"] is False
    assert "iiif_manifest" not in out["digital"][0]
    assert out["digital"][0]["frame_link_template"] == "https://dl.ndl.go.jp/pid/1682641/1/{frame}"
    assert "個人向けデジタル化資料送信サービス" in out["how_to_access"]["ja"]
    assert_no_content_requests(requested)


def test_get_record_in_library_by_elimination():
    out, requested = call("get_record", identifier="https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122")
    assert out["availability"]["class"] == "in_library"
    assert out["record"]["isbn"] == "4-480-08337-5"
    assert any(d["pid"] == "14324286" for d in out["digital"])
    # record + ARinternet + ARsoshin; the slow ARkannai query is never sent
    assert len(requested) == 3 and not any("ARkannai" in u for u in requested)


# -- frames -------------------------------------------------------------------
def test_list_frames_public_domain():
    out, _ = call("list_frames", pid="987190", start=1, count=8)
    assert out["internet_public"] and out["public_domain"]
    assert out["total_frames"] >= 8 and len(out["frames"]) == 8
    f6 = out["frames"][5]
    assert f6["frame"] == 6 and f6["link"] == "https://dl.ndl.go.jp/pid/987190/1/6"
    assert f6["iiif_image"].startswith("https://dl.ndl.go.jp/api/iiif/987190/") and f6["iiif_image"].endswith("/default.jpg")
    assert out["next_start"] == 9


@pytest.mark.parametrize("pid", ["14324286", "1682641"])
def test_list_frames_not_public_gives_links_only(pid):
    out, requested = call("list_frames", pid=pid)
    assert out["internet_public"] is False
    assert "frames" not in out and "total_frames" not in out
    assert out["frame_link_template"] == f"https://dl.ndl.go.jp/pid/{pid}/1/{{frame}}"
    assert requested == [f"https://dl.ndl.go.jp/api/iiif/{pid}/manifest.json"]


# -- full text ------------------------------------------------------------------
def test_fulltext_search_books():
    out, _ = call("fulltext_search", keyword="ペンギン", limit=3)
    assert out["total"] > 0 and out["results"]
    first = out["results"][0]
    assert any("【ペンギン】" in s["text"] for s in first["snippets"])
    hit = first["matching_frames"][0]
    assert hit["frame"] >= 1 and "【ペンギン】" in hit["snippet"]
    assert hit["link"] == f"https://dl.ndl.go.jp/pid/{first['pid']}/1/{hit['frame']}"
    assert "public-domain" in out["scope"]


def test_fulltext_search_inside_book():
    out, _ = call("fulltext_search", keyword="ペンギン", pid="987190", limit=3)
    assert out["pages"][0]["frame"] == 6
    assert "【ペンギン】" in out["pages"][0]["snippet"]
    assert out["pages"][0]["link"] == "https://dl.ndl.go.jp/pid/987190/1/6"


def test_page_text_public_domain():
    out, requested = call("get_page_text", pid="987190", frame=6)
    assert out["public_domain"] is True
    assert "ペンギン" in out["text"]
    assert requested[0].endswith("/api/iiif/987190/manifest.json")  # checked before the text is fetched


@pytest.mark.parametrize("pid,frame", [("14324286", 5), ("1682641", 10)])
def test_page_text_refused_for_restricted(pid, frame):
    out, requested = call("get_page_text", pid=pid, frame=frame)
    assert out["refused"] is True and out["text"] is None
    assert out["link"] == f"https://dl.ndl.go.jp/pid/{pid}/1/{frame}"
    assert_no_content_requests(requested)
    assert len(requested) == 1  # only the IIIF availability check


# -- citations --------------------------------------------------------------------
def test_cite_sist02_ja():
    out, _ = call("cite", identifier="https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122",
                  style="sist02", lang="ja", accessed="2026-12-09")
    assert out["citation"].startswith("市古夏生, 鈴木健一 編. 江戸切絵図集. 筑摩書房, 1997.4, 407p")
    assert out["citation"].endswith("(参照 2026-12-09).")


def test_cite_chicago_en():
    out, _ = call("cite", identifier="https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122",
                  style="chicago", lang="en", accessed="2026-12-09")
    assert out["citation"].startswith("Ichiko Natsuo and Suzuki Ken'ichi, eds. Edo kiriezushū 江戸切絵図集. Tokyo:")
    assert "note" in out  # romanization caveat


def test_cite_frame_does_not_repeat_volume():
    out, _ = call("cite", identifier="987190", style="sist02", lang="ja", frame=6, accessed="2026-12-09")
    assert "第4巻 第4巻" not in out["citation"]
    assert "コマ 6, https://dl.ndl.go.jp/pid/987190/1/6" in out["citation"]


def test_cite_transmission_chicago_ja():
    out, requested = call("cite", identifier="1682641", style="chicago", lang="ja", frame=10, accessed="2026-12-09")
    assert "『青谷村誌』" in out["citation"]
    assert "https://dl.ndl.go.jp/pid/1682641/1/10" in out["citation"]
    assert_no_content_requests(requested)


# -- explain (offline) ---------------------------------------------------------------
def test_explain_availability_all():
    out = NDLService.explain_availability()
    assert set(out["classes"]) == {"internet", "transmission", "in_library", "not_digitised"}
    assert "520,000" in out["news"]


# -- subject + digital filter fallback --------------------------------------------------
def test_subject_with_digital_filter_falls_back_to_title():
    out, requested = call("search", subject="養蚕", era="meiji", digital_only=True, limit=5)
    assert out["fallback"]["original_query"] == 'subject="養蚕" AND from="1868" AND until="1912" AND dpid=ndl-dl'
    assert out["query"] == 'title="養蚕" AND from="1868" AND until="1912" AND dpid=ndl-dl'
    assert out["total"] > 100 and all("養蚕" in r["title"] for r in out["records"][:4])
    assert all(r.get("digital") for r in out["records"])
    assert "subject headings" in out["fallback"]["reason"]
    assert len(requested) == 2


def test_subject_fallback_goes_to_anywhere_when_title_is_empty():
    import httpx

    from ndl_mcp.http import PoliteClient
    from ndl_mcp.service import NDLService

    empty = """<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><diagnostics>
      <diagnostic xmlns="http://www.loc.gov/zing/srw/diagnostic/"><message>Record does not exist</message>
      </diagnostic></diagnostics></searchRetrieveResponse>"""
    some = """<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><numberOfRecords>7</numberOfRecords>
      <records/></searchRetrieveResponse>"""
    queries = []

    def handler(request):
        q = request.url.params["query"]
        queries.append(q)
        return httpx.Response(200, text=some if q.startswith("anywhere=") else empty)

    async def nosleep(_):
        pass

    svc = NDLService(PoliteClient(min_interval=0, cache_dir=None, transport=httpx.MockTransport(handler), sleep=nosleep))
    out = asyncio.run(svc.search(subject="桑園", availability="internet"))
    assert [q.split("=")[0] for q in queries] == ["subject", "title", "anywhere"]
    assert out["total"] == 7 and "only mention it" in out["fallback"]["reason"]


def test_subject_without_digital_filter_has_no_fallback():
    import httpx

    from ndl_mcp.http import PoliteClient
    from ndl_mcp.service import NDLService

    empty = """<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><numberOfRecords>0</numberOfRecords>
      <records/></searchRetrieveResponse>"""
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, text=empty)

    async def nosleep(_):
        pass

    svc = NDLService(PoliteClient(min_interval=0, cache_dir=None, transport=httpx.MockTransport(handler), sleep=nosleep))
    out = asyncio.run(svc.search(subject="桑園"))
    assert len(calls) == 1 and "fallback" not in out
