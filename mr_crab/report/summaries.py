"""Weekly, monthly and yearly summaries."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from .. import db
from .formatting import Row, _dmy, delta_int, format_bundles, label, layout, money
from .data import _bundle_diff, _bundles_through, _filter, _totals_through, _wishlists_through, wishlist_purchases


def last_period(kind: str, day: date) -> tuple[date, date]:
    """The latest finished week (Mon–Sun), month or year on or before `day`."""
    if kind == "weekly":
        end = day - timedelta(days=(day.weekday() + 1) % 7)  # the Sunday on or before
        return end - timedelta(days=6), end
    if kind == "monthly":
        end = day if (day + timedelta(days=1)).day == 1 else day.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end
    end = day if (day.month, day.day) == (12, 31) else date(day.year - 1, 12, 31)
    return date(end.year, 1, 1), end


def period_heading(kind: str, start: date, end: date) -> str:
    if kind == "weekly":
        return f"📅 Week {start.strftime('%d/%m')} - {_dmy(end)}"
    if kind == "monthly":
        return f"📅 {start.strftime('%B %Y')}"
    return f"📅 {start.year}"


@dataclass
class PeriodReport:
    title: str
    icon: str
    units: int
    revenue: float
    refunds: int
    refunded: float
    units_ever: int = 0                 # copies through the end of the period (0 = not released)
    wishlists: int | None = None        # outstanding at the end of the period, if followed
    wishlists_added: int = 0            # change over the period
    wishlist_bought: int = 0            # wishlisted copies bought in the period
    bundles: list = field(default_factory=list)    # [(name, copies)] in the period, most first
    discounts: list = field(default_factory=list)  # ["Steam Autumn Sale 2026 (−35%)", ...]


def build_period(conn, start: date, end: date, app_ids: list[int], include_microtxn: bool,
                 package_ids: list[int] = (), title: str = "", exclude_package_ids: list[int] = (),
                 icon: str = "", wishlist_appids: list[int] = (),
                 discounts: list["DiscountSummary"] = ()) -> PeriodReport:
    """Totals for one product over start..end (both included)."""
    where, params = _filter(app_ids, include_microtxn, package_ids, exclude_package_ids)
    before = start - timedelta(days=1)
    u1, r1, f1, fr1 = _totals_through(conn, end, where, params)
    u0, r0, f0, fr0 = _totals_through(conn, before, where, params)
    rep = PeriodReport(title, icon, u1 - u0, r1 - r0, f1 - f0, fr1 - fr0, units_ever=u1)
    if wishlist_appids:
        rep.wishlists = _wishlists_through(conn, wishlist_appids, end)
        rep.wishlists_added = rep.wishlists - _wishlists_through(conn, wishlist_appids, before)
        rep.wishlist_bought = wishlist_purchases(conn, wishlist_appids, start, end)
    b1, b0 = _bundles_through(conn, end, where, params), _bundles_through(conn, before, where, params)
    rep.bundles = _bundle_diff(b1, b0, {b: db.get_name(conn, "bundle", b) for b in set(b1) | set(b0)})
    rep.discounts = [f"{d.name} (−{d.percentage}%)" if d.percentage else d.name
                     for d in sorted(discounts, key=lambda d: d.start)
                     if d.product == title and d.start <= end and d.end >= start]
    return rep


def format_period(heading: str, reports: list[PeriodReport], more: list[str] = (),
                  quiet: bool = False) -> str:
    """A summary message: the period on top, then each product's block (`more`: other stores')."""
    blocks = []
    for r in reports:
        rows = []
        if r.units_ever or r.units:  # a game with no copies yet: just its other lines
            rows += [Row("💿", "Copies", f"{r.units:,}", labelled_icon=False),
                     Row("💵", "Sales", money(r.revenue), labelled_icon=False)]
        if r.refunds > 0:
            rows.append(Row("😢", "Refunds", f"{r.refunds} (−{money(r.refunded)})"))
        if r.wishlists is not None:
            added = f" ({delta_int(r.wishlists_added)})" if r.wishlists_added else ""
            rows.append(Row("❤️", "Wishlists", f"{r.wishlists:,}{added}"))
        if r.wishlist_bought:  # left out of the alignment: its long label would push every number right
            rows.append(Row("🛒", "Bought from wishlists", f"{r.wishlist_bought:,}", align=False))
        if r.discounts:
            rows.append(Row("🏷️", "Discounts", ", ".join(r.discounts), align=False))
        if r.bundles:
            rows.append(Row("📦", "Bundles", format_bundles(r.bundles), align=False))
        blocks.append("\n".join([label(r.icon, r.title)] + layout(rows, quiet)))
    return "\n\n".join([heading] + blocks + list(more))
