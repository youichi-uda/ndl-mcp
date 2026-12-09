"""Re-record the HTTP fixtures used by the test suite.

Sends a few dozen requests to NDL, one at a time with 3 s spacing. Run rarely:

    uv run python scripts/record_fixtures.py

It also writes the tool outputs to examples/recorded/*.json for the README.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "src"))

from fixture_transport import RecordingTransport  # noqa: E402

from ndl_mcp.http import PoliteClient  # noqa: E402
from ndl_mcp.service import NDLService  # noqa: E402

OUT = ROOT / "examples" / "recorded"

SCENARIOS = [
    ("search_meiji_sericulture_internet", "search", dict(keyword="養蚕", era="meiji", availability="internet", limit=4)),
    ("search_meiji_sericulture_title", "search", dict(title="養蚕", era="meiji", availability="internet", limit=5)),
    ("search_subject_digital_fallback", "search", dict(subject="養蚕", era="meiji", digital_only=True, limit=5)),
    ("search_edo_meisho_zue", "search", dict(title="江戸名所図会", limit=3)),
    ("search_village_history_transmission", "search", dict(title="村誌", era="showa_prewar", availability="transmission", limit=3)),
    ("get_record_pid_public_domain", "get_record", dict(identifier="1311050")),
    ("get_record_ndlsearch_url", "get_record", dict(identifier="https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122")),
    ("get_record_transmission", "get_record", dict(identifier="1682641")),
    ("list_frames_transmission", "list_frames", dict(pid="1682641")),
    ("get_page_text_transmission_refused", "get_page_text", dict(pid="1682641", frame=10)),
    ("cite_transmission_chicago_ja", "cite", dict(identifier="1682641", style="chicago", lang="ja", frame=10, accessed="2026-12-09")),
    ("list_frames_public_domain", "list_frames", dict(pid="987190", start=1, count=8)),
    ("list_frames_not_public", "list_frames", dict(pid="14324286")),
    ("fulltext_search_penguin", "fulltext_search", dict(keyword="ペンギン", limit=3)),
    ("fulltext_search_in_book", "fulltext_search", dict(keyword="ペンギン", pid="987190", limit=3)),
    ("get_page_text_public_domain", "get_page_text", dict(pid="987190", frame=6)),
    ("get_page_text_refused", "get_page_text", dict(pid="14324286", frame=5)),
    ("cite_sist02_ja", "cite", dict(identifier="https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122", style="sist02", lang="ja", accessed="2026-12-09")),
    ("cite_chicago_en", "cite", dict(identifier="https://ndlsearch.ndl.go.jp/books/R100000002-I000002596122", style="chicago", lang="en", accessed="2026-12-09")),
    ("cite_pid_frame_sist02_ja", "cite", dict(identifier="987190", style="sist02", lang="ja", frame=6, accessed="2026-12-09")),
]


async def main(only: set[str]) -> None:
    client = PoliteClient(min_interval=3.0, cache_dir=None, transport=RecordingTransport())
    svc = NDLService(client)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, method, kwargs in SCENARIOS:
        if only and name not in only:
            continue
        print("->", name, flush=True)
        try:
            result = await getattr(svc, method)(**kwargs)
        except Exception as e:  # keep going, report at the end
            result = {"error": f"{type(e).__name__}: {e}"}
            print("   ERROR", e, flush=True)
        (OUT / f"{name}.json").write_text(
            json.dumps({"tool": method, "arguments": kwargs, "result": result}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    await client.aclose()
    print("requests sent:", client.request_count)


if __name__ == "__main__":
    asyncio.run(main(set(sys.argv[1:])))
