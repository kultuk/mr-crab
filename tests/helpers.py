"""Shared test helpers: sample sales rows, a fake Steam client, and a base test case."""
import contextlib
from datetime import date
import io
import re
import tempfile
import unittest
from pathlib import Path

from mr_crab.__main__ import main

_PAD = re.compile(":[\u2007\u2002 \u2008\u2009\u200a]+")


def plain(text: str) -> str:
    """The text without the alignment spaces after each label ("Copies:   5" → "Copies: 5")."""
    return _PAD.sub(": ", text)


def row(date, units, usd, discount=0, returned=0):
    return {"date": date, "line_item_type": "Package", "primary_appid": 111, "appid": 111,
            "packageid": 222, "country_code": "US", "combined_discount_id": discount,
            "gross_units_sold": units, "gross_units_returned": returned,
            "net_units_sold": units - returned, "net_sales_usd": f"{usd:.2f}",
            "gross_returns_usd": f"{-returned * 5.5:.2f}"}  # Steam sends returns as negatives


def fake_translate(text, lang, to):
    from mr_crab.translate import TranslationError
    if lang == "klingon":
        raise TranslationError("unknown language")
    return f"[{lang}→{to}] {text}" if lang != "english" else None


class FakeClient:
    """Mimics paging: first page has data, second page returns the same max_id."""

    def __init__(self, data, store=None):
        self.data = data  # {"2026/11/20": [rows]}
        self.store = store or {}  # {packageid: live discount %}; missing = store unknown

    recent_reviews = None  # list returned by get_recent_reviews

    def get_recent_reviews(self, appid, n=100):
        return self.recent_reviews

    def get_store_discount(self, packageid):
        return self.store.get(packageid)

    def get_changed_dates(self, hw):
        return list(self.data), "42"

    def get_wishlist(self, appid, date):
        summary = {"2026-11-19": (10, 1, 2, 0), "2026-11-20": (5, 1, 0, 1)}.get(date)
        out = {"app_min_date": "2026-11-19"}
        if summary:
            out["wishlist_summary"] = dict(zip(
                ["wishlist_adds", "wishlist_deletes", "wishlist_purchases", "wishlist_gifts"], summary))
        return out

    def iter_detailed_sales(self, date):
        yield {"results": self.data.get(date, []), "max_id": 1,
               "combined_discount_info": [{"combined_discount_id": 7,
                                           "combined_discount_name": "Autumn Sale",
                                           "total_discount_percentage": 40},
                                          {"combined_discount_id": 8,  # same sale, soundtrack
                                           "combined_discount_name": "Autumn Sale",
                                           "total_discount_percentage": 50}]}
        yield {"results": [], "max_id": 1}


class FakeItch:
    """Stands in for itch.io's API: get_games() returns whatever the test sets."""

    def __init__(self, games=None, error=None, ratings=None, comments=None):
        self.games, self.error = games or [], error
        self.ratings = ratings or {}    # {game URL: (average, count)}
        self.comments = comments or {}  # {game URL: [(post id, user id, author, "YYYY-MM-DD HH:MM:SS", html)]}

    def get_games(self):
        if self.error:
            raise RuntimeError(self.error)
        return self.games

    def get_page(self, url):
        """A game page in itch.io's format: the rating's structured data, then the comments."""
        page = ""
        if url in self.ratings:
            avg, count = self.ratings[url]
            page += ('<script type="application/ld+json">{"aggregateRating":{"ratingValue":"%s",'
                     '"ratingCount":%d,"@type":"AggregateRating"}}</script>' % (avg, count))
        for pid, uid, author, when, body in self.comments.get(url, []):
            # itch.io shuffles attribute and key order between loads; the fake page does too.
            attrs = [f'data-post="{{&quot;user_id&quot;:{uid},&quot;id&quot;:{pid}}}"', 'class="community_post"']
            page += (f'<div {" ".join(attrs if pid % 2 else attrs[::-1])}>'
                     f'<div class="post_header"><span class="post_author"><a href="#">{author}</a></span>'
                     f'<span title="{when}" class="post_date"><a href="#">1 day ago</a></span></div>'
                     f'<div class="post_content"><div class="post_body user_formatted" dir="auto">{body}</div>'
                     f'<div class="post_footer"></div></div></div>')
        return page


def itch_game(id=1, title="Fake Game", purchases=0, cents=0, downloads=0, views=0, published=True, price=699):
    return {"id": id, "title": title, "published": published, "purchases_count": purchases, "min_price": price,
            "url": f"https://dev.itch.io/game-{id}", "user": {"id": 99},
            "downloads_count": downloads, "views_count": views,
            "earnings": [{"currency": "USD", "amount": cents, "amount_formatted": f"${cents / 100:.2f}"}]}


class ReportTestCase(unittest.TestCase):
    """Each test gets its own folder with a config.toml (and sales.db once it runs)."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ndiscount_end_grace_days = 1\n')

    def run_main(self, data, *args, store=None, today=None, itch=None, steam=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            main(["--config", str(self.dir / "config.toml"), *args],
                 client=FakeClient(data, store) if steam else None,
                 today=date.fromisoformat(today) if today else None,
                 translator=fake_translate, itch_client=itch)
        return plain(out.getvalue())
