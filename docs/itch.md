# itch.io

[← Back to the README](../README.md)

Optional: add an API key under `[itch]` (from itch.io → Settings → API keys) and each published game gets a block in the [daily report](messages.md#daily-report). itch.io's API only gives running totals, so:

- The numbers in brackets are the change since the last report, as for Steam, taken when the script runs.
- The itch.io block only appears when something changed. A change in **views** alone doesn't count, unless views reached a milestone. When the block does show, the views' change covers everything since they were last shown. The same goes for **downloads of free games** (paid games show every download); set `quiet_free_downloads = false` under `[itch]` to show every download of free games too, or `free_games = false` to leave free games out altogether. To make other rows work this way, see [minor rows](messages.md#daily-report). (The first report after adding the key has nothing to compare with, so the block starts from the second.)
- **Earnings** are itch.io's figure in US dollars (other currencies are left out).
- **⭐ Rating** shows only when the game got new ratings since the last report, and that alone is enough to send the report. It comes from the game's public page (itch.io's API doesn't have it); if the page can't be read, that run just has no rating. Summaries show `⭐ New ratings: 2 (average 4.8)`. Written reviews on itch.io are only visible to you when signed in, so they aren't included.
- **💬 New comments** on a game's page are sent as their own messages, with the author, date, text and a `🔗 Open on itch.io` link. Your own replies are skipped, and comments already there when a game is first seen aren't sent. They're read from the public page, which shows the most recent comments.
- Totals are saved on every run, so weekly, monthly and yearly summaries include itch.io from the first full period after you add the key. Earlier periods can't be filled in.
- [Milestones](messages.md#milestones) work as for Steam, for purchases, earnings, downloads and views.
- If itch.io stops working (for example the API key was revoked), you get `⚠️ itch.io isn't working` with the error, once, and the rest of the report still goes out. When it works again: `✅ itch.io is working again.`
- **itch.io without Steam:** leave out the Steam key and the report covers itch.io alone. It goes out on the day's first run (dated today, since itch.io's totals are as of now), and summaries go out on the first run after the period ends. Discounts, reviews and wishlists are Steam-only.

New comment on itch.io:

```
💬 New comment

🕹️ My Steam Game on itch.io
Pat · 21/11/2026

So cute! More levels please

🔗 Open on itch.io
```
