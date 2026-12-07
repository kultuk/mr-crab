# The messages

[← Back to the README](../README.md)

Every message Mr Crab sends, with what each line means. itch.io's blocks and comments are in [itch.io](itch.md).

## Daily report

One message a day for yesterday (Steam's Pacific-Time day), with a block per product:

```
22/11/2026

🎮 My Steam Game
Copies: 1,240 (+3)
Sales: $5,180 (+$12)
😢 Refunds: 1 (−$4)
❤️ Wishlists: 3,912 (+6)
🏷️ Discount started today! (−40%)
📦 Bundles: 2 Puzzle Pack, 1 Cozy Games Bundle

🎵 My Steam Game Soundtrack
Copies: 85 (+1)
Sales: $190 (+$2)

🕹️ My Steam Game on itch.io
Purchases: 212 (+2)
Earnings: $604 (+$8)
Downloads: 1,930 (+5)
Views: 18,402 (+64)
⭐ Rating: 4.8 (6 ratings, +2)
```

- **Totals are all-time,** through the report day. The number in brackets is the change since the last report sent, so late refunds and Steam's corrections to older days count too. It's left out when nothing changed.
- **Copies** = units sold minus refunds. A game with no copies yet (an unreleased game set in `app_id`) shows only its other lines, like wishlists.
- **Sales** = Steam's `net_sales_usd`: after refunds and taxes, *before* Valve's cut and any withholding tax. It is not your payout.
- **📦 Bundles** = copies sold in bundles since the last report, by bundle (already counted in Copies). "All from …" when all the new copies came from one bundle. Only shown when there were any; a bundle with the game and soundtrack counts in each block.
- **😢 Refunds** = copies refunded since the last report, and the amount refunded to buyers (Steam's `gross_returns_usd`, which includes tax). Only shown when there were refunds.
- **❤️ Wishlists** (your games, or those in `app_id`) = outstanding wishlists: adds − deletes − purchases − gifts, from Steam's `GetAppWishlistReporting` (GMT days). The first run downloads the whole history, one request per day.
- **🏷️ Discount started today!** appears when the Steam store shows a discount on that product that wasn't on at the last report (or a different %). The first report only records what's on.
- **Products:** the first block counts every package except those in a `[[report.product]]`, so a game + soundtrack bundle counts its game copy there and its soundtrack copy in the soundtrack block. Each block is named after the game or package in your sales data, unless you set `title` under `[report]` (or `name` in a product). Icons are optional: the game gets 🎮 and a product whose name includes "soundtrack" gets 🎵, unless you set `icon` under `[report]` or in the product (`icon = ""` for none).
- Numbers from 1 up are rounded to whole numbers (whole dollars); smaller amounts keep their decimals, like $0.45.
- **Lined-up numbers:** within a block, the numbers start at the same point. Telegram's font gives each letter its own width, so the labels are padded with a mix of normal and narrower spaces, measured for Telegram on Android (on iPhone, Mac or desktop they may be a little off). Long lines like bundles aren't lined up.
- If nothing changed in any block, no message is sent that day.
- **Minor rows:** to skip the report when only some rows changed, list them in `minor` under `[report]`, for example `minor = ["wishlists"]`. The change isn't lost: the next report that goes out shows all of it ("❤️ Wishlists: 3,918 (+6)" after three quiet days of +2), and a milestone still sends a report. It can list `wishlists`, and for itch.io `purchases`, `earnings`, `downloads`, `views` and `ratings`.
- **A missed day** (for example the computer was off) is included in the next report: the brackets cover everything since the last report, and the date line shows the period, like `21/11 - 22/11/2026`.

## Quiet mode

Set `quiet = true` under `[report]` for shorter messages: each line shows only its emoji and numbers. It applies to the daily report, summaries and discount-ended messages:

```
22/11/2026

🎮 My Steam Game
💿 1,240 (+3)
💵 $5,180 (+$12)
😢 1 (−$4)
❤️ 3,912 (+6)
🏷️ −40% started today
📦 2 Puzzle Pack, 1 Cozy Games Bundle

🕹️ My Steam Game on itch.io
🛍️ 212 (+2)
💵 $604 (+$8)
⬇️ 1,930 (+5)
👀 18,402 (+64)
⭐ 4.8 (6, +2)
```

💿 copies · 💵 sales or earnings · 🛍️ purchases · ⬇️ downloads · 👀 views · 🛒 bought from wishlists · ↔️ the last run of the same sale (copies, sales).

## Milestones

When copies, sales or wishlists reach a round number (on itch.io: purchases, earnings, downloads or views), a message of its own follows the daily report:

```
🎉 🎮 My Steam Game reached 1,000 copies and $5,000 in sales! 🤩🤩
```

Milestones are 1, 2 and 5 of each size, from 10: 10, 20, 50, 100, 200, 500, 1,000, 2,000, 5,000, and so on. A really round number (10, 100, 1,000, 10,000…) gets 🤩🤩 at the end. Each milestone is announced once, even if the number dips below it and passes it again.

## Weekly, monthly and yearly summaries

Optional: a look back at each finished week (Monday–Sunday), month or year, sent once it's over:

```
📅 October 2026

🎮 My Steam Game
Copies: 40
Sales: $162
😢 Refunds: 1 (−$8)
❤️ Wishlists: 3,912 (+32)
🛒 Bought from wishlists: 15
🏷️ Discounts: Steam Autumn Sale 2026 (−40%)
📦 Bundles: 15 Puzzle Pack, 2 Cozy Games Bundle

🎵 My Steam Game Soundtrack
Copies: 3
Sales: $5
```

- **🛒 Bought from wishlists** = wishlisted copies bought in the period (Steam's wishlist data, GMT days). Also shown in discount-ended messages, for the game.
- The numbers are for that period only. Refunds, discounts and bundles only appear when there were any; yearly summaries leave out discounts.
- Turn them on under `[report]`: `weekly = true`, `monthly = true`, `yearly = true` (all off by default). The daily report is on unless you set `daily = false`.
- Each summary is sent once, after Steam has published the period's last day. When you first turn one on, you get the latest finished period (e.g. last month).

## Discount ended

One message per sale, once every product's part of it has ended:

```
🏷️ Discount ended
Steam Winter Sale 2026
17/12 - 04/01

🎮 My Steam Game (−40%)
Copies: 120 (6/day)
Sales: $430 ($23/day)
🛒 Bought from wishlists: 64
↔️ Last sale was with 102 copies, $355

🎵 My Steam Game Soundtrack (−50%)
Copies: 4 (0.2/day)
Sales: $6 ($0.32/day)
↔️ Last sale was with 4 copies, $7
```

- **Ended** = the Steam store page no longer shows that discount, or shows a different %. If the store can't be reached: after `discount_end_grace_days` days without discounted sales. After 30 quiet days it always counts as ended.
- **Dates** are the days the store showed the discount (recorded on each run). For discounts from before the script ran, they're the first and last day with discounted sales.
- Steam gives each product its own discount in a sale, so discounts with the same name and overlapping dates are joined into one message.
- **The first product always has a block** ("No sales" if it sold nothing in that sale). Other products only appear if they had sales.
- **↔️** shows how the same product did in its previous discount of the same name, ignoring years and dates ("Steam Winter Sale 2026" after "Steam Winter Sale 2025", a weeklong deal after the previous weeklong deal). To link differently named events, list their names together in `same_discounts` under `[report]`. If the previous sale's message was sent on Telegram, the new one is sent as a reply to it, so you can tap through to it.

## New review

Each new user review of any of your games, in full, as its own message:

```
⭐ New review

🎮 My Steam Game
👍 · 21/11/2026
3 h played · German

Ein sehr schönes Puzzlespiel, aber manche Level sind zu schwer.

🌐 Translation:
A very nice puzzle game, but some levels are too difficult.

🔗 Open on Steam
```

- 👍 or 👎, the date, playtime when written, language, and "free copy" if the reviewer got it free.
- **🔗 Open on Steam** links to the review's page on Steam, where you can reply to it (signed in with your developer account).
- **Translation:** reviews not in `translate_reviews_to` (English by default; `""` turns it off) are translated with the free MyMemory API (about 5,000 characters a day). If that fails, the message ends with "🌐 Couldn't translate" and the original text follows as a separate message.
- Reviews that existed before the first run aren't sent. Telegram messages over 4,096 characters are split into parts.
- From Steam's public `IUserReviewsService/GetAppReviews`.

## When a run fails

If a run fails completely (for example the Steam key stops working, or Steam is down), you get:

```
⚠️ Mr Crab failed
403 from Steam: check the Financial API key and, if you set one, the key's IP whitelist.
```

The same error isn't alerted again on later runs. Once a run works again, you get "✅ Mr Crab is working again." Smaller problems, like a failed wishlist or review lookup, are only written to the log. itch.io problems get their own alert (see [itch.io](itch.md)). If Telegram itself can't be reached, the error is only in the log.
