# Setup

[← Back to the README](../README.md)

macOS / Linux:

```bash
cd mr-crab
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml   # then edit it
```

Windows (Command Prompt or PowerShell, with Python 3.11+ from python.org):

```bat
cd mr-crab
py -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy config.example.toml config.toml
mkdir logs
```

On Windows, `requirements.txt` also installs `tzdata`, which gives Python the Pacific time zone. Use `.venv\Scripts\python.exe -X utf8` wherever these docs say `.venv/bin/python` (`-X utf8` lets the emoji print).

**Financial API key:** In Steamworks, go to Users & Permissions → Manage Groups → create a **Financial API Group**. The key is shown on the group's page. You can whitelist IPs there, but skip that if your home IP changes.

**Package and app IDs:** your app ID is in the store page's URL. Package IDs are in Steamworks (or in the store's `packagedetails` API).

**First run** (backfills your full history; may take a while):

```bash
.venv/bin/python -m mr_crab --dry-run
```

`--dry-run` prints instead of sending. The first real run skips summaries for discounts that ended in the past. Add `--report-past-discounts` if you want those too.

Other flags: `--date 2026-11-20` (report a specific day), `--force` (resend), `--no-sync` (use local data only, without asking Steam or itch.io), `--log FILE` (write the log to a file, kept small; `run.sh` uses it).

## Telegram

1. In Telegram, message **@BotFather** → `/newbot`. Pick a name and an obscure username (e.g. `my_sales_8271_bot`). Copy the token into `bot_token` in `config.toml`.
2. Open your new bot and press **Start**.
3. Get your chat ID and put it in `chat_id`:
   ```bash
   .venv/bin/python -m mr_crab --telegram-chat-id
   ```
4. Check it works:
   ```bash
   .venv/bin/python -m mr_crab --test-send
   ```

Until `bot_token` and `chat_id` are both filled in, messages are printed instead of sent (as with `--dry-run`).

The bot only ever sends to your `chat_id`, so anyone else who finds it and presses Start gets nothing. Keep the bot token secret (`config.toml` is git-ignored). Bot chats aren't end-to-end encrypted, so Telegram's servers can see the messages.
