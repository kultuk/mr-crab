"""The daily report: totals, changes, wishlists, bundles, refunds, milestones."""
import contextlib
from datetime import date
import io

from mr_crab import db
from mr_crab.__main__ import main
from helpers import FakeClient, plain, row, ReportTestCase


class DailyTest(ReportTestCase):
    def test_waits_for_unpublished_day(self):
        out = self.run_main({"2026/11/19": [row("2026/11/19", 4, 40)]}, "--date", "2026-11-20")
        self.assertEqual(out.strip(), "")
        out = self.run_main({"2026/11/20": [row("2026/11/20", 6, 60)]}, "--date", "2026-11-20")
        self.assertIn("Copies: 10 (+6)", out)
        self.assertNotIn("Refunds", out)  # no refunds, no refund row

        # Next day: a late refund for the 19th counts in the change since the last report.
        out = self.run_main({"2026/11/19": [row("2026/11/19", 4, 40, returned=1)],
                             "2026/11/21": [row("2026/11/21", 3, 30)]}, "--date", "2026-11-21")
        self.assertIn("Copies: 12 (+2)", out)  # 3 sold − 1 late refund
        self.assertIn("Sales: $130 (+$30)\n😢 Refunds: 1 (−$6)", out)

    def test_product_report(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[[report.product]]\nname = "Soundtrack"\npackage_ids = [333]\n')
        ost = dict(row("2026/11/20", 2, 6), packageid=333)
        out = self.run_main({"2026/11/19": [row("2026/11/19", 4, 40)],
                             "2026/11/20": [row("2026/11/20", 6, 60), ost]}, "--date", "2026-11-20")
        self.assertTrue(out.startswith("20/11/2026\n\n🎮 Steam sales\nCopies: 10 (+6)"), out)  # game only
        self.assertIn("\n\n🎵 Soundtrack\nCopies: 2 (+2)", out)
        self.assertEqual(out.count("20/11/2026"), 1)  # one message, date shown once
        self.assertIn("Sales: $6 (+$6)", out)

        # Each report keeps its own "since last report" baseline.
        ost2 = dict(row("2026/11/21", 1, 3), packageid=333)
        out = self.run_main({"2026/11/21": [ost2]}, "--date", "2026-11-21")
        self.assertTrue(out.startswith("21/11/2026\n\n🎮 Steam sales\nCopies: 10\nSales: $100\n"), out)  # no change, no brackets
        self.assertIn("🎵 Soundtrack\nCopies: 3 (+1)", out)

    def test_wishlist_line(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n')
        out = self.run_main({"2026/11/20": [row("2026/11/20", 6, 60)]}, "--date", "2026-11-20")
        # 19th: 10 − 1 − 2 = 7; 20th: 5 − 1 − 1 = 3 → 10 total, +3 that day
        self.assertIn("\n❤️ Wishlists: 10 (+3)\n", out)

    def test_discount_started(self):
        # First report: records what's on the store, announces nothing.
        out = self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20",
                            store={222: 0})
        self.assertNotIn("Discount started", out)
        # Next day a discount is on: announced once.
        out = self.run_main({"2026/11/21": [row("2026/11/21", 3, 18, discount=7)]},
                            "--date", "2026-11-21", store={222: 40})
        self.assertIn("\n🏷️ Discount started today! (−40%)\n", out)
        out = self.run_main({"2026/11/22": [row("2026/11/22", 2, 12, discount=7)]},
                            "--date", "2026-11-22", store={222: 40})
        self.assertNotIn("Discount started", out)
        # A different discount right after: that's a new one.
        out = self.run_main({"2026/11/23": [row("2026/11/23", 2, 12)]}, "--date", "2026-11-23",
                            store={222: 50})
        self.assertIn("🏷️ Discount started today! (−50%)", out)

    def test_no_changes_no_message(self):
        # (The fake client's wishlist activity is on the 19th and 20th only.)
        self.run_main({"2026/11/21": [row("2026/11/21", 4, 40)]}, "--date", "2026-11-21")
        out = self.run_main({"2026/11/22": []}, "--date", "2026-11-22")  # no sales that day
        self.assertEqual(out.strip(), "")
        self.assertEqual(self.run_main({}, "--date", "2026-11-22").strip(), "")  # not retried
        # One change anywhere sends the whole message again.
        out = self.run_main({"2026/11/23": [row("2026/11/23", 1, 10)]}, "--date", "2026-11-23")
        self.assertIn("Copies: 5 (+1)", out)

    def test_app_id_for_unreleased_game(self):
        # No sales at all, but app_id is set: its wishlists are still followed.
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\napp_id = [111]\n')
        out = self.run_main({"2026/11/20": []}, "--date", "2026-11-20")
        self.assertIn("🎮 Steam sales\n❤️ Wishlists: 10 (+3)", out)  # no copies: no copies/sales lines
        # Another game's sales are left out when app_id is set.
        other = dict(row("2026/11/21", 5, 50), primary_appid=999)
        out = self.run_main({"2026/11/21": [other]}, "--date", "2026-11-21")
        self.assertNotIn("Copies: 5", out)

    def test_bundles_line(self):
        bundle = lambda d, units, bid: dict(row(d, units, units * 3), bundleid=bid)
        data = {"2026/11/20": [row("2026/11/20", 2, 20), bundle("2026/11/20", 1, 48)],
                "2026/11/21": [row("2026/11/21", 1, 10), bundle("2026/11/21", 2, 55), bundle("2026/11/21", 1, 48)],
                "2026/11/22": [row("2026/11/22", 1, 10)]}
        names = [{"bundleid": 48, "bundle_name": "Game + Soundtrack"},
                 {"bundleid": 55, "bundle_name": "Cute Puzzles"}]

        def run(day):
            client = FakeClient(data)
            client.iter_detailed_sales = lambda d: iter([
                {"results": data.get(d, []), "max_id": 1, "bundle_info": names}, {"results": [], "max_id": 1}])
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                main(["--config", str(self.dir / "config.toml"), "--date", day], client=client)
            return plain(out.getvalue())
        # Bundle copies are part of Copies; this is the block's last line.
        self.assertIn("Copies: 3 (+3)\nSales: $23 (+$23)\n❤️ Wishlists: 10 (+3)\n📦 Bundles: 1 Game + Soundtrack\n",
                      run("2026-11-20"))
        # Each bundle with its copies since the last report, most first.
        self.assertIn("\n📦 Bundles: 2 Cute Puzzles, 1 Game + Soundtrack\n", run("2026-11-21"))
        self.assertNotIn("Bundles", run("2026-11-22"))  # no bundle sales: no line
        # All of the new copies from one bundle.
        data["2026/11/23"] = [bundle("2026/11/23", 2, 55)]
        self.assertIn("Copies: 10 (+2)\nSales: $58 (+$6)\n❤️ Wishlists: 10\n📦 Bundles: All from Cute Puzzles", run("2026-11-23"))

    def test_missed_day_shows_range(self):
        data = {"2026/11/19": [row("2026/11/19", 1, 10)], "2026/11/20": [row("2026/11/20", 2, 20)],
                "2026/11/21": [row("2026/11/21", 3, 30)], "2026/11/22": [row("2026/11/22", 1, 10)]}
        self.assertTrue(self.run_main(data, "--date", "2026-11-19").startswith("19/11/2026\n"))
        # The run for the 20th is missed: the 21st's report covers both days.
        out = self.run_main({}, "--date", "2026-11-21")
        self.assertTrue(out.startswith("20/11 - 21/11/2026\n\n🎮 Steam sales\nCopies: 6 (+5)"), out)
        self.assertTrue(self.run_main({}, "--date", "2026-11-22").startswith("22/11/2026\n"))  # back to one day

    def test_wishlist_sync_failure_still_reports(self):
        def broken(appid, date):
            raise RuntimeError("403 from Steam")
        client = FakeClient({"2026/11/20": [row("2026/11/20", 2, 20)]})
        client.get_wishlist = broken
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            main(["--config", str(self.dir / "config.toml"), "--date", "2026-11-20"], client=client)
        self.assertIn("Copies: 2 (+2)", plain(out.getvalue()))

    def test_resync_replaces_date(self):
        self.run_main({"2026/11/20": [row("2026/11/20", 5, 50)]}, "--date", "2026-11-20", "--dry-run")
        self.run_main({"2026/11/20": [row("2026/11/20", 7, 70)]}, "--date", "2026-11-20", "--dry-run")
        conn = db.connect(self.dir / "sales.db")
        total = conn.execute("SELECT SUM(net_units_sold) FROM sales").fetchone()[0]
        self.assertEqual(total, 7)

    def test_milestone_steps(self):
        from mr_crab.report import milestone
        # 1, 2 and 5 of each size, from 10: 10, 20, 50, 100, 200, 500, 1,000…
        self.assertIsNone(milestone(0, 9))             # nothing below 10
        self.assertEqual(milestone(3, 12), 10)
        self.assertEqual(milestone(8, 12), 10)
        self.assertEqual(milestone(18, 23), 20)
        self.assertIsNone(milestone(21, 49))
        self.assertEqual(milestone(49, 50), 50)
        self.assertIsNone(milestone(51, 99))
        self.assertEqual(milestone(95, 101), 100)
        self.assertEqual(milestone(450, 505), 500)
        self.assertIsNone(milestone(1001, 1999))
        self.assertEqual(milestone(1573, 2004), 2000)
        self.assertEqual(milestone(4900, 5100), 5000)
        self.assertEqual(milestone(19_000, 21_000), 20_000)
        self.assertEqual(milestone(190, 1100), 1000)   # several passed at once: the highest
        self.assertIsNone(milestone(5512, 5268))       # going down: nothing
        self.assertEqual(milestone(1999.9, 2000.2), 2000)  # sales in dollars

    def test_milestone_round_numbers(self):
        from mr_crab.report import DailyReport, format_milestones
        r = lambda prev, now: DailyReport(date(2026, 11, 20), now, 0.0, prev, 0.0, "Game", icon="🎮")
        self.assertEqual(format_milestones([r(990, 1003)]), "🎉 🎮 Game reached 1,000 copies! 🤩🤩")
        self.assertEqual(format_milestones([r(1990, 2003)]), "🎉 🎮 Game reached 2,000 copies!")
        self.assertEqual(format_milestones([r(45, 52)]), "🎉 🎮 Game reached 50 copies!")

    def test_milestone_line(self):
        data = {"2026/11/19": [row("2026/11/19", 48, 480)], "2026/11/20": [row("2026/11/20", 3, 30)]}
        out = self.run_main(data, "--date", "2026-11-20")  # 48 → 51 copies, $480 → $510, 7 → 10 wishlists
        # The daily report, then the milestones as a message of their own.
        self.assertIn("Copies: 51 (+3)\nSales: $510 (+$30)\n❤️ Wishlists: 10 (+3)\n\n"
                      "🎉 🎮 Steam sales reached 50 copies, $500 in sales and 10 wishlists! 🤩🤩\n\n", out)
        # Each milestone once: copies dropping below 50 (refunds) and back doesn't repeat it.
        out = self.run_main({"2026/11/21": [row("2026/11/21", 0, -20, returned=2)]}, "--date", "2026-11-21")
        self.assertIn("Copies: 49 (−2)", out)
        out = self.run_main({"2026/11/22": [row("2026/11/22", 2, 20)]}, "--date", "2026-11-22")
        self.assertIn("Copies: 51 (+2)", out)
        self.assertNotIn("reached", out)


class MinorRowsTest(ReportTestCase):
    """`minor = ["wishlists"]`: a change in wishlists alone doesn't send a report, and the next
    report shows the whole change since wishlists were last shown."""

    def setUp(self):
        super().setUp()
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\nminor = ["wishlists"]\n')
        self.adds = {"2026-11-19": 11, "2026-11-20": 2, "2026-11-21": 3, "2026-11-22": 1, "2026-11-23": 4}
        self.data = {f"2026/11/{d}": [] for d in range(19, 24)}  # Steam publishes every day
        self.data["2026/11/19"] = [row("2026/11/19", 1, 10)]
        self.data["2026/11/22"] = [row("2026/11/22", 1, 10)]

    def report(self, day):
        client = FakeClient(self.data)
        client.get_wishlist = lambda appid, d: {"app_min_date": "2026-11-19", "wishlist_summary": {
            "wishlist_adds": self.adds.get(d, 0), "wishlist_deletes": 0,
            "wishlist_purchases": 0, "wishlist_gifts": 0}}
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            main(["--config", str(self.dir / "config.toml"), "--date", day], client=client)
        return plain(out.getvalue())

    def test_wishlists_alone_wait_for_the_next_report(self):
        self.assertIn("❤️ Wishlists: 11 (+11)", self.report("2026-11-19"))
        self.assertEqual(self.report("2026-11-20"), "")  # 11 → 13: wishlists only, no message
        self.assertEqual(self.report("2026-11-21"), "")  # 13 → 16
        out = self.report("2026-11-22")  # a sale: the report shows the wishlists' change since the 19th
        self.assertIn("Copies: 2 (+1)\nSales: $20 (+$10)\n❤️ Wishlists: 17 (+6)", out)
        self.assertTrue(out.startswith("22/11/2026\n"), out)  # one day, not a range: the 20th and 21st count as done

    def test_milestone_still_sends(self):
        self.report("2026-11-19")
        self.data["2026/11/22"] = []
        for day in ("2026-11-20", "2026-11-21", "2026-11-22"):
            self.report(day)  # 11 → 17, wishlists only
        out = self.report("2026-11-23")  # 17 → 21: reached 20
        self.assertIn("❤️ Wishlists: 21 (+10)", out)
        self.assertIn("reached 20 wishlists!", out)

    def test_unknown_row(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\nminor = ["wishlist"]\n')
        with self.assertRaises(SystemExit) as e:
            self.report("2026-11-19")
        self.assertIn("Unknown row in report.minor: wishlist", str(e.exception))
