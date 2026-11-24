"""Pulls changed dates from Steam into the local database."""
from __future__ import annotations

import re
import sys
from datetime import date, datetime, timedelta, timezone

from . import db


def normalize_date(s: str) -> str:
    d = re.sub(r"\D", "", s)
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}"


def _discount_names(page: dict) -> dict[int, tuple[str, int]]:
    descriptions = {int(d.get("discountid", 0)): d.get("discount_description", "")
                    for d in page.get("discount_info") or []}
    out = {}
    for c in page.get("combined_discount_info") or []:
        cid = int(c.get("combined_discount_id", 0))
        name = c.get("combined_discount_name") or " + ".join(
            descriptions.get(int(i), "") for i in c.get("discount_ids", []) if descriptions.get(int(i))
        ) or f"Discount #{cid}"
        out[cid] = (name, int(c.get("total_discount_percentage", 0) or 0))
    return out


def sync(conn, client, log=lambda m: print(m, file=sys.stderr)) -> list[str]:
    """Syncs every date Steam reports as changed. Returns the synced dates."""
    hw = db.get_state(conn, "highwatermark", "0")
    dates, new_hw = client.get_changed_dates(hw)
    log(f"Steam reports {len(dates)} changed date(s).")

    synced = []
    for raw_date in dates:
        rows: list[dict] = []
        discounts: dict[int, tuple[str, int]] = {}
        for page in client.iter_detailed_sales(raw_date):  # pass Steam's date string unchanged
            rows.extend(page.get("results") or [])
            discounts.update(_discount_names(page))
            db.save_names(conn, page)
        date = normalize_date(raw_date)
        with conn:
            db.replace_date(conn, date, rows)
            db.upsert_discounts(conn, discounts)
        synced.append(date)
        log(f"  {date}: {len(rows)} rows")

    # Only advance the watermark once every date has been stored.
    with conn:
        db.set_state(conn, "highwatermark", new_hw)
    return synced


def sync_wishlist(conn, client, appid: int, log=lambda m: print(m, file=sys.stderr)) -> int:
    """Stores per-day wishlist actions up to today (GMT). Returns the number of days fetched.

    The first run backfills from the app's first day of data. After that, the
    last stored day is re-fetched (it may have been partial) along with any newer days.
    """
    today = datetime.now(timezone.utc).date()
    last = conn.execute("SELECT MAX(date) FROM wishlist WHERE appid = ?", (appid,)).fetchone()[0]
    if last:
        start = date.fromisoformat(last)
    else:
        first = client.get_wishlist(appid, today.isoformat()).get("app_min_date")
        start = date.fromisoformat(first) if first else today
        log(f"Wishlists: downloading history from {start} (first run only).")

    n = 0
    d = start
    while d <= today:
        s = client.get_wishlist(appid, d.isoformat()).get("wishlist_summary") or {}
        with conn:
            conn.execute(
                "INSERT OR REPLACE INTO wishlist(appid, date, adds, deletes, purchases, gifts) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                (appid, d.isoformat(), int(s.get("wishlist_adds", 0)), int(s.get("wishlist_deletes", 0)),
                 int(s.get("wishlist_purchases", 0)), int(s.get("wishlist_gifts", 0))))
        d += timedelta(days=1)
        n += 1
    log(f"Wishlists: {n} day(s) synced.")
    return n


def fill_missing_names(conn, client, appids: list[int], packageids: list[int], log=lambda m: None,
                       bundleids: list[int] = ()) -> None:
    """Looks up names not stored yet (e.g. data synced before names were kept).

    Re-reads the latest day with sales of that app or package: one request each.
    A name Steam doesn't give is looked up again only after a week, not every run.
    """
    today = date.today()
    wanted = ([("app", a, "primary_appid") for a in appids] + [("package", p, "packageid") for p in packageids]
              + [("bundle", b, "bundleid") for b in bundleids])
    for kind, id_, col in wanted:
        tried = db.get_state(conn, f"name_not_found:{kind}:{id_}")
        if db.get_name(conn, kind, id_) or (tried and (today - date.fromisoformat(tried)).days < 7):
            continue
        row = conn.execute(f"SELECT MAX(date) FROM sales WHERE {col} = ?", (id_,)).fetchone()
        if not row or not row[0]:
            continue
        try:
            with conn:
                for page in client.iter_detailed_sales(row[0].replace("-", "/")):
                    db.save_names(conn, page)
        except Exception as e:  # a name is nice to have; never fail the report over it
            log(f"Names: couldn't look up {kind} {id_}: {e}")
            continue
        found = db.get_name(conn, kind, id_)
        if not found:
            with conn:
                db.set_state(conn, f"name_not_found:{kind}:{id_}", today.isoformat())
        log(f"Names: looked up {kind} {id_}: {found or 'not found'}")
