"""Which voice language to use when a card is read aloud (the browser does the speaking).

The rule is simple and works without any service:
    letters used only in Kazakh (ә ғ қ ң ө ұ ү һ і)  ->  kk-KZ
    other Cyrillic letters                           ->  ru-RU
    Latin letters                                    ->  en-US
The page gets the result in data-lang; speech.js picks a matching voice and falls back
to a Russian voice when the device has no Kazakh one.
"""
import re

KAZAKH_LETTERS = "әғқңөұүһі"
_KAZAKH_RE = re.compile("[" + KAZAKH_LETTERS + KAZAKH_LETTERS.upper() + "]")
_CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")
_LATIN_RE = re.compile(r"[A-Za-z]")

KAZAKH, RUSSIAN, ENGLISH = "kk-KZ", "ru-RU", "en-US"


def detect_lang(text: str, fallback: str = ENGLISH) -> str:
    text = text or ""
    if _KAZAKH_RE.search(text):
        return KAZAKH
    cyrillic = len(_CYRILLIC_RE.findall(text))
    latin = len(_LATIN_RE.findall(text))
    if cyrillic and cyrillic >= latin:      # mostly Cyrillic: a Russian voice reads it best
        return RUSSIAN
    if latin:
        return ENGLISH
    return fallback
