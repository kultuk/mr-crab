"""Entry point: python -m mr_crab [--config config.toml] [...]"""
from __future__ import annotations

import argparse
import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from dataclasses import replace
from datetime import date, timedelta

from . import __version__, db, report
from .config import Config, load_config
from .notify import ConsoleNotifier, Message, make_notifier, telegram_chat_ids
from .steam_api import SteamFinancialClient
from .stores import itch
from .sync import fill_missing_names, sync, sync_wishlist
from .translate import TranslationError, translate

# A message to send, its kind, and what to record once it's sent:
# [(ref to mark as sent, daily report whose totals to save, or None)].
Outgoing = tuple[Message, str, list[tuple[str, "report.DailyReport | None"]]]


LOG = logging.getLogger("mr_crab")
LOG_MAX_BYTES = 100_000  # per log file; 2 older files are kept, so about 300 KB in all


def log(m: str) -> None:
    LOG.info(m)


class _Stderr(logging.StreamHandler):
    """Writes to whatever sys.stderr is at the time (so redirecting it works)."""

    @property
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, _):
        pass


def setup_logging(log_file: str | None) -> None:
    """Log lines go to the terminal, or with --log to a file that's rotated at 100 KB."""
    for h in LOG.handlers:  # close the old log file first (Windows can't rotate an open file)
        h.close()
    LOG.handlers.clear()
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_file, maxBytes=LOG_MAX_BYTES, backupCount=2, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    else:
        handler = _Stderr()
        handler.setFormatter(logging.Formatter("%(message)s"))
    LOG.addHandler(handler)


def parse_args(argv):
    p = argparse.ArgumentParser(description="Mr Crab: daily sales reports")
    p.add_argument("--version", action="version", version=f"Mr Crab {__version__}")
    p.add_argument("--config", default="config.toml")
    p.add_argument("--date", type=date.fromisoformat,
                   help="Report day (YYYY-MM-DD, Pacific Time). Default: yesterday.")
    p.add_argument("--dry-run", action="store_true",
                   help="Print the messages instead of sending them; nothing is marked as sent.")
    p.add_argument("--no-sync", action="store_true", help="Skip the Steam sync, use local data only.")
    p.add_argument("--force", action="store_true", help="Resend the daily report even if already sent.")
    p.add_argument("--report-past-discounts", action="store_true",
                   help="On the first run, also send summaries for discounts that ended before now.")
    p.add_argument("--telegram-chat-id", action="store_true",
                   help="Print your Telegram chat ID (press Start in your bot first), then exit.")
    p.add_argument("--test-send", action="store_true",
                   help="Send a test message to Telegram (printed if no bot is set up), then exit.")
    p.add_argument("--log", metavar="FILE",
                   help="Write log lines to FILE (kept small: rotated at 100 KB) instead of the terminal.")
    return p.parse_args(argv)


def print_telegram_chat_ids(cfg: Config) -> None:
    token = cfg.notify.get("telegram", {}).get("bot_token", "")
    if not token or token.startswith("YOUR_"):
        raise SystemExit("Put bot_token in [notify.telegram] first.")
    chats = telegram_chat_ids(token)
    if not chats:
        raise SystemExit("No chats found. Open your bot in Telegram, press Start "
                         "(or send it any message), then run this again.")
    for chat_id, name in chats:
        print(f"{chat_id}  {name}")


def resolve_names_and_icons(cfg: Config, conn, client, apps: list[int]) -> None:
    """Fills in names and icons left out of config.toml (from the sales data / defaults)."""
    if client:
        fill_missing_names(conn, client, [] if cfg.title else apps,
                           [i for p in cfg.products if not p.name for i in p.package_ids], log,
                           bundleids=[r[0] for r in conn.execute(
                               "SELECT DISTINCT bundleid FROM sales WHERE bundleid != 0")])
    if not cfg.title:
        cfg.title = " + ".join(n for n in (db.get_name(conn, "app", a) for a in apps) if n) or "Steam sales"
    for p in cfg.products:
        if not p.name:
            p.name = (" + ".join(n for n in (db.get_name(conn, "package", i) for i in p.package_ids) if n)
                      or f"Package {', '.join(map(str, p.package_ids))}")
    # Default icons: 🎮 for the game, 🎵 for a product named like a soundtrack.
    if cfg.icon is None:
        cfg.icon = "🎮"
    for p in cfg.products:
        if p.icon is None:
            p.icon = "🎵" if "soundtrack" in p.name.lower() else ""


def daily_messages(cfg: Config, conn, args, day: date, apps: list[int], store_discount,
                   items: list = (), steam: bool = True) -> list[Outgoing]:
    """The day's report: one message with a block per product (or nothing if nothing changed).

    With Steam, it waits until Steam has published `day`. Without Steam, the other
    stores' totals are taken now, so it goes out on the day's first run.
    """
    if steam and not args.force and not db.is_published(conn, day.isoformat()):
        log(f"Steam hasn't published data for {day} yet; daily report not sent "
            "(this run is safe to repeat later).")
        return []
    product_pkgs = [i for p in cfg.products for i in p.package_ids]
    # (title, icon, packages, packages to leave out, sent ref, apps for wishlists)
    blocks = []
    if steam:
        blocks = [(cfg.title, cfg.icon, [], product_pkgs, day.isoformat(), apps)]
        blocks += [(p.name, p.icon, p.package_ids, [], f"{day.isoformat()}#{report.snapshot_key(p.package_ids)}", [])
                   for p in cfg.products]
    built = []
    for title, icon, package_ids, exclude, ref, wishlist_apps in blocks:
        if not args.force and db.was_sent(conn, "daily", ref):
            continue
        r = report.build_daily(conn, day, cfg.app_ids, cfg.include_microtxn, package_ids, title, exclude,
                               icon, wishlist_apps)
        r.minor = frozenset(cfg.minor)
        if store_discount:  # spot a new discount on the Steam store page
            report.check_store_discount(
                conn, r, report.report_packages(conn, package_ids, exclude, cfg.app_ids), store_discount)
        built.append((ref, r))
    for item in items:  # other stores (itch.io…): their totals, compared with the last report
        ref = f"{day.isoformat()}#{item.key}"
        if args.force or not db.was_sent(conn, "daily", ref):
            built.append((ref, report.TotalsReport.build(conn, item)))
    if not built:
        return []
    reports = [r for _, r in built]
    if not any(report.has_changes(r) for r in reports):
        # Nothing changed since the last report (or only minor rows): don't send, but count
        # it as done. Minor rows keep their last reported number, so nothing is lost.
        log(f"No changes since the last report; daily report for {day} not sent.")
        if not args.dry_run:
            for ref, r in built:
                db.mark_sent(conn, "daily", ref)
                report.save_daily_snapshot(conn, r, shown=False)
        return []
    since = report.report_period_start(conn, day)  # a missed day: show the whole period
    out = [(Message("daily", report.format_dailies(day, reports, since, cfg.quiet)), "daily", built)]
    reached = report.format_milestones(reports)  # recorded with the daily report's totals
    if reached:
        out.append((Message("milestone", reached), "milestone", []))
    return out


def summary_messages(cfg: Config, conn, day: date, apps: list[int], items: list = (),
                     steam: bool = True) -> list[Outgoing]:
    """A summary of the latest finished week / month / year, once each, if turned on.

    With Steam, `day` is the report day and a period waits until Steam has published
    its last day. Without Steam, `day` is today and a period is due once it's over.
    """
    out: list[Outgoing] = []
    due = []  # (kind, start, end) of the summaries to send now
    for kind in ("weekly", "monthly", "yearly"):
        if getattr(cfg, kind):
            start, end = report.last_period(kind, day if steam else day - timedelta(days=1))
            if not db.was_sent(conn, "summary", f"{kind}:{start.isoformat()}") \
                    and (not steam or db.is_published(conn, end.isoformat())):
                due.append((kind, start, end))
    if not due:
        return out
    products = [(p.name, p.icon, p.package_ids) for p in cfg.products]
    discounts = report.all_discounts(conn, cfg.app_ids, cfg.include_microtxn, (cfg.title, cfg.icon),
                                     products) if steam else []
    product_pkgs = [i for p in cfg.products for i in p.package_ids]
    for kind, start, end in due:
        ref = f"{kind}:{start.isoformat()}"
        shown = [] if kind == "yearly" else discounts  # a year has too many to list
        reports = []
        if steam:
            reports = [report.build_period(conn, start, end, cfg.app_ids, cfg.include_microtxn, [], cfg.title,
                                           product_pkgs, cfg.icon, apps, shown)]
            reports += [report.build_period(conn, start, end, cfg.app_ids, cfg.include_microtxn, p.package_ids,
                                            p.name, [], p.icon, [], shown) for p in cfg.products]
        more = [b for b in (report.period_block(conn, i, start, end, cfg.quiet) for i in items) if b]
        if not reports and not more:  # nothing to show yet (e.g. totals saved only since mid-period)
            continue
        text = report.format_period(report.period_heading(kind, start, end), reports, more, cfg.quiet)
        out.append((Message("summary", text), "summary", [(ref, None)]))
    return out


def discount_messages(cfg: Config, conn, args, day: date, first_run: bool, store_discount,
                      apps: list[int] = ()) -> list[Outgoing]:
    """One message per sale that has ended since the last run."""
    sent_ids = {int(r[0]) for r in conn.execute("SELECT ref FROM sent_reports WHERE kind = 'discount'")}
    groups = report.ended_discount_groups(
        conn, day, cfg.grace_days, cfg.app_ids, cfg.include_microtxn, (cfg.title, cfg.icon),
        [(p.name, p.icon, p.package_ids) for p in cfg.products], sent_ids,
        store_discount=store_discount, same_discounts=cfg.same_discounts, wishlist_appids=apps)
    # discount_id -1 is the "No sales" placeholder for the main product: nothing to mark.
    refs = [[(str(s.discount_id), None) for s in g if s.discount_id >= 0] for g in groups]
    if first_run and not args.report_past_discounts and not args.dry_run:
        for g in refs:  # don't flood you with every discount from your history
            for ref, _ in g:
                db.mark_sent(conn, "discount", ref)
        if groups:
            log(f"First run: skipped {len(groups)} past discount summaries "
                "(use --report-past-discounts to send them).")
        return []
    out = []
    for g, r in zip(groups, refs):
        # Reply to the message about the previous run of this sale, if it was sent.
        reply_to = next((m for s in g if s.previous
                         for m in [db.get_message_id(conn, "discount", str(s.previous.discount_id))] if m), None)
        out.append((Message("discount", report.format_discount_group(g, cfg.quiet), reply_to), "discount", r))
    return out


def review_messages(cfg: Config, conn, client, apps: list[int], translator) -> tuple[list[Outgoing], dict]:
    """New user reviews of each game, one message each (oldest first).

    Also returns {watermark key: newest review time seen}, saved once the messages are sent.
    """
    out: list[Outgoing] = []
    marks: dict[str, int] = {}
    for app in apps:
        reviews = client.get_recent_reviews(app)
        if reviews is None:
            continue
        wm_key = f"review_watermark:{app}"
        marks[wm_key] = max((int(r.get("timestamp_created", 0)) for r in reviews), default=0)
        wm = db.get_state(conn, wm_key)
        if wm is None:  # first time: remember where we are, don't send old reviews
            log(f"Reviews ({app}): noted the latest review; new ones will be sent from now on.")
            continue
        new = [r for r in reviews if int(r.get("timestamp_created", 0)) > int(wm)
               and not db.was_sent(conn, "review", str(r.get("recommendationid")))]
        for r in sorted(new, key=lambda r: int(r.get("timestamp_created", 0))):
            ref = [(str(r.get("recommendationid")), None)]
            link = report.review_url(r, app)
            text = str(r.get("review", "")).strip()
            try:
                tr = translator(text, str(r.get("language", "")), cfg.translate_reviews_to) \
                    if cfg.translate_reviews_to else None
            except TranslationError as e:
                # Say so, then the untranslated text as a message of its own.
                log(f"Couldn't translate review {ref[0][0]}: {e}")
                out.append((Message("review", report.format_review(r, cfg.title, cfg.icon, failed=True),
                                    link=link), "review", []))
                out.append((Message("review", text), "review", ref))
                continue
            out.append((Message("review", report.format_review(r, cfg.title, cfg.icon, tr), link=link),
                        "review", ref))
    return out, marks


def comment_messages(conn, items: list) -> tuple[list[Outgoing], dict]:
    """New comments on the other stores' game pages, one message each (oldest first).

    Comments already there the first time a game is seen aren't sent. Also returns
    {watermark key: newest comment ID seen}, saved once the messages are sent.
    """
    out: list[Outgoing] = []
    marks: dict[str, int] = {}
    for item in items:
        if not item.comments:
            continue
        wm_key = f"comment_watermark:{item.key}"
        marks[wm_key] = max(c.id for c in item.comments)
        wm = db.get_state(conn, wm_key)
        if wm is None:  # first time: remember where we are, don't send old comments
            continue
        new = [c for c in item.comments if c.id > int(wm) and not db.was_sent(conn, "comment", str(c.id))]
        for c in sorted(new, key=lambda c: c.id):
            text = f"💬 New comment\n\n{report.label(item.icon, item.title)}\n{c.author} · " \
                   f"{c.posted.strftime('%d/%m/%Y')}\n\n{c.text}"
            out.append((Message("comment", text, link=c.url, link_text="🔗 Open on itch.io"),
                        "comment", [(str(c.id), None)]))
    return out, marks


def main(argv=None, client=None, today=None, translator=translate, itch_client=None) -> int:
    args = parse_args(argv)
    setup_logging(args.log)
    if args.log:
        log("Run started.")
    cfg = load_config(args.config)

    if args.telegram_chat_id:
        print_telegram_chat_ids(cfg)
        return 0
    if args.test_send:
        make_notifier(cfg.notify).send(Message("daily", "✅ Mr Crab is connected."))
        log("Test message sent.")
        return 0

    try:
        run(args, cfg, client, today, translator, itch_client)
    except Exception as e:  # a failed run: tell you on Telegram (once per error)
        alert_failure(cfg, args, e)
        return 1
    alert_recovery(cfg, args)
    return 0


def alert_failure(cfg: Config, args, error: Exception) -> None:
    """Logs the error and sends "⚠️ … failed", unless the last alert was for the same error."""
    log(traceback.format_exc())
    if args.dry_run:
        return
    text = str(error) or type(error).__name__
    try:
        conn = db.connect(cfg.db_path)
        last = db.get_state(conn, "last_error")
    except Exception:  # the database itself may be the problem: alert anyway
        conn, last = None, None
    try:
        if last == text:
            log("Same error as the last alert; not alerting again.")
            return
        try:
            make_notifier(cfg.notify).send(Message("alert", f"⚠️ Mr Crab failed\n{text}"))
        except Exception as e:  # e.g. Telegram itself is unreachable
            log(f"Couldn't send the failure alert: {e}")
            return
        if conn:
            db.set_state(conn, "last_error", text)
            conn.commit()
    finally:
        if conn:
            conn.close()


def alert_recovery(cfg: Config, args) -> None:
    """After a failure was alerted, a successful run sends "✅ … working again"."""
    if args.dry_run:
        return
    conn = db.connect(cfg.db_path)
    try:
        if db.get_state(conn, "last_error") is None:
            return
        try:
            make_notifier(cfg.notify).send(Message("alert", "✅ Mr Crab is working again."))
        except Exception as e:
            log(f"Couldn't send the recovery message: {e}")
            return
        conn.execute("DELETE FROM state WHERE key = 'last_error'")
        conn.commit()
    finally:
        conn.close()


def run(args, cfg: Config, client, today, translator, itch_client=None) -> None:
    """One run: sync, then send the daily report, ended discounts and new reviews."""
    conn = db.connect(cfg.db_path)
    try:
        _run(conn, args, cfg, client, today, translator, itch_client)
    finally:
        conn.close()  # Windows can't move or delete sales.db while it's open


def store_status(conn, args, store: str, name: str, error: Exception | None) -> list[Outgoing]:
    """An alert when a store stops working (once per error), and when it works again."""
    key = f"store_error:{store}"
    last = db.get_state(conn, key)
    if error is None:
        if last is None:
            return []
        if not args.dry_run:
            conn.execute("DELETE FROM state WHERE key = ?", (key,))
            conn.commit()
        return [(Message("alert", f"✅ {name} is working again."), "alert", [])]
    text = str(error) or type(error).__name__
    log(f"{name}: couldn't get totals: {text}")
    if last == text:
        return []
    if not args.dry_run:
        db.set_state(conn, key, text)
        conn.commit()
    return [(Message("alert", f"⚠️ {name} isn't working\n{text}"), "alert", [])]


def other_store_items(cfg: Config, conn, args, today, itch_client) -> tuple[list, list[Outgoing]]:
    """This run's totals from the other stores (saved for summaries), and any store alerts.

    A store that fails is left out of this run, with an alert; the rest still goes out.
    """
    items, alerts = [], []
    if cfg.itch_enabled and not args.no_sync:
        try:
            items += itch.store_items(itch_client or itch.ItchClient(cfg.itch_api_key),
                                      cfg.itch_game_ids, cfg.itch_icon, cfg.itch_quiet_free_downloads,
                                      cfg.itch_free_games)
            alerts += store_status(conn, args, "itch", "itch.io", None)
        except Exception as e:
            alerts += store_status(conn, args, "itch", "itch.io", e)
    for item in items:  # minor measures: a change in them alone doesn't send a report
        item.measures = [replace(m, quiet=True) if m.key in cfg.minor else m for m in item.measures]
    if items:
        report.record_totals(conn, items, today or report.today())
    return items, alerts


def _run(conn, args, cfg: Config, client, today, translator, itch_client=None) -> None:
    steam = cfg.steam_enabled  # Steam is optional; at least one store has to be set up
    if not steam and not cfg.itch_enabled:
        raise SystemExit("Set up at least one store in config.toml: [steam] financial_api_key "
                         "or [itch] api_key.")
    if not steam:
        client = None
    first_run = db.get_state(conn, "highwatermark") is None
    if steam and not args.no_sync:
        client = client or SteamFinancialClient(cfg.require_api_key(), cfg.include_view_grants)
        sync(conn, client, log)
    # Your games: app_id from config.toml if set, otherwise every game in the sales data.
    apps = (cfg.app_ids or report.account_apps(conn)) if steam else []
    resolve_names_and_icons(cfg, conn, client, apps)
    if steam and not args.no_sync:
        for app in apps:
            try:
                sync_wishlist(conn, client, app, log)
            except Exception as e:  # e.g. the key can't read wishlists: still send the report
                log(f"Wishlists ({app}): couldn't sync: {e}")

    # Steam reports yesterday (its Pacific-Time day); other stores' totals are as of today.
    day = args.date or (report.default_report_date() if steam else report.today())
    notifier = ConsoleNotifier() if args.dry_run else make_notifier(cfg.notify)

    store_discount = None
    if client:  # the Steam store page's live discounts, asked once per package per run
        cache: dict[int, int | None] = {}

        def store_discount(p: int) -> int | None:
            if p not in cache:
                cache[p] = client.get_store_discount(p)
            return cache[p]
        product_pkgs = [i for p in cfg.products for i in p.package_ids]
        report.record_store_discounts(
            conn, sorted(set(report.report_packages(conn, [], product_pkgs, cfg.app_ids) + product_pkgs)),
            store_discount, today or report.today())

    items, outgoing = other_store_items(cfg, conn, args, today, itch_client)
    if cfg.daily:
        outgoing += daily_messages(cfg, conn, args, day, apps, store_discount, items, steam)
    outgoing += summary_messages(cfg, conn, day, apps, items, steam)
    if steam:
        outgoing += discount_messages(cfg, conn, args, day, first_run, store_discount, apps)
    review_marks: dict = {}
    if client:
        reviews, review_marks = review_messages(cfg, conn, client, apps, translator)
        outgoing += reviews
    comments, comment_marks = comment_messages(conn, items)
    outgoing += comments
    review_marks.update(comment_marks)  # saved the same way once the messages are sent

    if not outgoing:
        log("Nothing new to send.")
    for msg, kind, refs in outgoing:
        message_id = notifier.send(msg)
        if not args.dry_run:
            for ref, daily in refs:
                if message_id:
                    db.save_message_id(conn, kind, ref, message_id)
                db.mark_sent(conn, kind, ref)
                if daily:
                    report.save_daily_snapshot(conn, daily)
    if not args.dry_run:
        for wm_key, newest in review_marks.items():
            db.set_state(conn, wm_key, str(max(newest, int(db.get_state(conn, wm_key) or 0))))
        conn.commit()


if __name__ == "__main__":
    sys.exit(main())
