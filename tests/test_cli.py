"""Settings, Telegram vs console, failure alerts and logging."""
import contextlib
import io
from unittest import mock

from mr_crab.__main__ import main
from helpers import FakeClient, plain, row, ReportTestCase


class CliTest(ReportTestCase):
    def test_version(self):
        from mr_crab import __version__
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            main(["--version"])
        self.assertEqual(out.getvalue(), f"Mr Crab {__version__}\n")

    def test_telegram_link_and_escaping(self):
        from mr_crab.notify import Message, TelegramNotifier
        with mock.patch("mr_crab.notify.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"result": {"message_id": 5}}
            TelegramNotifier("t", 1).send(Message("review", "I <3 this & that", link="https://x.test/r/1/"))
            body = post.call_args.kwargs["json"]
            self.assertEqual(body["text"], 'I &lt;3 this &amp; that\n\n<a href="https://x.test/r/1/">🔗 Open on Steam</a>')
            self.assertEqual(body["parse_mode"], "HTML")
            self.assertEqual(body["link_preview_options"], {"is_disabled": True})
            # A long review goes out in parts; the link is only on the last one.
            post.reset_mock()
            TelegramNotifier("t", 1).send(Message("review", "word " * 1000, link="https://x.test/r/1/"))
            texts = [c.kwargs["json"]["text"] for c in post.call_args_list]
            self.assertEqual(len(texts), 2)
            self.assertNotIn("Open on Steam", texts[0])
            self.assertTrue(texts[1].endswith('🔗 Open on Steam</a>'))
            self.assertTrue(all(len(t) <= 4096 + 40 for t in texts))  # 40: the link markup isn't counted


    def test_app_id_setting(self):
        from mr_crab.config import load_config
        cfg = self.dir / "config.toml"
        for value, expected in [("123", [123]), ("[123, 456]", [123, 456]), (None, [])]:
            cfg.write_text('[steam]\nfinancial_api_key = "x"\n'
                           + (f"app_id = {value}\n" if value else ""))
            self.assertEqual(load_config(cfg).app_ids, expected)

    def test_report_settings(self):
        from mr_crab.config import load_config
        cfg = self.dir / "config.toml"
        cfg.write_text('[steam]\nfinancial_api_key = "x"\n')
        c = load_config(cfg)
        self.assertEqual((c.daily, c.weekly, c.monthly, c.yearly), (True, False, False, False))
        cfg.write_text('[steam]\nfinancial_api_key = "x"\n[report]\ndaily = false\nmonthly = true\n')
        c = load_config(cfg)
        self.assertEqual((c.daily, c.weekly, c.monthly, c.yearly), (False, False, True, False))

    def test_telegram_only_when_set_up(self):
        from mr_crab.notify import ConsoleNotifier, TelegramNotifier, make_notifier
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertIsInstance(make_notifier({}), ConsoleNotifier)
        self.assertEqual(err.getvalue(), "Missing Telegram data - printing in console instead.\n")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertIsInstance(make_notifier({"telegram": {"bot_token": "YOUR_BOT_TOKEN", "chat_id": "1"}}),
                                  ConsoleNotifier)
            self.assertIsInstance(make_notifier({"telegram": {"bot_token": "123:abc", "chat_id": ""}}),
                                  ConsoleNotifier)
        self.assertIsInstance(make_notifier({"telegram": {"bot_token": "123:abc", "chat_id": 42}}), TelegramNotifier)

    def test_telegram_reply(self):
        from mr_crab.notify import Message, TelegramNotifier
        with mock.patch("mr_crab.notify.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"ok": True, "result": {"message_id": 77}}
            self.assertEqual(TelegramNotifier("t", 1).send(Message("discount", "hi", reply_to=12)), 77)
            body = post.call_args.kwargs["json"]
            self.assertEqual(body["reply_parameters"], {"message_id": 12, "allow_sending_without_reply": True})

    def test_failure_alerts(self):
        from mr_crab.steam_api import SteamAPIError

        def run(error=None):
            client = FakeClient({"2026/11/20": [row("2026/11/20", 2, 20)]})
            if error:
                def broken(hw):
                    raise SteamAPIError(error)
                client.get_changed_dates = broken
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = main(["--config", str(self.dir / "config.toml"), "--date", "2026-11-20"], client=client)
            return code, plain(out.getvalue())
        code, out = run("403 from Steam: check the Financial API key")
        self.assertEqual(code, 1)
        self.assertEqual(out, "⚠️ Mr Crab failed\n403 from Steam: check the Financial API key\n\n")
        self.assertEqual(run("403 from Steam: check the Financial API key")[1], "")  # same error: no repeat
        self.assertIn("⚠️ Mr Crab failed\nSteam is down", run("Steam is down")[1])  # a new error
        code, out = run()  # works again: the report, then "working again"
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("✅ Mr Crab is working again.\n\n"), out)
        self.assertNotIn("working again", run()[1])  # only once

    def test_log_file(self):
        from mr_crab import __main__ as cli
        log_file = self.dir / "logs" / "report.log"
        try:
            self.run_main({"2026/11/20": [row("2026/11/20", 2, 20)]}, "--date", "2026-11-20",
                          "--log", str(log_file))
            lines = log_file.read_text().splitlines()
            self.assertRegex(lines[0], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  Run started\.$")
            self.assertIn("Steam reports 1 changed date(s).", lines[1])
            # Rotation: past the size limit, the log moves to report.log.1 and a new one starts.
            with mock.patch.object(cli, "LOG_MAX_BYTES", 200):
                for _ in range(3):
                    self.run_main({}, "--date", "2026-11-20", "--log", str(log_file))
            self.assertTrue((self.dir / "logs" / "report.log.1").exists())
        finally:
            cli.setup_logging(None)
