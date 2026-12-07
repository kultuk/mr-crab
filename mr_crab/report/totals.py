"""Stores that only give running totals (itch.io, and more to come).

Each run saves the totals; the daily report shows the change since the last
report, summaries the change over a period (from saved totals), and
milestones work as for Steam.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta

from .. import db
from .formatting import Row, _change, delta_int, delta_money, is_round, label, layout, milestone, money


@dataclass
class Measure:
    key: str            # "purchases"
    label: str          # "Purchases"
    milestone: str | None  # "{:,} purchases" / "${:,} in earnings"; None = no milestones
    money: bool = False
    quiet: bool = False  # a change in this alone doesn't count, unless it reaches a milestone
    line: bool = True    # shown as "Label: total (+change)"; False = shown in its own way
    icon: str = ""       # shown instead of the label in quiet mode ("🛍️ 212 (+2)")


@dataclass
class StoreItem:
    """One game (or other item) on a totals-only store, as fetched this run."""
    store: str          # "itch"
    item_id: str
    title: str          # "My Game on itch.io"
    icon: str
    values: dict        # {"purchases": 212, "earnings": 604.0, ...}
    measures: list = field(default_factory=list)
    comments: list = field(default_factory=list)  # [Comment] from the game's page, newest-first or any order
    url: str = ""

    @property
    def key(self) -> str:
        return f"{self.store}:{self.item_id}"


def record_totals(conn, items: list[StoreItem], today: date) -> None:
    """Saves today's totals (the latest run of the day wins)."""
    conn.executemany("INSERT OR REPLACE INTO store_totals(store, item, date, totals) VALUES(?, ?, ?, ?)",
                     [(i.store, i.item_id, today.isoformat(), json.dumps(i.values)) for i in items])
    conn.commit()


def totals_on(conn, item: StoreItem, day: date) -> dict | None:
    """The totals saved on `day`, or the latest before it; None if none were saved yet."""
    row = conn.execute("SELECT totals FROM store_totals WHERE store = ? AND item = ? AND date <= ? "
                       "ORDER BY date DESC LIMIT 1", (item.store, item.item_id, day.isoformat())).fetchone()
    return json.loads(row[0]) if row else None


def _fmt(m: Measure, v: float) -> str:
    return money(v) if m.money else f"{int(v):,}"


@dataclass
class TotalsReport:
    """One totals-only item's block in the daily report."""
    item: StoreItem
    prev: dict                      # totals at the last report (= now the first time)
    milestones_seen: dict = field(default_factory=dict)

    @property
    def title(self) -> str:
        return self.item.title

    @property
    def icon(self) -> str:
        return self.item.icon

    @classmethod
    def build(cls, conn, item: StoreItem) -> "TotalsReport":
        prev = db.get_state(conn, f"totals:{item.key}")
        seen = db.get_state(conn, f"milestones:totals:{item.key}")
        return cls(item, json.loads(prev) if prev else dict(item.values), json.loads(seen) if seen else {})

    def _diff(self, m: Measure) -> float:
        """The change since the last report (0 if this run couldn't get the number)."""
        if m.key not in self.item.values:
            return 0
        now = self.item.values[m.key]
        return now - self.prev.get(m.key, now)

    def _delta(self, m: Measure) -> str:
        d = self._diff(m)
        return delta_money(d) if m.money else delta_int(int(d))

    def _changed(self) -> list[Measure]:
        return [m for m in self.item.measures if self._delta(m) not in ("0", "$0")]

    def has_changes(self) -> bool:
        """A change worth reporting: in a measure that isn't quiet, or any milestone reached."""
        return any(not m.quiet for m in self._changed()) or bool(self.passed())

    def hidden(self) -> bool:
        """Left out of the daily report: nothing worth reporting changed (nothing at all,
        or only quiet measures like views, with no milestone)."""
        return not self.has_changes()

    def format(self, quiet: bool = False) -> str:
        rows = [Row(m.icon, m.label, f"{_fmt(m, self.item.values.get(m.key, 0))}{_change(self._delta(m))}",
                    labelled_icon=False)
                for m in self.item.measures if m.line]
        new = int(self._diff(Measure("ratings", "", None)))
        if new and "rating" in self.item.values:  # only when the number of ratings changed
            count, rating = int(self.item.values["ratings"]), self.item.values["rating"]
            rows.append(Row("⭐", "Rating", f"{rating:.1f} ({count:,} rating{'' if count == 1 else 's'}, "
                                            f"{delta_int(new)})",
                            quiet=f"{rating:.1f} ({count:,}, {delta_int(new)})"))
        return "\n".join([label(self.icon, self.title)] + layout(rows, quiet))

    def passed(self) -> list[tuple[Measure, int]]:
        """(measure, milestone) reached since the last report and not announced before."""
        out = []
        for m in self.item.measures:
            if m.milestone is None or m.key not in self.item.values:
                continue
            reached = milestone(self.prev.get(m.key, 0), self.item.values[m.key])
            if reached is not None and reached > self.milestones_seen.get(m.key, 0):
                out.append((m, reached))
        return out

    def milestone_line(self) -> str | None:
        passed = self.passed()
        if not passed:
            return None
        words = [m.milestone.format(n) for m, n in passed]
        what = ", ".join(words[:-1]) + " and " + words[-1] if len(words) > 1 else words[0]
        extra = " 🤩🤩" if any(is_round(n) for _, n in passed) else ""
        return f"🎉 {label(self.icon, self.title)} reached {what}!{extra}"

    def save(self, conn, shown: bool = True) -> None:
        """Saves what the next report compares with. A block that wasn't shown keeps its
        quiet measures' last reported numbers, so their change shows in full next time."""
        # Keep last time's numbers for anything this run couldn't get (e.g. the rating).
        values = {**self.prev, **self.item.values}
        if not shown or self.hidden():
            values.update({m.key: self.prev[m.key] for m in self.item.measures if m.quiet and m.key in self.prev})
        db.set_state(conn, f"totals:{self.item.key}", json.dumps(values))
        seen = dict(self.milestones_seen)
        for m, n in self.passed():
            seen[m.key] = max(n, seen.get(m.key, 0))
        db.set_state(conn, f"milestones:totals:{self.item.key}", json.dumps(seen))
        conn.commit()


def period_block(conn, item: StoreItem, start: date, end: date, quiet: bool = False) -> str | None:
    """An item's block in a summary: the change from start to end (both included).

    None if no totals were saved before the period began (history starts when the
    store was added), so a partial period isn't shown as if it were complete.
    """
    before, after = totals_on(conn, item, start - timedelta(days=1)), totals_on(conn, item, end)
    if before is None or after is None:
        return None
    rows = [Row(m.icon, m.label, _fmt(m, after.get(m.key, 0) - before.get(m.key, 0)), labelled_icon=False)
            for m in item.measures if m.line]
    if "ratings" in after and "ratings" in before and after["ratings"] > before["ratings"]:
        new, rating = int(after["ratings"] - before["ratings"]), after["rating"]
        rows.append(Row("⭐", "New ratings", f"{new} (average {rating:.1f})",
                        quiet=f"+{new} (average {rating:.1f})"))
    return "\n".join([label(item.icon, item.title)] + layout(rows, quiet))
