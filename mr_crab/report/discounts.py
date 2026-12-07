"""Discount-ended messages: finding, grouping and comparing discounts."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .formatting import Row, label, layout, money, number
from .data import _filter, report_packages, wishlist_purchases
from .store import store_period


@dataclass
class DiscountSummary:
    discount_id: int
    name: str
    percentage: int
    start: date
    end: date
    units: int
    revenue: float
    product: str = ""  # which report's product the discount was on
    icon: str = ""
    packages: frozenset = frozenset()  # package IDs the discount was on
    previous: "DiscountSummary | None" = None  # the last discount like it, for comparison
    wishlist_bought: int = 0  # wishlisted copies bought during it (main product only)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def avg_units(self) -> float:
        return self.units / self.days

    @property
    def avg_revenue(self) -> float:
        return self.revenue / self.days


_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"


def base_name(name: str) -> str:
    """A discount's name without dates or years, to find earlier runs of the same sale.

    "Steam Autumn Sale 2026" → "steam autumn sale", "Weeklong deal for Mar 9" →
    "weeklong deal", "Sale Event - 03/14/2026 - Cozy Puzzle Fest" → "cozy puzzle fest".
    """
    n = name.lower()
    n = re.sub(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", " ", n)          # 03/14/2026
    n = re.sub(rf"\b(?:for\s+)?{_MONTH}\s+\d{{1,2}}\b", " ", n)  # for Mar 9
    n = re.sub(r"\b(?:19|20)\d{2}\b", " ", n)                     # 2026
    n = re.sub(r"^\s*sale event\b", " ", n)
    return " ".join(re.sub(r"[^\w]+", " ", n).split())


def alias_map(same_discounts: list[list[str]]) -> dict[str, str]:
    """base name → one shared base name, for discounts listed as the same event."""
    out = {}
    for names in same_discounts:
        for n in names:
            out[base_name(n)] = base_name(names[0])
    return out


def find_previous(s: "DiscountSummary", history: list["DiscountSummary"],
                  aliases: dict[str, str] = {}) -> "DiscountSummary | None":
    """The most recent earlier discount on the same product with the same base name."""
    def key(n: str) -> str:
        b = base_name(n)
        return aliases.get(b, b)
    k = key(s.name)
    older = [h for h in history if h.product == s.product and h.start < s.start
             and h.discount_id != s.discount_id and key(h.name) == k]
    return max(older, key=lambda h: h.start, default=None)


STALE_DAYS = 30  # no discounted sales for this long = ended, whatever the store says


def ended_discount_groups(conn, as_of: date, grace_days: int,
                          app_ids: list[int], include_microtxn: bool,
                          main: tuple[str, str] = ("Steam sales", ""),
                          products: list[tuple[str, str, list[int]]] = (),
                          skip_ids: set[int] = frozenset(),
                          store_discount=None,
                          same_discounts: list[list[str]] = (),
                          wishlist_appids: list[int] = ()) -> list[list[DiscountSummary]]:
    """Ended discounts, with a sale's discounts for different products joined.

    Steam gives each product its own discount ID in a sale, so discounts with the
    same name whose periods overlap (within `grace_days`) form one group. A group
    is only returned once all of its discounts have ended. `skip_ids` (already
    sent) are left out.

    A discount has ended when `store_discount(packageid)` (the Steam store's live
    discount %) no longer shows it on any of its packages. If the store can't be
    asked (None), it has ended after `grace_days` with no discounted sales. Either
    way, one with no discounted sales for STALE_DAYS has ended.
    """
    history = all_discounts(conn, app_ids, include_microtxn, main, products)
    alls = [s for s in history if s.discount_id not in skip_ids]
    for s in alls:
        s.previous = find_previous(s, history, alias_map(same_discounts))
    alls.sort(key=lambda s: (s.name, s.start))
    groups: list[list[DiscountSummary]] = []
    for s in alls:
        g = groups[-1] if groups else None
        if g and g[0].name == s.name and (s.start - max(x.end for x in g)).days <= grace_days:
            g.append(s)
        else:
            groups.append([s])
    live: dict[int, int | None] = {}

    def store(p: int) -> int | None:
        if p not in live:
            live[p] = store_discount(p) if store_discount else None
        return live[p]

    def has_ended(s: DiscountSummary) -> bool:
        quiet = (as_of - s.end).days
        if quiet > STALE_DAYS:
            return True
        now = [store(p) for p in s.packages]
        if s.packages and None not in now:
            if s.percentage:  # a different % on the store means a newer discount
                return s.percentage not in now
            return all(n == 0 for n in now)
        return quiet > grace_days

    ended = [g for g in groups if all(has_ended(s) for s in g)]
    # The main product always gets a block; if it sold nothing in this sale, a
    # "No sales" placeholder (discount_id -1), with its % if the store showed one.
    main_pkgs = report_packages(conn, [], [i for p in products for i in p[2]], app_ids)
    for g in ended:
        if not any(s.product == main[0] for s in g):
            start, end = min(s.start for s in g), max(s.end for s in g)
            marks = ", ".join("?" for _ in main_pkgs) or "NULL"
            pct = conn.execute(
                f"SELECT MAX(percent) FROM store_discounts WHERE first_seen <= ? AND last_seen >= ? "
                f"AND packageid IN ({marks})", [end.isoformat(), start.isoformat(), *main_pkgs]).fetchone()[0]
            g.append(DiscountSummary(-1, g[0].name, int(pct or 0), start, end, 0, 0.0,
                                     main[0], main[1]))
    for g in ended:  # wishlists belong to the game, so only its block gets this
        for s in g:
            if s.product == main[0]:
                s.wishlist_bought = wishlist_purchases(conn, wishlist_appids, s.start, s.end)
    # Main product first, then in config order, as in the daily report.
    order = [main[0]] + [p[0] for p in products]
    for g in ended:
        g.sort(key=lambda s: order.index(s.product) if s.product in order else len(order))
    return sorted(ended, key=lambda g: max(s.end for s in g))


def all_discounts(conn, app_ids: list[int], include_microtxn: bool,
                  main: tuple[str, str], products: list[tuple[str, str, list[int]]] = ()
                  ) -> list[DiscountSummary]:
    """Every discount with at least one discounted purchase.

    Start/end are the days the store showed it, where recorded; otherwise the first
    and last day with discounted purchases (so a refund that trickles in after the
    sale doesn't push the end date forward; refunds are still counted in the totals). Each discount is labelled with the product
    (name, icon) whose packages it was on, or `main` when it isn't a product's.
    """
    where, params = _filter(app_ids, include_microtxn)
    rows = conn.execute(f"""
        SELECT s.combined_discount_id AS id,
               COALESCE(d.name, 'Discount #' || s.combined_discount_id) AS name,
               COALESCE(d.total_discount_percentage, 0) AS pct,
               MIN(CASE WHEN s.gross_units_sold > 0 THEN s.date END) AS start,
               MAX(CASE WHEN s.gross_units_sold > 0 THEN s.date END) AS end,
               SUM(s.net_units_sold) AS units,
               SUM(s.net_sales_usd) AS revenue,
               GROUP_CONCAT(DISTINCT s.packageid) AS pkgs
        FROM sales s LEFT JOIN discounts d USING (combined_discount_id)
        WHERE s.combined_discount_id != 0{where}
        GROUP BY s.combined_discount_id
        ORDER BY end
    """, params).fetchall()

    out = []
    for r in rows:
        if r["end"] is None:
            continue
        pkgs = {int(p) for p in (r["pkgs"] or "").split(",") if p}
        name, icon = next(((n, i) for n, i, ids in products if pkgs & set(ids)), main)
        s = DiscountSummary(int(r["id"]), r["name"], int(r["pct"]),
                            date.fromisoformat(r["start"]), date.fromisoformat(r["end"]),
                            int(r["units"]), float(r["revenue"]), name, icon, frozenset(pkgs))
        period = store_period(conn, s)
        if period:
            s.start, s.end = min(period[0], s.start), max(period[1], s.end)
        out.append(s)
    return out


def format_discount_group(group: list[DiscountSummary], quiet: bool = False) -> str:
    """One message for a sale: its name and dates, then a block per product."""
    dm = lambda d: d.strftime("%d/%m")
    start, end = min(s.start for s in group), max(s.end for s in group)
    period = dm(start) if start == end else f"{dm(start)} - {dm(end)}"
    blocks = []
    for s in group:
        pct_part = f" (−{s.percentage}%)" if s.percentage else ""
        bought = ([Row("🛒", "Bought from wishlists", f"{s.wishlist_bought:,}", align=False)]
                  if s.wishlist_bought else [])
        head = f"{label(s.icon, s.product)}{pct_part}"
        if s.discount_id < 0:  # main product with no sales in this sale
            blocks.append("\n".join([head, "No sales"] + layout(bought, quiet)))
            continue
        rows = [Row("💿", "Copies", f"{s.units} ({number(s.avg_units)}/day)", labelled_icon=False),
                Row("💵", "Sales", f"{money(s.revenue)} ({money(s.avg_revenue)}/day)", labelled_icon=False)]
        rows += bought
        if s.previous:
            p = s.previous
            copies = f"{p.units:,} cop{'y' if p.units == 1 else 'ies'}"
            rows.append(Row("↔️", None, f"Last sale was with {copies}, {money(p.revenue)}",
                            quiet=f"{p.units:,}, {money(p.revenue)}", align=False))
        blocks.append("\n".join([head] + layout(rows, quiet)))
    return "\n\n".join([f"🏷️ Discount ended\n{group[0].name}\n{period}"] + blocks)
