# Example sessions

These were run against the live NDL services on **2026-12-09**. The raw tool outputs are in
[`recorded/`](recorded/), one JSON file per call, and the same responses drive the test suite.
The assistant's replies below are shortened illustrations of how a model uses the results.

---

## 1. Meiji-era sources on a topic (local history)

> **User:** 明治期の養蚕に関する資料で、ネットで読めるものを探して。書誌とリンクも。

`search(title="養蚕", era="meiji", availability="internet", limit=5)` →
[`search_meiji_sericulture_title.json`](recorded/search_meiji_sericulture_title.json)

```text
query: title="養蚕" AND from="1868" AND until="1912" AND dpid=ARinternet   total: 459
- 五百川館養蚕日誌        遠藤金三郎      明42.7   internet  https://dl.ndl.go.jp/pid/840360
- 奥羽実業大家養蚕秘訣問答  木村知治        明21.2   internet  https://dl.ndl.go.jp/pid/840375
- 欧洲聯合養蚕会議之顛末    Maillot; 今西直次郎 明22.2   internet  https://dl.ndl.go.jp/pid/840377
- 大村養蚕法              大村惣一郎      明30.4   internet  https://dl.ndl.go.jp/pid/840380
- 教草                    丹波修治 他     明5-9    internet  https://dl.ndl.go.jp/pid/12901093
```

> **Assistant:** 明治期の養蚕書は、インターネット公開のものだけで 459 件見つかりました。上位 5 件は次のとおりで、どれもログインなしで読めます。たとえば『五百川館養蚕日誌』（遠藤金三郎、明治42年）は https://dl.ndl.go.jp/pid/840360 で読めます。…
> （このサービスは、国立国会図書館サーチのAPIを用いています。）

Asking by subject instead, `search(subject="養蚕", era="meiji", digital_only=True)`, would find nothing:
NDL's digitised pre-war books carry no subject headings. The server notices the empty result, searches
the term in titles instead, and reports this in a `fallback` field (523 hits). See
[`search_subject_digital_fallback.json`](recorded/search_subject_digital_fallback.json).

A keyword search (`keyword="養蚕"`) also matches tables of contents. It finds 1,841 items, many of
them prefectural statistics with a sericulture chapter. See
[`search_meiji_sericulture_internet.json`](recorded/search_meiji_sericulture_internet.json).

---

## 2. A transmission-service item: links only

> **User:** 戦前の村誌を探しています。家で読めるものは？

`search(title="村誌", era="showa_prewar", availability="transmission", limit=3)` → 73 hits, for example
『青谷村誌』 (1941). Then `get_record("1682641")` →
[`get_record_transmission.json`](recorded/get_record_transmission.json):

```json
"availability": {
  "class": "transmission",
  "label_ja": "送信サービスで閲覧可能（図書館・個人向けデジタル化資料送信サービス）",
  "content_returned_by_this_server": false
},
"digital": [{ "pid": "1682641", "viewer": "https://dl.ndl.go.jp/pid/1682641",
              "doi": "https://doi.org/10.11501/1682641",
              "frame_link_template": "https://dl.ndl.go.jp/pid/1682641/1/{frame}" }]
```

If the user then asks for the text, `get_page_text("1682641", 10)` refuses, and only NDL's IIIF
availability check is sent
([`get_page_text_transmission_refused.json`](recorded/get_page_text_transmission_refused.json)):

```json
{ "refused": true, "text": null, "link": "https://dl.ndl.go.jp/pid/1682641/1/10",
  "reason": "This item is not internet-public with expired copyright (Public Domain Mark), so this server does not fetch or return its text. ..." }
```

> **Assistant:** 『青谷村誌』（小田定成編、昭和16年）は個人向けデジタル化資料送信サービスの対象なので、国立国会図書館の本登録利用者なら自宅で読めます: https://dl.ndl.go.jp/pid/1682641 。本文はこちらでは取得できません。閲覧した画像を転載することは、送信サービスの規約で禁止されています。

---

## 3. Full text of public-domain books, down to the frame

> **User:** 戦前の本で「ペンギン」が出てくるものは？どのコマか教えて。

`fulltext_search(keyword="ペンギン", limit=3)` →
[`fulltext_search_penguin.json`](recorded/fulltext_search_penguin.json) (671 books). For the top
results the server also asks which frames match:

```text
南極土産 : 片吟鳥の話 1 (多田恵一, 1912)   frame 4  https://dl.ndl.go.jp/pid/1716435/1/4
  「…南極の大陸で、はみや【ペンギン】ていつ番のお土產は片吟鳥といふ…」
へちまのかは (杉村楚人冠, 1914)           frame 22 https://dl.ndl.go.jp/pid/948851/1/22
国家の起原 : ドラコー王朝 (1926)           frame 3  https://dl.ndl.go.jp/pid/917323/1/3
```

`get_page_text("987190", 6)` returns the OCR of one frame of a public-domain drawing book, after
first checking with IIIF that the item is internet-public and PDM:
`"一\n四\n卷\n第\n鸚鵡とペンギンと鷹\n第"`.

OCR text is raw. Here 「はみや」 and 「きー(50g)」 are recognition errors, so check quotes against
the image.

---

## 4. Citations

`format_citation(identifier, style, lang, frame, accessed="2026-12-09")`:

| Style | Output |
|---|---|
| SIST 02, ja | 市古夏生, 鈴木健一 編. 江戸切絵図集. 筑摩書房, 1997.4, 407p, (ちくま学芸文庫. 新訂江戸名所図会 ; 別巻1). ISBN 4-480-08337-5. 国立国会図書館デジタルコレクション, https://dl.ndl.go.jp/pid/14324286, (参照 2026-12-09). |
| Chicago, en | Ichiko Natsuo and Suzuki Ken'ichi, eds. Edo kiriezushū 江戸切絵図集. Tokyo: 筑摩書房, 1997. National Diet Library Digital Collections. https://dl.ndl.go.jp/pid/14324286. |
| SIST 02, ja, frame 6 | 小林万吾 編. 新撰中等習画帖 第4巻. 再版, 国光印刷, 大正8 (1919). 国立国会図書館デジタルコレクション, コマ 6, https://dl.ndl.go.jp/pid/987190/1/6, (参照 2026-12-09). |
| Chicago, ja, frame 10 | 小田定成編. 『青谷村誌』. 京都府綴喜郡青谷村: 青谷村誌編輯部, 昭和16 (1941). コマ 10. https://dl.ndl.go.jp/pid/1682641/1/10 (参照 2026-12-09). |

In the English Chicago example, the publisher stays in kanji because NDL's record has no reading
for it.

---

## Other recorded calls

- [`get_record_ndlsearch_url.json`](recorded/get_record_ndlsearch_url.json): a 1997 book. Its access
  class is `in_library`, concluded by elimination: neither the internet nor the transmission check matched.
- [`list_frames_public_domain.json`](recorded/list_frames_public_domain.json): 16 frames with
  per-frame links and IIIF image URLs.
- [`list_frames_not_public.json`](recorded/list_frames_not_public.json): no frames. The output is a
  link template and an explanation.
- [`fulltext_search_in_book.json`](recorded/fulltext_search_in_book.json): search inside one book.
