"""SQLite storage for synced sales rows and report bookkeeping."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sales (
    date                 TEXT NOT NULL,      -- YYYY-MM-DD, Pacific Time
    line_item_type       TEXT,               -- 'Package' or 'MicroTxn'
    primary_appid        INTEGER,
    appid                INTEGER,
    packageid            INTEGER,
    bundleid             INTEGER,
    platform             TEXT,
    country_code         TEXT,
    currency             TEXT,
    base_price           INTEGER,
    sale_price           INTEGER,
    combined_discount_id INTEGER,
    gross_units_sold     INTEGER,
    gross_units_returned INTEGER,
    net_units_sold       INTEGER,
    gross_sales_usd      REAL,
    gross_returns_usd    REAL,
    net_tax_usd          REAL,
    net_sales_usd        REAL
);
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(date);
CREATE INDEX IF NOT EXISTS idx_sales_discount ON sales(combined_discount_id);

CREATE TABLE IF NOT EXISTS discounts (
    combined_discount_id      INTEGER PRIMARY KEY,
    name                      TEXT,
    total_discount_percentage INTEGER
);

CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);

-- Dates Steam has published (even with zero rows), so we never report a day
-- before its data exists.
CREATE TABLE IF NOT EXISTS synced_dates (date TEXT PRIMARY KEY);

-- Wishlist actions per app and GMT day (GetAppWishlistReporting).
CREATE TABLE IF NOT EXISTS wishlist (
    appid     INTEGER NOT NULL,
    date      TEXT NOT NULL,   -- YYYY-MM-DD, GMT
    adds      INTEGER NOT NULL,
    deletes   INTEGER NOT NULL,
    purchases INTEGER NOT NULL,
    gifts     INTEGER NOT NULL,
    PRIMARY KEY (appid, date)
);

-- Discounts seen on the Steam store page, so a discount's real start and end
-- dates are known (not just the days that had discounted sales).
CREATE TABLE IF NOT EXISTS store_discounts (
    packageid  INTEGER NOT NULL,
    percent    INTEGER NOT NULL,
    first_seen TEXT NOT NULL,     -- YYYY-MM-DD, Pacific Time
    last_seen  TEXT NOT NULL,
    open       INTEGER NOT NULL,  -- 1 while the store still shows it
    PRIMARY KEY (packageid, first_seen)
);

-- App and package names, from the sales data (app_info / package_info).
CREATE TABLE IF NOT EXISTS names (
    kind TEXT NOT NULL,      -- 'app', 'package' or 'bundle'
    id   INTEGER NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (kind, id)
);

-- Telegram message IDs of sent messages, so a later message can reply to one.
CREATE TABLE IF NOT EXISTS message_ids (
    kind       TEXT NOT NULL,
    ref        TEXT NOT NULL,
    message_id INTEGER NOT NULL,
    PRIMARY KEY (kind, ref)
);

-- Totals from stores that only give running totals (itch.io…), one row per item and day.
CREATE TABLE IF NOT EXISTS store_totals (
    store  TEXT NOT NULL,   -- 'itch'
    item   TEXT NOT NULL,   -- the store's game ID
    date   TEXT NOT NULL,   -- YYYY-MM-DD, Pacific Time (the latest run that day)
    totals TEXT NOT NULL,   -- JSON: {"purchases": 212, "earnings": 604.0, ...}
    PRIMARY KEY (store, item, date)
);

CREATE TABLE IF NOT EXISTS sent_reports (
    kind    TEXT NOT NULL,   -- 'daily', 'summary', 'discount' or 'review'
    ref     TEXT NOT NULL,   -- date (#packages for a product), combined_discount_id or review ID
    sent_at TEXT NOT NULL,
    PRIMARY KEY (kind, ref)
);
"""

SALES_COLUMNS = [
    "date", "line_item_type", "primary_appid", "appid", "packageid", "bundleid",
    "platform", "country_code", "currency", "base_price", "sale_price",
    "combined_discount_id", "gross_units_sold", "gross_units_returned", "net_units_sold",
    "gross_sales_usd", "gross_returns_usd", "net_tax_usd", "net_sales_usd",
]
_INT = {"primary_appid", "appid", "packageid", "bundleid", "base_price", "sale_price",
        "combined_discount_id", "gross_units_sold", "gross_units_returned", "net_units_sold"}
_FLOAT = {"gross_sales_usd", "gross_returns_usd", "net_tax_usd", "net_sales_usd"}


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def get_state(conn, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(conn, key: str, value: str) -> None:
    conn.execute("INSERT INTO state(key, value) VALUES(?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))


def _convert(col: str, v):
    if col in _INT:
        return int(v) if v not in (None, "") else 0
    if col in _FLOAT:
        return float(v) if v not in (None, "") else 0.0
    return v


def replace_date(conn, date: str, rows: list[dict]) -> None:
    """Steam may recalculate a date, so a re-synced date replaces what we had."""
    conn.execute("INSERT OR IGNORE INTO synced_dates(date) VALUES(?)", (date,))
    conn.execute("DELETE FROM sales WHERE date = ?", (date,))
    placeholders = ", ".join("?" for _ in SALES_COLUMNS)
    conn.executemany(
        f"INSERT INTO sales({', '.join(SALES_COLUMNS)}) VALUES({placeholders})",
        [[date if c == "date" else _convert(c, r.get(c)) for c in SALES_COLUMNS] for r in rows],
    )


def upsert_discounts(conn, discounts: dict[int, tuple[str, int]]) -> None:
    conn.executemany(
        "INSERT INTO discounts(combined_discount_id, name, total_discount_percentage) VALUES(?, ?, ?) "
        "ON CONFLICT(combined_discount_id) DO UPDATE SET name = excluded.name, "
        "total_discount_percentage = excluded.total_discount_percentage",
        [(i, n, p) for i, (n, p) in discounts.items()],
    )


def save_names(conn, page: dict) -> None:
    """Stores the app and package names that come with a GetDetailedSales page."""
    rows = [("app", int(a.get("appid", 0)), a.get("app_name")) for a in page.get("app_info") or []]
    rows += [("package", int(p.get("packageid", 0)), p.get("package_name"))
             for p in page.get("package_info") or []]
    rows += [("bundle", int(b.get("bundleid", 0)), b.get("bundle_name"))
             for b in page.get("bundle_info") or []]
    conn.executemany("INSERT OR REPLACE INTO names(kind, id, name) VALUES(?, ?, ?)",
                     [r for r in rows if r[1] and r[2]])


def get_name(conn, kind: str, id_: int) -> str | None:
    row = conn.execute("SELECT name FROM names WHERE kind = ? AND id = ?", (kind, id_)).fetchone()
    return row["name"] if row else None


def is_published(conn, date: str) -> bool:
    return conn.execute("SELECT 1 FROM synced_dates WHERE date = ?", (date,)).fetchone() is not None


def was_sent(conn, kind: str, ref: str) -> bool:
    return conn.execute("SELECT 1 FROM sent_reports WHERE kind = ? AND ref = ?",
                        (kind, ref)).fetchone() is not None


def save_message_id(conn, kind: str, ref: str, message_id: int) -> None:
    conn.execute("INSERT OR REPLACE INTO message_ids(kind, ref, message_id) VALUES(?, ?, ?)",
                 (kind, ref, message_id))


def get_message_id(conn, kind: str, ref: str) -> int | None:
    row = conn.execute("SELECT message_id FROM message_ids WHERE kind = ? AND ref = ?", (kind, ref)).fetchone()
    return row["message_id"] if row else None


def mark_sent(conn, kind: str, ref: str) -> None:
    conn.execute("INSERT OR REPLACE INTO sent_reports(kind, ref, sent_at) VALUES(?, ?, ?)",
                 (kind, ref, datetime.now(timezone.utc).isoformat(timespec="seconds")))
    conn.commit()
