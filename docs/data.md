# How it works and your data

[← Back to the README](../README.md)

## How it works

1. **Sync.** `GetChangedDatesForPartner` lists the dates Steam added or recalculated. Each of those dates is pulled with `GetDetailedSales` and replaces what's stored in `sales.db`, which keeps late refunds and corrections accurate. Wishlists are synced the same way.
2. **Store check.** Each run asks the public store API (`packagedetails`) for each product's live discount, and records it.
3. **Your games** are found automatically: every app with sold copies in your sales data (or the ones in `app_id`). Wishlists and reviews are followed for each of them.
4. **itch.io** (if set up): each run asks for your games' running totals and saves them, so changes and summaries can be worked out.
5. **Reports.** The daily report is only sent once Steam has published that date, so running too early does no harm. Every message is sent once (tracked in `sales.db`), so the job is safe to run several times a day.

## Your data (`sales.db`)

Everything the script remembers is in `sales.db`, next to `config.toml`. It's git-ignored and isn't backed up by the script, so include it in your own backups (Time Machine, a synced folder, …) if you want to keep it.

What's in it:

- **Can be downloaded again:** your sales and wishlist history. If the file is lost, the next run downloads everything from Steam again (this can take a while), and skips past discounts and reviews instead of sending them all.
- **Can't be downloaded again:** the totals of the last report sent (what the changes in brackets compare with), which messages were sent and their Telegram IDs (for replies to an earlier sale's message), the days the store showed each discount, the milestones already announced, and the itch.io totals saved on each run (itch.io keeps no history, so summaries need them).

To move to another computer, copy `config.toml` and `sales.db` into the new project folder.
