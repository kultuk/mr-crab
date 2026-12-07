"""Loads config.toml."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


@dataclass
class Product:
    """An extra daily report limited to some Steam packages (e.g. a soundtrack)."""
    name: str  # optional; "" = the package's name from the sales data
    package_ids: list[int]
    icon: str | None = None  # optional; None = 🎵 if the name has "soundtrack", else none


@dataclass
class Config:
    api_key: str
    include_microtxn: bool
    include_view_grants: bool
    db_path: Path
    grace_days: int
    notify: dict = field(default_factory=dict)
    app_ids: list[int] = field(default_factory=list)  # optional; empty = found from sales data
    products: list[Product] = field(default_factory=list)
    title: str = ""  # optional; "" = the game's name from the sales data
    icon: str | None = None  # optional; None = 🎮, "" = no icon
    same_discounts: list[list[str]] = field(default_factory=list)  # names of one event
    translate_reviews_to: str = "en"  # language code; "" = don't translate
    daily: bool = True     # the daily report (on unless set to false)
    weekly: bool = False   # summaries of each finished week / month / year
    monthly: bool = False
    yearly: bool = False
    quiet: bool = False    # emoji and numbers only, without the labels ("💿 1,240 (+3)")
    minor: list[str] = field(default_factory=list)  # rows whose change alone doesn't send a report
    itch_api_key: str = ""   # [itch]: itch.io is on once this is set
    itch_game_ids: list[int] = field(default_factory=list)  # optional; empty = all published games
    itch_icon: str = "🕹️"
    itch_quiet_free_downloads: bool = True  # free games: downloads only show at a milestone
    itch_free_games: bool = True  # False = leave free games out altogether

    @property
    def itch_enabled(self) -> bool:
        return bool(self.itch_api_key) and not self.itch_api_key.startswith("YOUR_")

    @property
    def steam_enabled(self) -> bool:
        return bool(self.api_key) and not self.api_key.startswith("YOUR_")

    def require_api_key(self) -> str:
        if not self.api_key or self.api_key.startswith("YOUR_"):
            raise SystemExit("Set steam.financial_api_key in config.toml first.")
        return self.api_key


def _app_ids(value) -> list[int]:
    """`app_id` may be one number or a list of numbers."""
    values = value if isinstance(value, list) else [value]
    return [int(v) for v in values if v]


MINOR_ROWS = ("wishlists", "purchases", "earnings", "downloads", "views", "ratings")


def _minor(value) -> list[str]:
    """`minor`: rows whose change alone doesn't send a report, like ["wishlists"]."""
    names = [str(v).strip().lower() for v in (value if isinstance(value, list) else [value])]
    names = ["ratings" if n == "rating" else n for n in names if n]
    unknown = [n for n in names if n not in MINOR_ROWS]
    if unknown:
        raise SystemExit(f"Unknown row in report.minor: {', '.join(unknown)}. "
                         f"It can list: {', '.join(MINOR_ROWS)}.")
    return names


def load_config(path: str | Path) -> Config:
    path = Path(path).expanduser().resolve()
    if not path.exists():
        raise SystemExit(f"Config not found: {path}\nCopy config.example.toml to config.toml and fill it in.")
    with path.open("rb") as f:
        data = tomllib.load(f)

    steam = data.get("steam", {})
    itch = data.get("itch", {})
    report = data.get("report", {})
    storage = data.get("storage", {})

    db_path = Path(storage.get("db_path", "sales.db")).expanduser()
    if not db_path.is_absolute():
        db_path = path.parent / db_path

    return Config(
        api_key=str(steam.get("financial_api_key", "")),
        include_microtxn=bool(steam.get("include_microtxn", False)),
        include_view_grants=bool(steam.get("include_view_grants", False)),
        db_path=db_path,
        app_ids=_app_ids(steam.get("app_id", [])),
        grace_days=int(report.get("discount_end_grace_days", 7)),
        notify=data.get("notify", {}),
        products=[Product(str(p.get("name", "")), [int(i) for i in p["package_ids"]], p.get("icon"))
                  for p in report.get("product", [])],
        title=str(report.get("title", "")),
        icon=report.get("icon"),
        translate_reviews_to=str(report.get("translate_reviews_to", "en")),
        same_discounts=[[str(n) for n in names] for names in report.get("same_discounts", [])],
        daily=report.get("daily", True) is not False,
        weekly=report.get("weekly", False) is True,
        monthly=report.get("monthly", False) is True,
        yearly=report.get("yearly", False) is True,
        quiet=report.get("quiet", False) is True,
        minor=_minor(report.get("minor", [])),
        itch_api_key=str(itch.get("api_key", "")),
        itch_game_ids=_app_ids(itch.get("game_ids", [])),
        itch_icon=str(itch.get("icon", "🕹️")),
        itch_quiet_free_downloads=itch.get("quiet_free_downloads", True) is not False,
        itch_free_games=itch.get("free_games", True) is not False,
    )
