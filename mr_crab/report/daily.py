"""The daily report: totals, changes since the last report, milestones."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta

from .. import db
from .totals import TotalsReport
from .formatting import (Row, layout, milestone, is_round, _change, _dmy, delta_int, delta_money,
                         format_bundles, label, money)
from .data import _bundle_diff, _bundles_through, _filter, _totals_through, _wishlists_through


@dataclass
class DailyReport:
    day: date
    units: int
    revenue: float
    prev_units: int
    prev_revenue: float
    title: str = ""
    snapshot_key: str = "last_daily_totals"
    icon: str = ""
    refunds: int = 0       # copies refunded, all-time
    prev_refunds: int = 0
    refunded: float = 0.0  # USD refunded to buyers (incl. tax), all-time
    prev_refunded: float = 0.0
    wishlists: int | None = None  # outstanding wishlists, if configured
    prev_wishlists: int = 0
    bundles: dict = field(default_factory=dict)       # bundle ID → copies sold in it, all-time
    prev_bundles: dict = field(default_factory=dict)  # the same, at the last report
    bundle_names: dict = field(default_factory=dict)  # bundle ID → name
    store_discount: int | None = None  # live discount % on the Steam store (None = unknown)
    discount_started: bool = False     # a discount appeared since the last report
    milestones_seen: dict = field(default_factory=dict)  # highest milestone announced, per measure
    minor: frozenset = frozenset()  # rows whose change alone doesn't send a report ("wishlists")

    @property
    def refunds_delta(self) -> int:
        return self.refunds - self.prev_refunds

    @property
    def refunded_delta(self) -> float:
        return self.refunded - self.prev_refunded

    @property
    def units_delta(self) -> int:
        return self.units - self.prev_units

    @property
    def revenue_delta(self) -> float:
        return self.revenue - self.prev_revenue


def snapshot_key(package_ids: list[int] = ()) -> str:
    """State key holding "units|revenue|refunds|refunded[|wishlists]" as of the last daily report sent."""
    base = "last_daily_totals"
    return f"{base}:pkg{','.join(map(str, sorted(package_ids)))}" if package_ids else base


def build_daily(conn, day: date, app_ids: list[int], include_microtxn: bool,
                package_ids: list[int] = (), title: str = "",
                exclude_package_ids: list[int] = (), icon: str = "",
                wishlist_appids: list[int] = ()) -> DailyReport:
    """All-time totals through `day`, compared with the totals in the last report sent.

    Comparing with a stored snapshot (not just `day`'s own rows) means late refunds
    and Steam's corrections to older days also show up in the change.
    """
    where, params = _filter(app_ids, include_microtxn, package_ids, exclude_package_ids)
    key = snapshot_key(package_ids)
    u, r, f, fr = _totals_through(conn, day, where, params)
    snap = (db.get_state(conn, key) or "").split("|")
    if len(snap) >= 4:
        pu, pr, pf, pfr = int(snap[0]), float(snap[1]), int(snap[2]), float(snap[3])
    else:  # no report sent yet: the change is just that day's sales
        pu, pr, pf, pfr = _totals_through(conn, day - timedelta(days=1), where, params)
    rep = DailyReport(day, u, r, pu, pr, title, key, icon, f, pf, fr, pfr)
    if wishlist_appids:
        rep.wishlists = _wishlists_through(conn, wishlist_appids, day)
        rep.prev_wishlists = (int(snap[4]) if len(snap) == 5 else
                              _wishlists_through(conn, wishlist_appids, day - timedelta(days=1)))
    rep.bundles = _bundles_through(conn, day, where, params)
    prev = db.get_state(conn, f"bundles:{key}")
    rep.prev_bundles = ({int(k): v for k, v in json.loads(prev).items()} if prev is not None
                        else _bundles_through(conn, day - timedelta(days=1), where, params))
    rep.bundle_names = {b: db.get_name(conn, "bundle", b) or f"Bundle {b}"
                        for b in set(rep.bundles) | set(rep.prev_bundles)}
    rep.milestones_seen = json.loads(db.get_state(conn, f"milestones:{key}") or "{}")
    return rep


def bundle_changes(r: DailyReport) -> list[tuple[str, int]]:
    """(bundle name, copies) for bundles whose copies changed since the last report, most first."""
    return _bundle_diff(r.bundles, r.prev_bundles, r.bundle_names)


def save_daily_snapshot(conn, r, shown: bool = True) -> None:
    """Saves what this block's next report compares with.

    `shown`: the block went out in a report. When it didn't, minor rows (like
    wishlists) keep their last reported number, so their change shows in full the
    next time a report goes out.
    """
    if isinstance(r, TotalsReport):
        r.save(conn, shown)
        return
    wishlists = r.prev_wishlists if not shown and "wishlists" in r.minor else r.wishlists
    db.set_state(conn, r.snapshot_key, f"{r.units}|{r.revenue!r}|{r.refunds}|{r.refunded!r}"
                 + (f"|{wishlists}" if r.wishlists is not None else ""))
    db.set_state(conn, f"bundles:{r.snapshot_key}", json.dumps(r.bundles))
    db.set_state(conn, "last_daily_day", r.day.isoformat())
    seen = dict(r.milestones_seen)
    for measure, m in _passed(r):
        seen[measure] = max(m, seen.get(measure, 0))
    db.set_state(conn, f"milestones:{r.snapshot_key}", json.dumps(seen))
    if r.store_discount is not None:
        db.set_state(conn, f"store_discount:{r.snapshot_key}", str(r.store_discount))
    conn.commit()


def _passed(r: DailyReport) -> list[tuple[str, int]]:
    """(measure, milestone) passed since the last report and not announced before."""
    pairs = [("copies", r.prev_units, r.units), ("sales", r.prev_revenue, r.revenue)]
    if r.wishlists is not None:
        pairs.append(("wishlists", r.prev_wishlists, r.wishlists))
    out = []
    for measure, prev, now in pairs:
        m = milestone(prev, now)
        if m is not None and m > r.milestones_seen.get(measure, 0):  # e.g. wishlists dipping and back
            out.append((measure, m))
    return out


def milestones(r: DailyReport) -> list[str]:
    """What this block passed since the last report: ["1,600 copies", "$7,000 in sales"]."""
    words = {"copies": "{:,} copies", "sales": "${:,} in sales", "wishlists": "{:,} wishlists"}
    return [words[measure].format(m) for measure, m in _passed(r)]


def format_milestones(reports: list) -> str | None:
    """A message of its own for milestones reached: "🎉 🎮 My Game reached 1,000 copies!"."""
    lines = []
    for r in reports:
        if isinstance(r, TotalsReport):
            line = r.milestone_line()
            if line:
                lines.append(line)
            continue
        passed = milestones(r)
        if passed:
            what = ", ".join(passed[:-1]) + " and " + passed[-1] if len(passed) > 1 else passed[0]
            # 🤩🤩 for a really round number: 10, 100, 1,000, 10,000…
            extra = " 🤩🤩" if any(is_round(m) for _, m in _passed(r)) else ""
            lines.append(f"🎉 {label(r.icon, r.title)} reached {what}!{extra}")
    return "\n".join(lines) or None


def has_changes(r) -> bool:
    """Whether this product's block has a change worth a report: in a row that isn't
    minor, or a milestone reached (even by a minor row)."""
    if isinstance(r, TotalsReport):
        return r.has_changes()
    wishlists = r.wishlists is not None and r.wishlists != r.prev_wishlists
    return (r.units_delta != 0 or delta_money(r.revenue_delta) != "$0"
            or r.refunds_delta > 0 or r.discount_started
            or (wishlists and "wishlists" not in r.minor)
            or bool(bundle_changes(r)) or bool(_passed(r)))


def format_daily(r: DailyReport, quiet: bool = False) -> str:
    """One product's block, without the date (see format_dailies)."""
    du, dr = delta_int(r.units_delta), delta_money(r.revenue_delta)
    rows = []
    if r.units or r.units_delta:  # a game with no copies yet: just its other lines
        rows += [Row("💿", "Copies", f"{r.units:,}{_change(du)}", labelled_icon=False),
                 Row("💵", "Sales", f"{money(r.revenue)}{_change(dr)}", labelled_icon=False)]
    if r.refunds_delta > 0:  # only when something was refunded since the last report
        rows.append(Row("😢", "Refunds", f"{r.refunds_delta} (−{money(r.refunded_delta)})"))
    if r.wishlists is not None:
        rows.append(Row("❤️", "Wishlists",
                        f"{r.wishlists:,}{_change(delta_int(r.wishlists - r.prev_wishlists))}"))
    if r.discount_started:
        rows.append(Row("🏷️", None, f"Discount started today! (−{r.store_discount}%)",
                        quiet=f"−{r.store_discount}% started today", align=False))
    changes = bundle_changes(r)
    if changes:  # copies sold in bundles since the last report (already counted in Copies)
        total = sum(n for _, n in changes)
        what = (f"All from {changes[0][0]}" if len(changes) == 1 and total == r.units_delta
                else format_bundles(changes))
        rows.append(Row("📦", "Bundles", what, align=False))
    return "\n".join([label(r.icon, r.title)] + layout(rows, quiet))


def format_dailies(day: date, reports: list, since: date | None = None, quiet: bool = False) -> str:
    """The day's message: the date on top, then each product's block.

    `since`: the first day covered, when the report covers more than one day
    (a missed run), shown as "21/11 - 22/11/2026". `quiet`: emoji and numbers only.
    """
    if since and since < day:
        top = f"{since.strftime('%d/%m' if since.year == day.year else '%d/%m/%Y')} - {_dmy(day)}"
    else:
        top = _dmy(day)
    return "\n\n".join([top] + [r.format(quiet) if isinstance(r, TotalsReport) else format_daily(r, quiet)
                               for r in reports if not (isinstance(r, TotalsReport) and r.hidden())])


def report_period_start(conn, day: date) -> date | None:
    """The first day a report for `day` covers, if a run was missed since the last report."""
    last = db.get_state(conn, "last_daily_day")
    if not last:
        return None
    since = date.fromisoformat(last) + timedelta(days=1)
    return since if since < day else None
