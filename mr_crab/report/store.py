"""Discounts seen on the Steam store page: recording them and spotting new ones."""
from __future__ import annotations

from datetime import date

from .. import db
from .data import today


def record_store_discounts(conn, packages: list[int], store_discount, today: date) -> None:
    """Notes which discount each package has on the store today."""
    for p in packages:
        now = store_discount(p)
        if now is None:
            continue
        row = conn.execute("SELECT percent, first_seen FROM store_discounts "
                           "WHERE packageid = ? AND open = 1", (p,)).fetchone()
        if row and row["percent"] == now:
            conn.execute("UPDATE store_discounts SET last_seen = ? WHERE packageid = ? AND open = 1",
                         (today.isoformat(), p))
            continue
        if row:  # gone, or replaced by a different discount
            conn.execute("UPDATE store_discounts SET open = 0 WHERE packageid = ? AND open = 1", (p,))
        if now:
            conn.execute("INSERT OR REPLACE INTO store_discounts VALUES (?, ?, ?, ?, 1)",
                         (p, now, today.isoformat(), today.isoformat()))
    conn.commit()


def store_period(conn, s: "DiscountSummary") -> tuple[date, date] | None:
    """When the store showed this discount (first and last day seen), if it was recorded."""
    if not s.percentage or not s.packages:
        return None
    marks = ", ".join("?" for _ in s.packages)
    row = conn.execute(
        f"SELECT MIN(first_seen) AS a, MAX(last_seen) AS b FROM store_discounts "
        f"WHERE packageid IN ({marks}) AND percent = ? AND first_seen <= ? AND last_seen >= ?",
        [*s.packages, s.percentage, s.end.isoformat(), s.start.isoformat()]).fetchone()
    return (date.fromisoformat(row["a"]), date.fromisoformat(row["b"])) if row["a"] else None


def check_store_discount(conn, r: DailyReport, packages: list[int], store_discount) -> None:
    """Sets r.store_discount from the Steam store, and r.discount_started if it's new.

    New = a discount is on now that wasn't (or was a different %) at the last report
    sent. Nothing is announced before the first report has recorded what was on.
    """
    now = [store_discount(p) for p in packages]
    known = [n for n in now if n is not None]
    if not known:
        return
    r.store_discount = max(known)
    prev = db.get_state(conn, f"store_discount:{r.snapshot_key}")
    r.discount_started = bool(r.store_discount) and prev is not None and int(prev) != r.store_discount
