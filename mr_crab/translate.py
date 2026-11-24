"""Translates review text with MyMemory (free, no key): https://mymemory.translated.net/doc/spec.php"""
from __future__ import annotations

import requests

from .notify import split_text

URL = "https://api.mymemory.translated.net/get"
MAX_CHARS = 450  # MyMemory refuses queries over 500 characters

# Steam's review language names → language codes MyMemory understands.
STEAM_LANGUAGES = {
    "english": "en", "german": "de", "french": "fr", "italian": "it", "spanish": "es",
    "latam": "es", "schinese": "zh-CN", "tchinese": "zh-TW", "japanese": "ja", "koreana": "ko",
    "russian": "ru", "brazilian": "pt-BR", "portuguese": "pt-PT", "polish": "pl", "turkish": "tr",
    "ukrainian": "uk", "czech": "cs", "dutch": "nl", "swedish": "sv", "danish": "da",
    "norwegian": "no", "finnish": "fi", "hungarian": "hu", "romanian": "ro", "greek": "el",
    "thai": "th", "vietnamese": "vi", "bulgarian": "bg", "arabic": "ar", "indonesian": "id",
}


class TranslationError(Exception):
    """The text needed translating but it couldn't be done."""


def translate(text: str, steam_language: str, target: str = "en",
              session: requests.Session | None = None) -> str | None:
    """`text` translated into `target`, or None if it's already in that language.

    Raises TranslationError if it needs translating but that failed (unknown
    language, MyMemory unreachable, or over its daily limit).
    """
    source = STEAM_LANGUAGES.get(steam_language.lower())
    if (source or "").split("-")[0] == target.split("-")[0] or not text.strip():
        return None
    if not source:
        raise TranslationError(f"unknown language {steam_language!r}")
    session = session or requests.Session()
    out = []
    try:
        for part in split_text(text.strip(), MAX_CHARS):
            r = session.get(URL, params={"q": part, "langpair": f"{source}|{target}"}, timeout=30)
            r.raise_for_status()
            d = r.json()
            if str(d.get("responseStatus")) != "200" or d.get("quotaFinished"):
                raise TranslationError(d.get("responseDetails") or "refused")
            out.append(d["responseData"]["translatedText"])
    except (requests.RequestException, ValueError, KeyError) as e:
        raise TranslationError(str(e)) from e
    return " ".join(out)  # parts were split at spaces or line breaks
