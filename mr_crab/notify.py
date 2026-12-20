"""Sends the messages to Telegram, or prints them (--dry-run, or no bot set up yet)."""
from __future__ import annotations

import html
import logging
from dataclasses import dataclass

import requests


@dataclass
class Message:
    kind: str                     # 'daily', 'milestone', 'summary', 'discount', 'review' or 'alert'
    text: str                     # full plain-text message
    reply_to: int | None = None   # Telegram message ID to send this as a reply to
    link: str | None = None       # shown at the end as `link_text`
    link_text: str = "🔗 Open on Steam"


def _telegram(method, url: str, **kwargs) -> requests.Response:
    """A Telegram request whose errors leave out the URL, because the bot token is part of it."""
    try:
        r = method(url, timeout=30, **kwargs)
    except requests.RequestException as e:
        raise RuntimeError(f"Couldn't reach Telegram ({type(e).__name__}).") from None
    if r.status_code >= 400:
        raise RuntimeError(f"Telegram error {r.status_code}: {r.text}")
    return r


class ConsoleNotifier:
    def send(self, msg: Message) -> None:
        print(msg.text + (f"\n\n{msg.link_text}: {msg.link}" if msg.link else "") + "\n")
        return None


class TelegramNotifier:
    """Private messages from your own bot. Setup: see README → Telegram."""

    def __init__(self, bot_token: str, chat_id: str | int):
        self.url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self.chat_id = chat_id

    LIMIT = 4096  # Telegram's maximum message length

    def send(self, msg: Message) -> int | None:
        """Sends the message; returns its Telegram message ID (the first part's, if split)."""
        first_id = None
        link = f'\n\n<a href="{html.escape(msg.link)}">{html.escape(msg.link_text)}</a>' if msg.link else ""
        parts = split_text(msg.text, self.LIMIT - len(msg.link_text) - 2)  # long reviews go out in parts
        for i, part in enumerate(parts):
            # Sent as HTML so the link can be short text; the message text itself is escaped.
            text = html.escape(part, quote=False) + (link if i == len(parts) - 1 else "")
            body = {"chat_id": self.chat_id, "text": text, "parse_mode": "HTML",
                    "link_preview_options": {"is_disabled": True}}  # no preview card under links
            if msg.reply_to and first_id is None:  # a reply still goes out if the old message is gone
                body["reply_parameters"] = {"message_id": msg.reply_to, "allow_sending_without_reply": True}
            r = _telegram(requests.post, self.url, json=body)
            if first_id is None:
                first_id = (r.json().get("result") or {}).get("message_id")
        return first_id


def split_text(text: str, limit: int) -> list[str]:
    """Splits text into parts of at most `limit` characters, at line breaks or spaces if possible."""
    parts = []
    while len(text) > limit:
        cut = max(text.rfind("\n", 0, limit), text.rfind(" ", 0, limit))
        cut = cut if cut > limit // 2 else limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return parts + [text] if text else parts


def telegram_chat_ids(bot_token: str) -> list[tuple[int, str]]:
    """Chats that recently messaged the bot, as (chat_id, name)."""
    r = _telegram(requests.get, f"https://api.telegram.org/bot{bot_token}/getUpdates")
    seen = {}
    for u in r.json().get("result", []):
        chat = (u.get("message") or u.get("my_chat_member") or {}).get("chat")
        if chat and chat.get("type") == "private":
            seen[chat["id"]] = " ".join(filter(None, [chat.get("first_name"), chat.get("last_name"),
                                                      f"@{chat['username']}" if chat.get("username") else None]))
    return list(seen.items())


def make_notifier(cfg: dict):
    """Telegram when [notify.telegram] has a bot_token and chat_id; otherwise print to the console."""
    opts = cfg.get("telegram", {})
    token, chat_id = str(opts.get("bot_token", "")), str(opts.get("chat_id", ""))
    if not token or not chat_id or token.startswith("YOUR_") or chat_id.startswith("YOUR_"):
        logging.getLogger("mr_crab").warning("Missing Telegram data - printing in console instead.")
        return ConsoleNotifier()
    return TelegramNotifier(token, chat_id)
