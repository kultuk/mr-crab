# Mr Crab 🦀

Daily reports on your game's sales, discounts and reviews on Steam (and itch.io), sent privately to you on Telegram.

## TL;DR

You need: Python 3.11+, a **Telegram bot** (token + your chat ID), and at least one store: a Steamworks **Financial API key** and/or an **itch.io API key**. Steps 1 and 4 below cover Steam; for itch.io only, skip the Steam key and see [itch.io](docs/itch.md).

1. **Get the key.** Steamworks → Users & Permissions → Manage Groups → create a **Financial API Group**; the key is on its page.
2. **Make a bot.** In Telegram, message **@BotFather** → `/newbot` → copy the token. Open your new bot and press **Start**.
3. **Install:**
   ```bash
   git clone https://github.com/<you>/mr-crab.git
   cd mr-crab
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   cp config.example.toml config.toml
   ```
4. **Fill in `config.toml`:**
   - `financial_api_key` under `[steam]`
   - `bot_token` under `[notify.telegram]`
   - `chat_id`: run `.venv/bin/python -m mr_crab --telegram-chat-id` and paste the number it prints
   - Optional, under `[steam]`: `app_id`, your game's app ID or a list of them (`app_id = [123456, 234567]`). Only needed for an **unreleased game** (no sales yet, so it can't be found automatically) or to report on specific games only.
   - Optional, under `[report]`: `title` and `icon`. Without a `title`, the game's name comes from your sales data; without an `icon`, it's 🎮 (`icon = ""` for none). Edit or delete the example `[[report.product]]` (a soundtrack with a placeholder package ID).
   - Optional, under `[itch]`: `api_key` from itch.io → Settings → API keys, to add your itch.io games (see [itch.io](docs/itch.md)).

   Your config should look like this (everything else in `config.example.toml` can stay as it is):

   ```toml
   [steam]
   financial_api_key = "0123456789ABCDEF0123456789ABCDEF"
   # app_id = 123456             # optional: one app ID, or a list like [123456, 234567]

   [report]
   # monthly = true               # optional summaries; also weekly and yearly (daily is on by default)
   # title = "My Steam Game"      # optional; default: your game's name from the sales data
   # icon = "🎮"                  # optional; default 🎮, "" for none

   [[report.product]]             # optional: a separate block for the soundtrack
   package_ids = [1234567]
   # name = "My Steam Game Soundtrack"  # optional; default: the package's name
   # icon = "🎵"                  # optional; default 🎵 if the name includes "soundtrack"

   [itch]                         # optional: itch.io
   # api_key = "your-itch-api-key"

   [notify.telegram]
   bot_token = "1234567890:AAExampleExampleExampleExampleExa"
   chat_id = "123456789"
   ```

5. **Run it once:**
   ```bash
   .venv/bin/python -m mr_crab --test-send   # checks Telegram
   .venv/bin/python -m mr_crab --dry-run     # downloads your history, prints instead of sending
   .venv/bin/python -m mr_crab               # sends yesterday's report
   ```

On Windows, see [Setup](docs/setup.md) for the equivalent commands. To run it every day, see [Scheduling](docs/scheduling.md).

## What you get

A daily report on Telegram, like this:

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

More about each message (milestones, summaries, discounts, reviews, alerts) is in [The messages](docs/messages.md).

## Docs

- [The messages](docs/messages.md): the daily report, quiet mode, milestones, weekly/monthly/yearly summaries, discount-ended messages, new reviews and failure alerts
- [itch.io](docs/itch.md): adding your itch.io games, ratings and comments
- [Setup](docs/setup.md): installing on macOS, Linux and Windows, the Steam key, first run, command-line flags and Telegram
- [Scheduling](docs/scheduling.md): running it every day with launchd, cron or Task Scheduler, and the logs
- [How it works and your data](docs/data.md): how syncing works and what's kept in `sales.db`
- [Changelog](CHANGELOG.md): what changed in each version

## Tests

```bash
.venv/bin/python -m unittest discover tests
```

The tests use fake Steam and itch.io clients (`tests/helpers.py`) and are split by area: `test_daily.py`, `test_summaries.py`, `test_discounts.py`, `test_reviews.py`, `test_itch.py`, `test_format.py`, `test_secrets.py` and `test_cli.py`.

On GitHub they run automatically on every push (`.github/workflows/tests.yml`), on Linux and Windows with Python 3.11 (the oldest supported version). They need no keys or secrets.

## License

[MIT](LICENSE): free to use, change and share. Not affiliated with Valve, itch.io or Telegram.
