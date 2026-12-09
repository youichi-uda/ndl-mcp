# NDL terms and API findings (read 2026-12-09)

This file records what the National Diet Library (NDL) of Japan says about automated
and commercial use of its APIs, as read on **2026-12-09**. Quotes are short excerpts
from the official pages; follow the links for the full text. This is a reading of the
terms, not legal advice. Re-check the sources before any release.

## 1. NDL Search API (国立国会図書館サーチ)

Sources:
- API overview and conditions: <https://ndlsearch.ndl.go.jp/help/api> (section "17. APIのご利用について")
- Specifications (第1.5版, 2026-09-25): <https://ndlsearch.ndl.go.jp/help/api/specifications>,
  PDF <https://ndlsearch.ndl.go.jp/file/help/api/specifications/ndlsearch_api_20260925.pdf>
- Data providers and their reuse conditions: <https://ndlsearch.ndl.go.jp/help/api/provider>
- Site policy: <https://ndlsearch.ndl.go.jp/help/sitepolicy>
- NDL bibliographic data reuse guide: <https://www.ndl.go.jp/data/data_service/quickguide>

### Endpoints (spec table 2-1)

| API | Endpoint | Output |
|---|---|---|
| OpenSearch | `https://ndlsearch.ndl.go.jp/api/opensearch` | RSS 2.0 extended with DC-NDL |
| SRU | `https://ndlsearch.ndl.go.jp/api/sru` | XML (dc / dcndl / dcndl_v3) |
| OpenURL | `https://ndlsearch.ndl.go.jp/api/openurl` | HTML page (not useful for a tool) |
| OAI-PMH | `https://ndlsearch.ndl.go.jp/api/oaipmh` | XML, harvest |

- No API key and no technical registration. The endpoints are open.
- At most 500 records per request (`cnt` / `maximumRecords`), and records past the 500th
  cannot be reached by paging ("一度に取得できる最大件数は 500 件").
- Only data whose providers agreed is exposed ("許諾が得られたもののみをAPIで提供").

### What an automated client may and may not do

| Point | Finding | Source |
|---|---|---|
| Registration / key | None needed technically. | help/api |
| Application (利用申請) | **Required for for-profit use** ("営利目的でのご利用にあたるため、利用申請が必要です"), unless the data provider has pre-licensed its data for any purpose (CC BY / CC0, "あらかじめ利用目的を問わず利用を許諾しているデータ"). | help/api |
| What counts as for-profit | Any economic return counts, even at a loss; the example given is site ad revenue ("何らかの経済的な対価を受け取っている場合は営利目的にあたり"). Uses by for-profit companies and organisations count as for-profit. | help/api |
| Non-profit individuals | No application ("利用申請は不要です"), but ongoing users are asked to register contact details through the same form. | help/api |
| Application form | <https://form2.ndl.go.jp/form/pub/ndl07/api>. The application may be shared with a non-NDL data provider, which may refuse. | help/api |
| Rate limit | Concurrent requests are limited ("同時リクエスト数には制限を設けています"). NDL publishes no number ("具体的な数値の目安をお示しすることができません"). Sustained heavy access from one host may be blocked. Avoid parallel access. | help/api |
| Attribution | Sites and apps must state that they use the NDL Search API ("NDLサーチのAPIを用いていることを明記"). CC BY providers also need their own credit plus a licence link. | help/api |
| AI / LLM use | None of the pages read mention generative AI, LLMs or machine learning. | (absence) |

### Licence of the metadata differs by data provider (`dpid`)

From <https://ndlsearch.ndl.go.jp/help/api/provider> (columns: search API / harvest / 非営利 / 営利):

- **CC BY for both non-commercial and commercial use, no application:** NDL's own catalogue sets
  `iss-ndl-opac`, `iss-ndl-opac-national`, `iss-ndl-opac-inprocess`, `ndl-boj`,
  `zassaku`, `zassaku-online`, `ndl-dl-online`, `ndl-dl-open`, `ndl-dl-daisy`.
  NDL's bibliographic data may be used "営利・非営利の目的を問わず、どなたでも無償で" with a source
  note such as "出典：国立国会図書館書誌データ（○年○月○日に取得）" (quickguide).
- **Commercial use needs an application (△):** `ndl-dl` (the main Digital Collections record set)
  and `ndl-dl-doi`, and many partner providers (e.g. `jpro`, `waseda`, `tsukuba`, `irdb`).
- **Partner providers under CC BY / CC0:** e.g. `aozora`, `warp`, many prefectural libraries, `adeac`.
- `jstage` abstracts may not be used at all ("一律で利用不可").
- Content (images, full text) is separate from metadata; each provider's own terms apply.

An unfiltered search mixes providers. A tool that must stay inside the no-application zone
for commercial use has to restrict `dpid` to CC BY / CC0 providers, or the seller must apply.

## 2. NDL Digital Collections (国立国会図書館デジタルコレクション), IIIF, full text

Sources:
- IIIF help: <https://dl.ndl.go.jp/ja/help_iiif> (older detailed spec: <https://dl.ndl.go.jp/static/files/IIIF_interface_Jp.pdf>)
- Digital Collections help, FAQ and site policy: <https://dl.ndl.go.jp/ja/help>, <https://dl.ndl.go.jp/ja/FAQ>, <https://dl.ndl.go.jp/ja/sitepolicy>
- Reuse of NDL materials: <https://www.ndl.go.jp/jp/use/reproduction/index.html>
- NDL website terms (PDL1.0): <https://www.ndl.go.jp/sitepolicy/terms>
- NDL Lab Next-Generation Digital Library (次世代デジタルライブラリー) API:
  <https://lab.ndl.go.jp/service/tsugidigi/apiinfo/>, <https://lab.ndl.go.jp/service/tsugidigi/>
- Bibliographic open dataset: <https://www.ndl.go.jp/jp/dlib/standards/opendataset/index.html>
- Individual transmission service terms (2023-01-18):
  <https://www.ndl.go.jp/file/use/digital_transmission/individuals_index/individuals_tos.pdf>

### APIs

| What | Status | Notes |
|---|---|---|
| Search of Digital Collections | No API of its own. The FAQ (5-10) says to use the NDL Search API ("国立国会図書館サーチのAPIをご利用ください"). | Use `dpid=ndl-dl` / `ndl-dl-open`, or access-rights sets such as `ARinternet` (spec appendix 3). |
| IIIF Presentation / Image API 2.1.1 | Documented. Manifest: `https://dl.ndl.go.jp/api/iiif/{PID}/manifest.json`. | Only for items that are internet-public with expired copyright ("インターネット公開（保護期間満了）"). Images capped at 5000 px. A non-public PID returns `{"checkResult":"NG"}`. |
| Full-text search on dl.ndl.go.jp | Website feature only, no documented API. | Internal JSON endpoints exist but are undocumented; not used. |
| NDL Lab Next-Generation Digital Library API | Documented, **experimental** ("実験的な検索サービスです"). `https://lab.ndl.go.jp/dl/api/book/search`, `page/search`, `book/fulltext-json/{PID}`. | Covers only public-domain material (about 280,000 books and 80,000 classical works). May change or disappear without notice. |

### Permanent links

- Item: `https://dl.ndl.go.jp/pid/{PID}` (also `https://dl.ndl.go.jp/info:ndljp/pid/{PID}`).
- Frame: `https://dl.ndl.go.jp/pid/{PID}/1/{frame}`. The viewer's "この資料のURL" field uses this form.
- DOI `10.11501/{PID}` via `https://doi.org/`; the help (4-3) recommends DOI links to avoid link rot.

### Reuse terms

| Point | Finding | Source |
|---|---|---|
| Public-domain items (保護期間満了) | Free use, no application ("ご自由にご利用いただけます。当館への申請は不要です"). Commercial use is not restricted. Status must be checked per image, not just per title. | reproduction page |
| Other internet-public items (許諾 / 裁定) and transmission items | Need the rights holder's permission. | reproduction page |
| Attribution for content | Requested, not required: name the NDL website as source. Say so if you edited the data. | reproduction page, NDL Lab |
| NDL Lab API | Free without application **except use that is both commercial and continuous** ("営利目的かつ継続的な利用を除き、申請不要で自由にご利用になれます"). Data is under the Public Domain Mark. | NDL Lab apiinfo |
| Rate limits | No numbers published anywhere. The 5000 px cap exists to avoid server load. | help_iiif |
| AI / LLM use | Not mentioned on any page read. | (absence) |

### Access classes

- Website labels: "ログインなしで閲覧可能" (internet), "送信サービスで閲覧可能" (transmission), "国立国会図書館内限定" (in-library) (help 2-1).
- NDL Search access-rights codes: `ARinternet`, `ARsoshin` (library + individual transmission), `ARkannai`, `ARrekion` (spec appendix 3).
- IIIF manifest metadata "Access Restrictions" = `PDM` marks public-domain items.
- Individual transmission service terms forbid users from sending or uploading what they view, screenshots included ("スクリーンショット等により取得したものを含む"), and allow NDL to bar acts it finds inappropriate. **A tool must never fetch or return transmission or in-library content. It may only link to it.**

### Expansion news

- 2026-12-04: about 520,000 items moved from in-library only to library and individual transmission
  (books about 484,000, magazines about 36,000, rare books and dissertations about 2,000 each).
  About 2.78 million items can now be transmitted ("送信対象資料は約278万点となりました").
  Some of the newly added items are not yet full-text searchable.
  <https://www.ndl.go.jp/news/fy2026/261204_01>, <https://current.ndl.go.jp/car/288162>
- 2025-06-04: about 280,000 items, about 2.32 million in total. <https://current.ndl.go.jp/car/253731>

## 3. Conclusion for this project

1. **Automated use is allowed.** No key is needed, and nothing forbids an API client. The client must avoid
   parallel requests (no numeric limit is published) and must credit the NDL Search API.
2. **Commercial use needs an application** (利用申請) in two places:
   - NDL Search API: any for-profit use of records from △ providers. This includes `ndl-dl`, the main
     Digital Collections record set. A business selling the tool, or earning any revenue from it, counts
     as for-profit.
   - NDL Lab full-text API: commercial **and** continuous use.
   Records from CC BY providers (`iss-ndl-opac`, `ndl-dl-open`, `zassaku` and others) need no application,
   even for commercial use. Public-domain images and text need no application.
3. **Non-commercial use by an individual who earns nothing from it needs no application.** NDL still asks
   ongoing users to register contact details on the same form.
4. Open question that only NDL can answer through the form: whether selling a locally run client counts as
   for-profit use, when each end user's machine makes the calls. NDL's revenue test suggests it does.

## 4. Decision (2026-12-09)

Point 2 stopped development until the owner decided. The decision is to release this as **free,
open-source software (MIT)**. Each user runs it locally for their own non-commercial use. The README
tells commercial users to apply to NDL themselves and gives the form URL. No application has been
filed from here.

Consequences built into the code:

- one request at a time, at least 1 s apart (1.5 s by default), back-off on HTTP 429, 7-day cache;
- the NDL Search API credit line in every result that uses NDL data;
- OCR text and IIIF image URLs only for internet-public items marked Public Domain (checked per PID
  against the IIIF manifest). Transmission-service and in-library items get links only;
- no undocumented endpoints (dl.ndl.go.jp internal JSON, NDL Lab paths disallowed by robots.txt).
