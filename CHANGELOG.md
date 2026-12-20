# Changelog

## 1.1.2 (20/12/2026)

- The daily report no longer lists bundles. Their copies still count in Copies, and the weekly, monthly and yearly summaries still list them.

## 1.1.1 (20/12/2026)

- **Fix:** the Steam API key and Telegram bot token no longer appear in failure alerts or the log when Steam or Telegram is down or can't be reached. If you have an older "Mr Crab failed" alert or log with a long URL in it, delete it and consider replacing the key or token.
- **Retries:** a dropped connection or timeout to Steam is now retried, like Steam's own temporary errors.

## 1.1 (07/12/2026)

- **Quiet mode:** `quiet = true` under `[report]` shows each line as just its emoji and numbers ("💿 1,240 (+3)" instead of "Copies: 1,240 (+3)"), in the daily report, summaries and discount-ended messages.
- **Lined-up numbers:** without quiet mode, the numbers in each block now start at the same point, padded for Telegram on Android's font.
- **Minor rows:** `minor = ["wishlists"]` under `[report]` stops a change in those rows alone from sending a daily report. The next report shows their whole change since they were last shown, and milestones still send. Works for wishlists and itch.io's purchases, earnings, downloads, views and ratings.
- **Fix:** itch.io views (and free games' downloads) that changed while hidden are no longer dropped from the change shown in the next report.

## 1.0 (24/11/2026)

The first public version.

**Steam**
- Daily report: all-time copies, sales, refunds and wishlists, with the change since the last report, plus bundles and "Discount started today!".
- A separate block for each product you list, such as a soundtrack.
- Milestones as their own message (10, 20, 50, 100, …), with 🤩🤩 on really round numbers.
- Discount-ended messages: one per sale, with copies and sales per day, wishlist purchases, and a comparison with the last run of the same sale, sent as a reply to it.
- New user reviews in full, translated with MyMemory, with a link to the review on Steam.
- Optional weekly, monthly and yearly summaries.

**itch.io**
- Purchases, earnings, downloads and views in the daily report and summaries.
- Ratings and new comments, read from each game's public page.
- Views, and downloads of free games, only shown at milestones; settings to show every download or leave free games out.
- Works without Steam.

**General**
- Telegram delivery, printed to the console until the bot is set up or with `--dry-run`.
- Alerts when a run fails, or when itch.io stops working, and when it works again.
- Small rotating logs, and scheduling with launchd, cron or Windows Task Scheduler.
- `--version` prints the version.
