"""Number, date and text formatting shared by every message."""
from __future__ import annotations

from dataclasses import dataclass

from .align import align


@dataclass
class Row:
    """One line of a product's block, which can be shown in full or quietly.

    Full: "Copies: 1,240 (+3)", or "😢 Refunds: 1 (−$4)" when `labelled_icon`.
    Quiet: the icon and the value only, "💿 1,240 (+3)" (`quiet` replaces the value there).
    With no `label`, the full line is just the value ("🏷️ Discount started today! (−40%)").
    """
    icon: str
    label: str | None
    value: str
    quiet: str | None = None
    labelled_icon: bool = True  # the icon also shows in full mode
    align: bool = True          # line the value up with the block's other aligned rows (full mode)

    def head(self) -> str:
        return f"{self.icon} {self.label}:" if self.labelled_icon else f"{self.label}:"

    def full(self) -> str:
        if self.label is None:
            return f"{self.icon} {self.value}" if self.labelled_icon else self.value
        return f"{self.head()} {self.value}"


def layout(rows: list[Row], quiet: bool = False) -> list[str]:
    """The block's lines: quiet (icon and value), or full with the aligned rows' values lined up."""
    if quiet:
        return [f"{r.icon} {r.quiet if r.quiet is not None else r.value}" for r in rows]
    aligned = [r for r in rows if r.align and r.label is not None]
    heads = dict(zip(map(id, aligned), align([r.head() for r in aligned]))) if len(aligned) > 1 else {}
    return [heads[id(r)] + r.value if id(r) in heads else r.full() for r in rows]


def format_bundles(changes: list[tuple[str, int]]) -> str:
    """"2 Puzzle Pack, −1 Cozy Games Bundle"."""
    return ", ".join(f"{n if n > 0 else f'−{-n}'} {name}" for name, n in changes)


def _dmy(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _round_half_up(x: float) -> int:
    return int(x + 0.5)


def label(icon: str, name: str) -> str:
    """A product's heading: "🎮 My Game", or just "My Game" without an icon."""
    return f"{icon} {name}" if icon else name


def money(x: float) -> str:
    """Whole dollars from $1 up ($1,235); cents below that ($0.45)."""
    a = abs(x)
    if round(a, 2) == 0:
        return "$0"
    body = f"{_round_half_up(a):,}" if round(a, 2) >= 1 else f"{a:.2f}"
    return f"{'-' if x < 0 else ''}${body}"


def number(x: float) -> str:
    """Whole numbers from 1 up (3); one decimal below that (0.4)."""
    a = abs(x)
    body = f"{_round_half_up(a):,}" if round(a, 1) >= 1 else f"{a:.1f}"
    return f"{'-' if x < 0 else ''}{body}"


def delta_int(d: int) -> str:
    return f"+{d:,}" if d > 0 else (f"−{abs(d):,}" if d < 0 else "0")


def delta_money(d: float) -> str:
    d = round(d, 2)
    return f"+{money(d)}" if d > 0 else (f"−{money(abs(d))}" if d < 0 else "$0")


def _change(d: str) -> str:
    """" (+3)" for a change; nothing when there was none."""
    return "" if d in ("0", "$0") else f" ({d})"


def milestone(prev: float, now: float) -> int | None:
    """The highest round number passed going from `prev` to `now`, if any.

    Milestones are 1, 2 and 5 of each size, from 10: 10, 20, 50, 100, 200, 500,
    1,000, 2,000, 5,000, and so on.
    """
    now_i, prev_i = int(now), int(prev)
    if now_i <= prev_i or now_i < 10:
        return None
    size = 10 ** (len(str(now_i)) - 1)  # 1, 10, 100, 1,000…
    m = max(k * size for k in (1, 2, 5) if k * size <= now_i)
    return m if m > prev_i else None


def is_round(m: int) -> bool:
    """10, 100, 1,000, 10,000… (they get 🤩🤩)."""
    return str(m).strip("0") == "1"
