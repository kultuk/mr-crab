"""New review messages."""
from __future__ import annotations

from datetime import datetime

from .formatting import _dmy, label, number
from .data import PACIFIC


def review_url(rv: dict, appid: int) -> str | None:
    """The review's page on Steam (where you can reply to it), if the author is known."""
    steamid = (rv.get("author") or {}).get("steamid")
    return f"https://steamcommunity.com/profiles/{steamid}/recommended/{appid}/" if steamid else None


def format_review(rv: dict, product: str, icon: str, translation: str | None = None,
                  failed: bool = False) -> str:
    """A new user review, in full, as its own message.

    failed=True: the translation failed, so this is only the header with
    "Couldn't translate"; the review text goes in a message of its own.
    """
    mins = int((rv.get("author") or {}).get("playtime_at_review") or 0)
    played = f"{mins} min" if mins < 60 else f"{number(mins / 60)} h"
    when = datetime.fromtimestamp(int(rv.get("timestamp_created", 0)), PACIFIC).date()
    verdict = "👍" if rv.get("voted_up") else "👎"
    extra = [played + " played", str(rv.get("language", "")).capitalize()]
    if rv.get("received_for_free"):
        extra.append("free copy")
    header = (f"⭐ New review\n\n{label(icon, product)}\n"
              f"{verdict} · {_dmy(when)}\n"
              f"{' · '.join(x for x in extra if x)}")
    if failed:
        return header + "\n\n🌐 Couldn't translate"
    return (header + "\n\n"
            f"{str(rv.get('review', '')).strip()}"
            + (f"\n\n🌐 Translation:\n{translation.strip()}" if translation else ""))
