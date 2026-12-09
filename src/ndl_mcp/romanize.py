"""Katakana -> modified Hepburn, for NDL kana readings (titleTranscription etc.).

The result is a best-effort aid for English citations. NDL readings use ウ for
long vowels and do not mark particles, so output such as "ha" for the topic
particle は, or a long vowel across a word boundary, may need hand correction.
"""

from __future__ import annotations

import re
import unicodedata

_BASE = {
    "ア": "a", "イ": "i", "ウ": "u", "エ": "e", "オ": "o",
    "カ": "ka", "キ": "ki", "ク": "ku", "ケ": "ke", "コ": "ko",
    "サ": "sa", "シ": "shi", "ス": "su", "セ": "se", "ソ": "so",
    "タ": "ta", "チ": "chi", "ツ": "tsu", "テ": "te", "ト": "to",
    "ナ": "na", "ニ": "ni", "ヌ": "nu", "ネ": "ne", "ノ": "no",
    "ハ": "ha", "ヒ": "hi", "フ": "fu", "ヘ": "he", "ホ": "ho",
    "マ": "ma", "ミ": "mi", "ム": "mu", "メ": "me", "モ": "mo",
    "ヤ": "ya", "ユ": "yu", "ヨ": "yo",
    "ラ": "ra", "リ": "ri", "ル": "ru", "レ": "re", "ロ": "ro",
    "ワ": "wa", "ヰ": "i", "ヱ": "e", "ヲ": "o", "ン": "n",
    "ガ": "ga", "ギ": "gi", "グ": "gu", "ゲ": "ge", "ゴ": "go",
    "ザ": "za", "ジ": "ji", "ズ": "zu", "ゼ": "ze", "ゾ": "zo",
    "ダ": "da", "ヂ": "ji", "ヅ": "zu", "デ": "de", "ド": "do",
    "バ": "ba", "ビ": "bi", "ブ": "bu", "ベ": "be", "ボ": "bo",
    "パ": "pa", "ピ": "pi", "プ": "pu", "ペ": "pe", "ポ": "po",
    "ヴ": "vu",
    "ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o",
}
_DIGRAPH = {
    "キャ": "kya", "キュ": "kyu", "キョ": "kyo", "シャ": "sha", "シュ": "shu", "ショ": "sho",
    "チャ": "cha", "チュ": "chu", "チョ": "cho", "ニャ": "nya", "ニュ": "nyu", "ニョ": "nyo",
    "ヒャ": "hya", "ヒュ": "hyu", "ヒョ": "hyo", "ミャ": "mya", "ミュ": "myu", "ミョ": "myo",
    "リャ": "rya", "リュ": "ryu", "リョ": "ryo", "ギャ": "gya", "ギュ": "gyu", "ギョ": "gyo",
    "ジャ": "ja", "ジュ": "ju", "ジョ": "jo", "ヂャ": "ja", "ヂュ": "ju", "ヂョ": "jo",
    "ビャ": "bya", "ビュ": "byu", "ビョ": "byo", "ピャ": "pya", "ピュ": "pyu", "ピョ": "pyo",
    "ファ": "fa", "フィ": "fi", "フェ": "fe", "フォ": "fo", "ティ": "ti", "ディ": "di",
    "シェ": "she", "ジェ": "je", "チェ": "che", "ウィ": "wi", "ウェ": "we", "ウォ": "wo",
}
_MACRON = {"a": "ā", "i": "ī", "u": "ū", "e": "ē", "o": "ō"}


def _hira_to_kata(text: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in text)


def romanize_word(word: str) -> str:
    w = _hira_to_kata(word)
    out: list[str] = []
    i = 0
    double_next = False
    while i < len(w):
        two = w[i : i + 2]
        if two in _DIGRAPH:
            syl = _DIGRAPH[two]
            i += 2
        elif w[i] == "ッ":
            double_next = True
            i += 1
            continue
        elif w[i] == "ー":
            if out and out[-1] and out[-1][-1] in _MACRON:
                out[-1] = out[-1][:-1] + _MACRON[out[-1][-1]]
            i += 1
            continue
        elif w[i] in _BASE:
            syl = _BASE[w[i]]
            i += 1
        else:
            syl = w[i]
            i += 1
        if double_next and syl and syl[0].isalpha():
            syl = ("t" + syl) if syl.startswith("ch") else (syl[0] + syl)
        double_next = False
        if out and out[-1].endswith("n") and out[-1] == "n" and syl and syl[0] in "aiueoy":
            out[-1] = "n'"
        out.append(syl)
    text = "".join(out)
    # long vowels as NDL writes them (ou, oo, uu) -> macrons
    text = re.sub(r"o[ou](?!')", "ō", text)
    text = re.sub(r"uu", "ū", text)
    return text


def romanize(reading: str, *, capitalize: str = "first") -> str:
    """Romanize a space-separated NDL reading. capitalize: 'first', 'all' or 'none'."""
    reading = unicodedata.normalize("NFKC", reading)
    words = [w for w in re.split(r"\s+", reading.strip()) if w]
    out = []
    for n, w in enumerate(words):
        r = romanize_word(w)
        if capitalize == "all" or (capitalize == "first" and n == 0):
            r = r[:1].upper() + r[1:]
        out.append(r)
    return " ".join(out)


def romanize_name(reading: str) -> str:
    """'イチコ, ナツオ, 1947-' -> 'Ichiko Natsuo' (Japanese order, no comma)."""
    parts = [p.strip() for p in unicodedata.normalize("NFKC", reading).split(",")]
    names = [p for p in parts if p and not re.match(r"^[\d\-\s?]+$", p)]
    return " ".join(romanize(p, capitalize="all") for p in names)
