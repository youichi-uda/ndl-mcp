# ndl-mcp — National Diet Library (Japan) search for AI assistants

[日本語は下にあります](#日本語)

An MCP server that lets Claude (or any MCP client) search the **National Diet Library of Japan**
(国立国会図書館): the NDL Search catalogue, the Digital Collections (dl.ndl.go.jp) and the NDL Lab
full-text index of public-domain books.

Ask, for example, *"Find Meiji-era sources on sericulture in Gunma and give me the bibliographic data
and links to the pages"*. The server returns:

- bibliographic records (title, creators, date, publisher, series, subjects, NDC, ISBN, NDL Bib ID …);
- the **access class** of each digitised copy: `internet` (anyone), `transmission`
  (個人送信 / 図書館送信 only) or `in_library` (NDL premises only);
- **permanent links**: NDL Search page, Digital Collections viewer, DOI, and links to a specific
  frame (コマ) such as `https://dl.ndl.go.jp/pid/987190/1/6`;
- for **internet-public, public-domain items only**: OCR snippets, page text and IIIF image links;
- citations in **SIST 02** or **Chicago**, in Japanese or English.

It never fetches or returns the pages or text of transmission-service or in-library items. It links to them.

## Tools

| Tool | What it does |
|---|---|
| `search` | NDL Search (SRU). Keyword, title, creator, publisher, subject, NDC, `era` (`meiji`, `taisho`, `showa_prewar` …) or years, and an `availability` filter. |
| `get_record` | Full record for an NDL Search URL / item number, a Digital Collections PID / URL / DOI, or an ISBN, with the resolved access class and links. |
| `list_frames` | Frame list with a permanent link per frame. Image URLs only for public-domain items. Non-public items get a link template only. |
| `fulltext_search` | Full-text search over NDL Lab's public-domain index, across all books or inside one book. Returns snippets, and for the top results (`locate_frames`, default 3) the matching frame numbers and links. |
| `get_page_text` | OCR text of one frame, after checking with NDL's IIIF service that the item is internet-public and Public Domain. Refuses otherwise. |
| `format_citation` | SIST 02 or Chicago, `ja` / `en`, optionally citing a frame. English uses Hepburn generated from NDL's kana reading. |
| `explain_availability` | What each access class means, who can read it, what may be reused, and what this server returns. Offline. |

## Install

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/youichi-uda/ndl-mcp.git
cd ndl-mcp
uv sync
```

Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "ndl": {
      "command": "uv",
      "args": ["--directory", "/path/to/ndl-mcp", "run", "ndl-mcp"]
    }
  }
}
```

Claude Code:

```bash
claude mcp add ndl -- uv --directory /path/to/ndl-mcp run ndl-mcp
```

### Settings (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `NDL_MCP_MIN_INTERVAL` | `1.5` | Seconds between requests. Values below 1.0 are raised to 1.0. |
| `NDL_MCP_CACHE_DIR` | OS cache dir `/ndl-mcp` | Disk cache. `off` disables it. |
| `NDL_MCP_CACHE_TTL` | `604800` (7 days) | Cache lifetime in seconds. |
| `NDL_MCP_USER_AGENT` | `ndl-mcp/<version> …` | User-Agent sent to NDL. |

## Terms of use — read this

The full findings, with sources, are in [docs/TERMS.md](docs/TERMS.md). In short:

- **Non-commercial use by individuals** (research, writing, local and family history) needs no
  application to NDL. NDL asks ongoing users to register contact details on the same form.
- **Commercial use needs your own application to NDL.** If you, or the organisation you work for,
  earn anything from what you do with this server (including ad revenue), that counts as for-profit
  use. Both the NDL Search API (for records from some providers, including the main Digital Collections
  set `ndl-dl`) and the NDL Lab API (commercial *and* continuous use) need an application:
  <https://form2.ndl.go.jp/form/pub/ndl07/api>. This project has not applied on your behalf, and the
  MIT licence of the code does not change NDL's terms for the data.
- **Attribution.** Anything you publish using these results should state that it uses the NDL Search
  API: 「このサービスは、国立国会図書館サーチのAPIを用いています。」 Every tool result that uses NDL data carries this line.
  For public-domain images or text, also name the source: 「出典：国立国会図書館デジタルコレクション」.
- **Transmission-service items** (個人向けデジタル化資料送信サービス) stay under copyright. The service
  terms forbid sending or uploading what you view, screenshots included. Read them in the NDL viewer;
  do not paste their pages into an AI chat.
- **Load.** NDL limits concurrent requests and publishes no number. This server sends one request at a
  time, at least one second apart, backs off on HTTP 429 and caches results for 7 days. Please do not
  remove those limits or use this server for bulk harvesting. NDL offers OAI-PMH and dataset downloads
  for that.

## Example sessions

See [examples/](examples/README.md) for full transcripts recorded against the live APIs on 2026-12-09.

## Limitations (honest list)

- **NDL is sometimes slow or busy.** NDL's concurrency limit is shared by all its users, so HTTP 429
  can come back even at the default spacing (two 429s in a nine-call session in our testing). On a 429
  the server retries after 5, 10, 20 and 40 s and adds up to 12 s of extra spacing to the following
  requests, which wears off after successful requests. Slow answers (over 60 s) are retried once. If NDL
  is still busy you get a clear error. Wait a minute and try again.
- **Subject headings rarely reach digitised items.** In NDL Search, subject headings come from catalogue
  records, mostly other libraries', and NDL's digitised pre-war books carry none. `subject` combined
  with `digital_only` or `availability` therefore often finds nothing: for 養蚕 in the Meiji era, 489
  subject hits, none of them digitised. When that happens, the server searches the term in titles,
  then in all fields, and says so in a `fallback` field.
- **The access class is per record, not per volume.** NDL Search gives the access class of a catalogue
  record. A multi-volume set can mix classes. `list_frames` and `get_page_text` check each PID against
  NDL's IIIF service before returning any image link or text, so this cannot leak restricted content.
  It can still mislabel a volume's link in `get_record`.
- **`search` with `availability="any"` leaves many classes `unresolved`.** Merged catalogue records do not
  carry the access field. `get_record` resolves it with up to two extra requests, internet first and
  then transmission. If neither matches, it concludes `in_library`, because NDL's in-library filter
  timed out at 60 s in testing. Filtering `search` by `availability` is cheaper.
- **At most 500 hits per query** (NDL Search limit). NDL's query language has no OR, so the server
  runs one query at a time.
- **Full text covers only the NDL Lab index**: about 280,000 public-domain books and 80,000 classical
  works. It is experimental and may change or disappear without notice. NDL's own full-text search on
  dl.ndl.go.jp, which also covers transmission items, has no public API, and this server does not
  use undocumented endpoints.
- **OCR has errors** (see example 3). Check quotes against the page image. NDL Search and the Lab
  index both treat old and new kanji forms (蠶/蚕, 國/国) as equal, so searching either form is enough.
- **Full-text snippets for whole-index searches carry no frame number.** The server looks frames up
  with one extra request per book, for the top `locate_frames` results only.
- **Frame numbers count image frames (コマ), not printed page numbers.** For non-public items the server
  cannot know the frame count.
- **The romanization in English citations is generated** from NDL's kana reading. It can be wrong for
  particles (は/へ) and for long vowels across word boundaries. Publisher names without a reading stay
  in kanji.
- **The citation formats follow SIST 02 and the Chicago bibliography style** as closely as the catalogue
  data allows. Check them against your publisher's style sheet.
- **No numeric rate limit is published.** If NDL answers 429 even after back-off, the tool returns a
  clear error. Wait a minute.
- Not affiliated with or endorsed by the National Diet Library.

## Development

```bash
uv run pytest                      # offline: unit tests + recorded fixtures
NDL_MCP_LIVE=1 uv run pytest -m live   # opt-in: a few real requests to NDL
uv run python scripts/record_fixtures.py   # re-record missing fixtures (spaced 3 s; delete files to refresh)
```

## Licence

MIT for the code. Data from NDL is subject to NDL's terms (see [docs/TERMS.md](docs/TERMS.md)).

---

<a id="日本語"></a>

# ndl-mcp — 国立国会図書館を AI アシスタントから検索する MCP サーバー

Claude などの MCP クライアントから、**国立国会図書館**の次の 3 つを検索できます。

- NDLサーチの書誌
- 国立国会図書館デジタルコレクション
- NDL ラボ「次世代デジタルライブラリー」の全文テキスト（保護期間満了資料）

たとえば「群馬の養蚕について明治期の資料を探して、書誌とページへのリンクを出して」と頼むと、次のものが返ります。

- **書誌データ**: タイトル、著者、出版年、出版者、シリーズ、件名、NDC、ISBN、NDL書誌ID など
- **デジタル化資料の公開範囲**: `internet`（インターネット公開）、`transmission`（図書館・個人送信限定）、`in_library`（国立国会図書館内限定）のいずれか
- **永続的なリンク**: NDLサーチのページ、デジタルコレクションのビューア、DOI、コマ単位のリンク（例 `https://dl.ndl.go.jp/pid/987190/1/6`）
- **OCR テキストと IIIF 画像リンク**: インターネット公開かつ保護期間満了の資料に限ります
- **引用文**: SIST 02 または Chicago 形式、日本語または英語

送信サービス資料と館内限定資料については、画像も本文も取得せず、リンクを返すだけです。

## ツール

| ツール | 内容 |
|---|---|
| `search` | NDLサーチ（SRU）で検索します。キーワード、タイトル、著者、出版者、件名、NDC、時代（`era` に `meiji` / `明治` など）または年、公開範囲を指定できます。 |
| `get_record` | 1 件の書誌の全項目、公開範囲の判定結果、各種リンクを返します。NDLサーチの URL、PID、DOI、ISBN のどれでも指定できます。 |
| `list_frames` | コマごとのリンクを一覧にします。画像 URL を返すのは保護期間満了の資料だけです。非公開の資料にはリンクのひな形だけを返します。 |
| `fulltext_search` | NDL ラボの全文テキストを検索し、該当箇所の抜粋とコマ番号を返します。全資料を対象にするか、1 冊の中だけを対象にするかを選べます。 |
| `get_page_text` | 1 コマ分の OCR テキストを返します。事前に IIIF でインターネット公開かつ保護期間満了の資料であることを確認し、それ以外は返しません。 |
| `format_citation` | SIST 02 または Chicago 形式の引用文を、日本語か英語で作ります。コマ番号も指定できます。英語版のローマ字はヨミから自動生成します。 |
| `explain_availability` | 公開範囲ごとに、誰がどこで読めるか、何を二次利用できるか、このサーバーが何を返すかを説明します。通信はしません。 |

## インストール

Python 3.10 以上と [uv](https://docs.astral.sh/uv/) が必要です。インストール手順と設定方法は英語版と同じです。

```bash
claude mcp add ndl -- uv --directory /path/to/ndl-mcp run ndl-mcp
```

## 利用条件（必ずお読みください）

出典付きの詳細は [docs/TERMS.md](docs/TERMS.md) にまとめています。

- **個人の非営利利用**（研究、執筆、郷土史、家系調査など）には、国立国会図書館への利用申請は不要です。ただし、継続して利用する場合は、同じフォームで連絡先を登録するよう求められています。
- **営利目的で使う場合は、ご自身で国立国会図書館に利用申請が必要です。** 広告収入を含め、何らかの経済的な対価を得ていれば営利目的にあたります。対象は次の 2 つです。
  - NDLサーチ API: デジタルコレクションの主データセット `ndl-dl` など、一部の提供元のデータ
  - NDL ラボ API: 営利目的かつ継続的に利用する場合

  申請フォームは <https://form2.ndl.go.jp/form/pub/ndl07/api> です。本プロジェクトは利用者に代わって申請していません。また、コードの MIT ライセンスは、データの利用条件を変えるものではありません。
- **クレジット表記**: 結果を公開する場合は、「このサービスは、国立国会図書館サーチのAPIを用いています。」と明記してください。国立国会図書館のデータを使う各ツールの結果にも、この一文を含めています。保護期間満了の画像やテキストを使う場合は、「出典：国立国会図書館デジタルコレクション」も記載してください。
- **送信サービス資料**（個人向けデジタル化資料送信サービス）は著作権保護期間中の資料です。利用規約により、閲覧した画像等をスクリーンショットを含めて送信・アップロードすることは禁止されています。ビューアで読み、AI チャットには貼り付けないでください。
- **サーバーへの負荷**: 国立国会図書館は同時リクエスト数を制限しています（具体的な数値は非公開）。このサーバーは次のように動きます。この制限は外さないでください。
  - リクエストは 1 件ずつ、1 秒以上の間隔を空けて送ります。
  - 429 が返ったら、待ってから再試行します。
  - 結果は 7 日間キャッシュします。

  大量に取得したい場合は、OAI-PMH やデータセットを使ってください。

## 制限事項

- **国立国会図書館のサーバーは混雑していることがあります。** 同時アクセスの上限は全利用者で共有されているため、既定の間隔でも 429 が返ることがあります（試験では 9 回の呼び出しで 2 回）。
  - 429 が返ったら、5・10・20・40 秒待って再試行します。
  - あわせて、後続のリクエストの間隔を最大 12 秒まで広げ、成功が続くと元の間隔に戻します。
  - 60 秒以上応答がないときは、1 回だけ再試行します。
  - それでも混雑している場合は、分かりやすいエラーを返します。少し待ってから再度お試しください。
- **件名はデジタル化資料にほとんど付いていません。** NDLサーチの件名は主に他館の書誌に由来し、戦前のデジタル化資料には付いていません。このため `subject` を `digital_only` や `availability` と組み合わせると、0 件になることがよくあります。たとえば明治期の「養蚕」は件名一致が 489 件ありますが、デジタル化資料は 1 件もありません。その場合はタイトル、次に全項目で同じ語を検索し直し、そのことを `fallback` 欄に示します。
- **公開範囲は書誌レコード単位の判定です。** 多巻ものでは、巻ごとに公開範囲が異なることがあります。画像リンクや本文を返す前には、PID ごとに IIIF で必ず確認するので、非公開の内容が漏れることはありません。ただし、`get_record` が返すリンクの公開範囲表示が、巻によっては実際と異なる場合があります。
- **`search` を公開範囲の指定なしで使うと、公開範囲が `unresolved` の資料が多くなります。** 統合された書誌には公開範囲の項目がないためです。`get_record` は最大 2 回の追加リクエストで判定します（インターネット公開、送信の順に確認し、どちらでもなければ館内限定と判断します。館内限定の絞り込み検索は試験中に 60 秒でタイムアウトしたためです）。公開範囲を指定して検索するほうが効率的です。
- **1 回の検索で取得できるのは 500 件までです**（NDLサーチの仕様）。また、検索式で OR は使えません。
- **全文検索の対象は NDL ラボの索引だけです。** 保護期間満了の図書約 28 万点と古典籍約 8 万点で、実験的なサービスのため予告なく変更・終了する可能性があります。送信資料も対象にするデジタルコレクション本体の全文検索には公開 API がありません。このサーバーは非公開のエンドポイントを使いません。
- **OCR には誤認識があります。** 引用する前に画像で確認してください。NDLサーチもラボの索引も旧字体と新字体（蠶/蚕、國/国）を同一視するので、どちらの字体で検索しても結果は同じです。
- **全体を対象にした全文検索の抜粋には、コマ番号が付きません。** 上位の資料（`locate_frames`、既定は 3 件）に限り、1 冊につき 1 回の追加リクエストで該当するコマを調べます。
- **コマ番号は画像の通し番号で、印刷されたページ番号とは異なります。** 非公開資料は総コマ数を取得できません。
- **英語の引用文のローマ字はヨミからの自動変換です。** 助詞（は、へ）や長音を誤ることがあります。出版者にヨミがない場合は漢字のまま出力します。
- 国立国会図書館とは無関係の非公式ツールです。

## ライセンス

コードは MIT ライセンスです。国立国会図書館のデータには、国立国会図書館の利用条件が適用されます。

---

More tools from abyo software (MCP servers for Blender, Godot, GIMP, InDesign and more): <https://abyo.net> ·
abyo software のほかのツール（Blender・Godot・GIMP・InDesign 向け MCP サーバーなど）: <https://abyo.net>
