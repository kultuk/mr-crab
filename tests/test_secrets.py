"""The Steam key and bot token stay out of alerts and logs when requests fail."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

import helpers  # noqa: F401  (makes mr_crab importable)
from mr_crab.__main__ import main
from mr_crab.notify import telegram_chat_ids
from mr_crab.steam_api import SteamAPIError, SteamFinancialClient

KEY, TOKEN = "SECRETKEY", "123:SECRETTOKEN"


def response(url, status=200, body=b"{}", params=None):
    r = requests.Response()
    r.status_code, r._content = status, body
    r.url = requests.Request("GET", url, params=params).prepare().url
    return r


def unreachable(url, params=None, **kwargs):
    raise requests.ConnectionError(f"Max retries exceeded with url: {response(url, params=params).url}")


def down(url, params=None, **kwargs):
    return response(url, 503, params=params)


class SecretsTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch("mr_crab.steam_api.time.sleep")
        self.sleep = p.start()
        self.addCleanup(p.stop)

    def failed_run(self, steam, telegram):
        """Runs with real clients over fake connections; returns (alert texts, log)."""
        folder = Path(tempfile.mkdtemp())
        (folder / "config.toml").write_text(
            f'[steam]\nfinancial_api_key = "{KEY}"\n'
            f'[notify.telegram]\nbot_token = "{TOKEN}"\nchat_id = "1"\n')
        err = io.StringIO()
        with mock.patch.object(requests.Session, "get", side_effect=steam), \
                mock.patch("requests.post", side_effect=telegram) as post, \
                contextlib.redirect_stderr(err):
            self.assertEqual(main(["--config", str(folder / "config.toml")]), 1)
        return [c.kwargs["json"]["text"] for c in post.call_args_list], err.getvalue()

    def test_steam_failures_dont_show_the_key(self):
        for steam, expected in ((down, "503 from Steam"), (unreachable, "Couldn't reach Steam")):
            with self.subTest(expected):
                alerts, log = self.failed_run(steam, lambda url, **k: response(url))
                self.assertEqual(len(alerts), 1)
                self.assertIn(expected, alerts[0])
                self.assertIn(expected, log)
                self.assertNotIn(KEY, alerts[0] + log)

    def test_telegram_failure_doesnt_show_the_token(self):
        _, log = self.failed_run(down, unreachable)
        self.assertIn("Couldn't reach Telegram", log)
        self.assertNotIn(TOKEN, log)

    def test_chat_id_lookup_doesnt_show_the_token(self):
        for get in (down, unreachable):
            with self.subTest(get.__name__), mock.patch("requests.get", side_effect=get):
                with self.assertRaises(RuntimeError) as e:
                    telegram_chat_ids(TOKEN)
                self.assertNotIn(TOKEN, str(e.exception))
                self.assertTrue(e.exception.__suppress_context__ or e.exception.__context__ is None)

    def test_dropped_connection_is_retried(self):
        session = mock.Mock()
        session.get.side_effect = [requests.ConnectionError(), requests.Timeout(),
                                   response("https://x", body=b'{"response": {"dates": ["2026/11/22"]}}')]
        self.assertEqual(SteamFinancialClient(KEY, session=session).get_changed_dates("0")[0], ["2026/11/22"])

    def test_gives_up_after_four_tries(self):
        session = mock.Mock()
        session.get.side_effect = requests.ConnectionError()
        with self.assertRaises(SteamAPIError):
            SteamFinancialClient(KEY, session=session).get_changed_dates("0")
        self.assertEqual(session.get.call_count, 4)
        self.assertEqual(self.sleep.call_count, 3)


if __name__ == "__main__":
    unittest.main()
