"""Queries over the synced sales and wishlist data, and Steam's Pacific-Time day."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


PACIFIC = ZoneInfo("America/Los_Angeles")  # Steam's reporting day


def today() -> date:
    return datetime.now(PACIFIC).date()


def default_report_date() -> date:
    return today() - timedelta(days=1)


def _filter(app_ids: list[int], include_microtxn: bool,
            package_ids: list[int] = (), exclude_package_ids: list[int] = ()) -> tuple[str, list]:
    sql, params = [], []
    if app_ids:
        sql.append(f"primary_appid IN ({', '.join('?' for _ in app_ids)})")
        params += app_ids
    if package_ids:
        sql.append(f"packageid IN ({', '.join('?' for _ in package_ids)})")
        params += list(package_ids)
    if exclude_package_ids:
        sql.append(f"packageid NOT IN ({', '.join('?' for _ in exclude_package_ids)})")
        params += list(exclude_package_ids)
    if not include_microtxn:
        sql.append("line_item_type = 'Package'")
    return (" AND " + " AND ".join(sql)) if sql else "", params


def _totals_through(conn, day: date, where: str, params: list) -> tuple[int, float, int, float]:
    # Steam reports returned units as negative numbers; ABS keeps either sign working.
    row = conn.execute(
        f"SELECT COALESCE(SUM(net_units_sold), 0) AS u, COALESCE(SUM(net_sales_usd), 0) AS r, "
        f"COALESCE(SUM(ABS(gross_units_returned)), 0) AS f, "
        f"COALESCE(SUM(ABS(gross_returns_usd)), 0) AS fr "
        f"FROM sales WHERE date <= ?{where}", [day.isoformat(), *params]).fetchone()
    return int(row["u"]), float(row["r"]), int(row["f"]), float(row["fr"])


def _bundles_through(conn, day: date, where: str, params: list) -> dict[int, int]:
    """Copies sold in each bundle (after refunds) through `day`."""
    rows = conn.execute(
        f"SELECT bundleid, SUM(net_units_sold) FROM sales WHERE date <= ? AND bundleid != 0{where} "
        f"GROUP BY bundleid", [day.isoformat(), *params]).fetchall()
    return {int(b): int(u) for b, u in rows}


def _bundle_diff(now: dict[int, int], before: dict[int, int], names: dict) -> list[tuple[str, int]]:
    """(bundle name, copies) for bundles whose copies changed between two totals, most first."""
    out = [(names.get(b) or f"Bundle {b}", now.get(b, 0) - before.get(b, 0)) for b in set(now) | set(before)]
    return sorted([c for c in out if c[1]], key=lambda c: (-c[1], c[0]))


def _wishlists_through(conn, appids: list[int], day: date) -> int:
    """Outstanding wishlists at the end of `day`, over `appids`: adds minus deletes, purchases and gifts."""
    marks = ", ".join("?" for _ in appids)
    row = conn.execute(
        f"SELECT COALESCE(SUM(adds - deletes - purchases - gifts), 0) FROM wishlist "
        f"WHERE appid IN ({marks}) AND date <= ?", [*appids, day.isoformat()]).fetchone()
    return int(row[0])


def wishlist_purchases(conn, appids: list[int], start: date, end: date) -> int:
    """Wishlisted copies bought from `start` to `end` (Steam's GMT days)."""
    if not appids:
        return 0
    marks = ", ".join("?" for _ in appids)
    row = conn.execute(f"SELECT COALESCE(SUM(purchases), 0) FROM wishlist WHERE appid IN ({marks}) "
                       f"AND date BETWEEN ? AND ?", [*appids, start.isoformat(), end.isoformat()]).fetchone()
    return int(row[0])


def account_apps(conn) -> list[int]:
    """Your games: every app with sold copies in the synced sales data."""
    rows = conn.execute("SELECT DISTINCT primary_appid FROM sales "
                        "WHERE primary_appid != 0 AND gross_units_sold > 0 ORDER BY 1").fetchall()
    return [r[0] for r in rows]


def report_packages(conn, package_ids: list[int], exclude_package_ids: list[int],
                    app_ids: list[int] = ()) -> list[int]:
    """A report's packages: its own, or (main report) every sold package of your
    games (`app_ids`, or all) that isn't in a product."""
    if package_ids:
        return list(package_ids)
    where, params = _filter(app_ids, True)
    rows = conn.execute(f"SELECT DISTINCT packageid FROM sales WHERE gross_units_sold > 0{where}",
                        params).fetchall()
    return [r[0] for r in rows if r[0] not in set(exclude_package_ids)]
