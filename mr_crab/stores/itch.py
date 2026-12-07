"""itch.io: running totals per game from the server-side API.

Docs: https://itch.io/docs/api/serverside. The API only gives all-time totals
(no per-day data), so changes are worked out from totals saved on each run.
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, replace
from datetime import datetime

import requests

from ..report.totals import Measure, StoreItem

API = "https://api.itch.io"
USER_AGENT = "mr-crab (+https://github.com/kultuk/mr-crab)"

MEASURES = [
    Measure("purchases", "Purchases", "{:,} purchases", icon="🛍️"),
    Measure("earnings", "Earnings", "${:,} in earnings", money=True, icon="💵"),
    Measure("downloads", "Downloads", "{:,} downloads", icon="⬇️"),
    Measure("views", "Views", "{:,} views", quiet=True, icon="👀"),  # views alone only show at a milestone
    Measure("ratings", "Ratings", None, line=False),  # shown as "⭐ Rating: 4.8 (6 ratings, +2)"
]

_LD_JSON = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


def page_rating(html: str) -> tuple[float, int] | None:
    """(average, count) from a game page's structured data, or None if it has no ratings.

    Read as JSON: itch.io doesn't keep the fields in the same order.
    """
    for block in _LD_JSON.findall(html):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for d in data if isinstance(data, list) else [data]:
            r = d.get("aggregateRating") if isinstance(d, dict) else None
            if r and r.get("ratingCount"):
                return float(r["ratingValue"]), int(r["ratingCount"])
    return None


class ItchClient:
    def __init__(self, api_key: str, session: requests.Session | None = None, timeout: int = 30):
        self.api_key = api_key
        self.session = session or requests.Session()
        self.timeout = timeout

    def get_games(self) -> list[dict]:
        """Your games (uploaded, or with edit access), with their running totals."""
        r = self.session.get(f"{API}/profile/games", timeout=self.timeout,
                             headers={"Authorization": f"Bearer {self.api_key}"})
        if r.status_code in (401, 403):
            raise RuntimeError(f"{r.status_code} from itch.io: check [itch] api_key in config.toml.")
        r.raise_for_status()
        data = r.json()
        if data.get("errors"):
            raise RuntimeError(f"itch.io: {'; '.join(map(str, data['errors']))}")
        return list(data.get("games") or [])

    def get_page(self, url: str) -> str | None:
        """A game's public page (for its rating and comments; not part of itch.io's API).

        None if it can't be read: that run just has no rating or comments for the game.
        """
        try:
            r = self.session.get(url, timeout=self.timeout, headers={"User-Agent": USER_AGENT})
            r.raise_for_status()
            r.encoding = "utf-8"  # itch.io pages are UTF-8 but don't always say so
            return r.text
        except requests.RequestException:
            return None


def usd_earnings(game: dict) -> float:
    """Earnings in US dollars (itch.io gives cents, per currency; other currencies are left out)."""
    return sum(int(e.get("amount") or 0) for e in game.get("earnings") or []
               if str(e.get("currency", "USD")).upper() == "USD") / 100


def is_paid(game: dict) -> bool:
    """A game with a minimum price (itch.io gives it in cents; 0 = free or pay-what-you-want)."""
    return int(game.get("min_price") or 0) > 0


@dataclass
class Comment:
    id: int
    user_id: int
    author: str
    posted: datetime  # as shown on the page (UTC)
    text: str

    @property
    def url(self) -> str:
        return f"https://itch.io/post/{self.id}"


# itch.io shuffles attribute order between page loads, so match data-post anywhere in the tag.
_POST = re.compile(r'<div\b[^>]*?\bdata-post="([^"]+)"[^>]*>')


def _post_text(body: str) -> str:
    body = re.sub(r"<br\s*/?>|</p>\s*<p[^>]*>", "\n", body)
    return html.unescape(re.sub(r"<[^>]+>", "", body)).replace("\xa0", " ").strip()


def page_comments(page: str) -> list[Comment]:
    """The comments shown on a game's page (the most recent ones), replies included."""
    out = []
    starts = [m.start() for m in _POST.finditer(page)] + [len(page)]
    for start, end in zip(starts, starts[1:]):
        chunk = page[start:end]
        try:
            meta = json.loads(html.unescape(_POST.match(chunk).group(1)))  # key order varies too
            author = re.search(r'class="post_author"[^>]*>\s*<a[^>]*>(.*?)</a>', chunk, re.S)
            date_tag = re.search(r'<span[^>]*class="post_date"[^>]*>', chunk)
            posted = re.search(r'title="([^"]+)"', date_tag.group(0)) if date_tag else None
            body = re.search(r'class="post_body[^"]*"[^>]*>(.*?)</div>', chunk, re.S)
            out.append(Comment(int(meta["id"]), int(meta.get("user_id") or 0),
                               html.unescape(author.group(1)).strip() if author else "Someone",
                               datetime.strptime(posted.group(1), "%Y-%m-%d %H:%M:%S"),
                               _post_text(body.group(1)) if body else ""))
        except (AttributeError, KeyError, ValueError, TypeError):
            continue  # a post the page shows differently: skip it rather than guess
    return out


def store_items(client, game_ids: list[int] = (), icon: str = "🕹️",
                quiet_free_downloads: bool = True, free_games: bool = True) -> list[StoreItem]:
    """Your published games (or just `game_ids`) as StoreItems, named "<title> on itch.io".

    Views only show at a milestone. On free games downloads do too, unless
    `quiet_free_downloads` is off; on paid games every download shows.
    `free_games=False` leaves free games out altogether.
    """
    items = []
    for g in client.get_games():
        if game_ids and int(g.get("id", 0)) not in game_ids:
            continue
        if not game_ids and not g.get("published"):
            continue
        if not free_games and not is_paid(g):
            continue
        values = {"purchases": int(g.get("purchases_count") or 0), "earnings": usd_earnings(g),
                  "downloads": int(g.get("downloads_count") or 0), "views": int(g.get("views_count") or 0)}
        page = client.get_page(g["url"]) if g.get("url") else None
        rating = page_rating(page) if page else None
        if rating:
            values["rating"], values["ratings"] = rating
        own = int((g.get("user") or {}).get("id") or 0)  # your own replies aren't news
        comments = [c for c in page_comments(page) if c.user_id != own] if page else []
        items.append(StoreItem(
            "itch", str(g["id"]), f"{g.get('title') or 'Game ' + str(g['id'])} on itch.io", icon, values,
            [replace(m, quiet=True) if m.key == "downloads" and quiet_free_downloads and not is_paid(g) else m
             for m in MEASURES], comments, g.get("url") or ""))
    return items
