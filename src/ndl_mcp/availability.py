"""Access classes of NDL digitised material and what each one allows."""

from __future__ import annotations

INTERNET = "internet"
TRANSMISSION = "transmission"
IN_LIBRARY = "in_library"
NOT_DIGITISED = "not_digitised"
UNRESOLVED = "unresolved"

CLASSES = (INTERNET, TRANSMISSION, IN_LIBRARY)

# NDL Search access-rights codes (spec appendix 3), usable as `dpid=` in SRU.
AR_CODES = {INTERNET: "ARinternet", TRANSMISSION: "ARsoshin", IN_LIBRARY: "ARkannai"}

# Aliases accepted from users / the model.
ALIASES = {
    "internet": INTERNET,
    "public": INTERNET,
    "online": INTERNET,
    "インターネット公開": INTERNET,
    "transmission": TRANSMISSION,
    "soshin": TRANSMISSION,
    "送信": TRANSMISSION,
    "個人送信": TRANSMISSION,
    "図書館送信": TRANSMISSION,
    "in_library": IN_LIBRARY,
    "kannai": IN_LIBRARY,
    "library": IN_LIBRARY,
    "館内": IN_LIBRARY,
    "館内限定": IN_LIBRARY,
}


def normalise(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip()
    if v.lower() in {"", "any", "all"}:
        return None
    key = v.lower() if v.isascii() else v
    if key not in ALIASES:
        raise ValueError(
            f"Unknown availability '{value}'. Use one of: any, internet, transmission, in_library."
        )
    return ALIASES[key]


def from_access_rights(text: str) -> str | None:
    """Map a dcterms:accessRights string (Japanese) to a class."""
    t = text.strip()
    if "インターネット" in t:
        return INTERNET
    if "送信" in t:
        return TRANSMISSION
    if "館内" in t:
        return IN_LIBRARY
    return None


# Content policy: what this server will ever return for each class.
CONTENT_ALLOWED = {
    INTERNET: True,  # but only public-domain (PDM) items; checked again per item
    TRANSMISSION: False,
    IN_LIBRARY: False,
    NOT_DIGITISED: False,
    UNRESOLVED: False,
}

LABELS = {
    INTERNET: {"ja": "インターネット公開（ログインなしで閲覧可能）", "en": "Internet-public (anyone can view online)"},
    TRANSMISSION: {
        "ja": "送信サービスで閲覧可能（図書館・個人向けデジタル化資料送信サービス）",
        "en": "Transmission service only (registered individuals in Japan, or participating libraries)",
    },
    IN_LIBRARY: {"ja": "国立国会図書館内限定", "en": "In-library only (NDL Tokyo / Kansai / International Library of Children's Literature)"},
    NOT_DIGITISED: {"ja": "デジタル化資料なし（紙・その他）", "en": "No digitised copy in the Digital Collections"},
    UNRESOLVED: {
        "ja": "デジタル化資料あり（公開範囲は未確認。get_record で確認できます）",
        "en": "Digitised copy exists; access class not yet checked (call get_record)",
    },
}

EXPLANATIONS = {
    INTERNET: {
        "en": (
            "Anyone can view this item online at dl.ndl.go.jp without logging in. Items whose copyright has expired "
            "(Public Domain Mark, 保護期間満了) may be reused freely, commercially too, without asking NDL; NDL asks you "
            "to name it as the source. A few internet-public items are public by permission (許諾) or by an orphan-works "
            "ruling (裁定); those still need the rights holder's permission to reuse. This server returns OCR text and "
            "IIIF image links only for Public Domain items."
        ),
        "ja": (
            "国立国会図書館デジタルコレクションでログインなしに誰でも閲覧できます。著作権保護期間が満了した資料（PDM）は、"
            "営利目的を含め申請不要で自由に利用でき、出典として国立国会図書館を明示するよう求められています。"
            "インターネット公開でも「許諾」「裁定」による公開資料は、二次利用に権利者の許諾が必要です。"
            "このサーバーが OCR テキストや IIIF 画像リンクを返すのは保護期間満了（PDM）の資料だけです。"
        ),
    },
    TRANSMISSION: {
        "en": (
            "Still under copyright (or status unconfirmed) and out of commerce. You can read it (1) at home through the "
            "Individual Digitised Materials Transmission Service — you need a full NDL user registration and must live in "
            "Japan — or (2) at a public or university library that takes part in the Library Transmission Service. The "
            "service terms forbid sending or uploading what you view, screenshots included. This server only gives the "
            "link; it never fetches the pages or their text."
        ),
        "ja": (
            "著作権保護期間中などで入手困難な資料です。(1) 個人向けデジタル化資料送信サービス（日本国内居住の本登録利用者）で"
            "自宅から、または (2) 図書館向けデジタル化資料送信サービスの参加館で閲覧できます。利用規約により、閲覧した画像等を"
            "（スクリーンショットを含め）送信・アップロードすることは禁止されています。このサーバーはリンクを返すだけで、"
            "画像や本文を取得しません。"
        ),
    },
    IN_LIBRARY: {
        "en": (
            "Can only be viewed on terminals inside NDL (Tokyo Main Library, Kansai-kan, International Library of "
            "Children's Literature). Copies may be ordered within copyright limits. This server only gives the link."
        ),
        "ja": (
            "国立国会図書館の館内（東京本館・関西館・国際子ども図書館）の端末でのみ閲覧できます。著作権法の範囲内で複写を"
            "申し込めます。このサーバーはリンクを返すだけです。"
        ),
    },
    NOT_DIGITISED: {
        "en": "NDL Search has a catalogue record but no Digital Collections copy. Use the holding libraries listed on the NDL Search page.",
        "ja": "NDLサーチに書誌はありますが、デジタルコレクションの画像はありません。NDLサーチの所蔵館情報をご確認ください。",
    },
}
