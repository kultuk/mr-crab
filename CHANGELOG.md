# Changelog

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
