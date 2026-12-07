"""Discount-ended messages: grouping, ending, dates, comparisons, replies."""
import contextlib
from datetime import date
import io
from unittest import mock

from mr_crab.__main__ import main
from helpers import FakeClient, plain, row, ReportTestCase


class DiscountTest(ReportTestCase):
    def test_daily_and_discount(self):
        data = {
            "2026/11/16": [row("2026/11/16", 3, 30)],
            "2026/11/17": [row("2026/11/17", 20, 120, discount=7)],
            "2026/11/18": [row("2026/11/18", 10, 60, discount=7, returned=1)],
            "2026/11/19": [row("2026/11/19", 4, 40)],
            "2026/11/20": [row("2026/11/20", 6, 60), row("2026/11/20", 0, -6, discount=7, returned=1)],
        }
        # First run: daily report only; the already-ended discount is silently skipped.
        out = self.run_main(data, "--date", "2026-11-20")
        self.assertIn("Copies: 41 (+5)", out)  # all-time; +6 sold − 1 refund on the 20th
        self.assertIn("$304 (+$54)", out)
        self.assertNotIn("Autumn Sale", out)

        # Same discount on a fresh DB with --report-past-discounts.
        (self.dir / "sales.db").unlink()
        out = self.run_main(data, "--date", "2026-11-20", "--report-past-discounts")
        self.assertIn("🏷️ Discount ended\nAutumn Sale\n17/11 - 18/11\n\n🎮 Steam sales (−40%)\n"  # late refund doesn't extend the end
                      "Copies: 28 (14/day)\n"  # 20 + 9 − 1
                      "Sales: $174 ($87/day)", out)

        # Second run: nothing is resent.
        out = self.run_main({}, "--date", "2026-11-20")
        self.assertEqual(out.strip(), "")

    def test_discount_joins_products(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ndiscount_end_grace_days = 1\n'
            '[[report.product]]\nname = "Soundtrack"\npackage_ids = [333]\nicon = "🎵"\n')
        ost = dict(row("2026/11/18", 1, 1.5, discount=8), packageid=333)
        data = {"2026/11/17": [row("2026/11/17", 4, 20, discount=7)],
                "2026/11/18": [row("2026/11/18", 2, 10, discount=7), ost],
                "2026/11/19": [row("2026/11/19", 1, 10)]}
        # On the 19th the soundtrack's part could have ended, but the game's hasn't: wait.
        out = self.run_main(data, "--date", "2026-11-19", "--report-past-discounts")
        self.assertNotIn("Discount ended", out)
        out = self.run_main({"2026/11/20": []}, "--date", "2026-11-20")
        self.assertEqual(out.count("Discount ended"), 1)  # one message for the whole sale
        self.assertIn("🏷️ Discount ended\nAutumn Sale\n17/11 - 18/11\n\n"
                      "🎮 Steam sales (−40%)\nCopies: 6 (3/day)\nSales: $30 ($15/day)\n\n"
                      "🎵 Soundtrack (−50%)\nCopies: 1 (1/day)\nSales: $2 ($2/day)", out)
        self.assertNotIn("Discount ended", self.run_main({}, "--date", "2026-11-21"))  # sent once

    def test_discount_end_from_store(self):
        data = {"2026/11/17": [row("2026/11/17", 4, 20, discount=7)],
                "2026/11/18": [row("2026/11/18", 1, 10)]}
        self.run_main(data, "--date", "2026-11-18", "--report-past-discounts", store={222: 40})
        # Quiet for a week, but the store still shows −40%: the sale is still on.
        out = self.run_main({}, "--date", "2026-11-25", store={222: 40})
        self.assertNotIn("Discount ended", out)
        # A different discount on the store means this one is over.
        out = self.run_main({}, "--date", "2026-11-25", "--force", store={222: 20})
        self.assertIn("🏷️ Discount ended\nAutumn Sale", out)

    def test_discount_ends_when_store_shows_none(self):
        data = {"2026/11/17": [row("2026/11/17", 4, 20, discount=7)],
                "2026/11/18": [row("2026/11/18", 1, 10)]}
        # Only one quiet day, but the store shows no discount: ended, no grace wait.
        out = self.run_main(data, "--date", "2026-11-18", "--report-past-discounts", store={222: 0})
        self.assertIn("🏷️ Discount ended\nAutumn Sale\n17/11", out)

    def test_discount_dates_from_store(self):
        # The store shows −40% from the 16th to the 20th; sales only on the 17th.
        self.run_main({"2026/11/15": [row("2026/11/15", 1, 10)]}, "--date", "2026-11-15",
                      store={222: 40}, today="2026-11-16")
        self.run_main({"2026/11/17": [row("2026/11/17", 5, 30, discount=7)]}, "--date", "2026-11-17",
                      store={222: 40}, today="2026-11-18")
        self.run_main({"2026/11/19": []}, "--date", "2026-11-19", store={222: 40}, today="2026-11-20")
        out = self.run_main({"2026/11/21": [row("2026/11/21", 1, 10)]}, "--date", "2026-11-21",
                            store={222: 0}, today="2026-11-22")
        self.assertIn("🏷️ Discount ended\nAutumn Sale\n16/11 - 20/11\n\n"
                      "🎮 Steam sales (−40%)\nCopies: 5 (1/day)\nSales: $30 ($6/day)", out)

    def test_base_name(self):
        from mr_crab.report import base_name
        self.assertEqual(base_name("Steam Autumn Sale 2026"), base_name("Steam Autumn Sale 2025"))
        self.assertEqual(base_name("Weeklong deal for Mar 9"), "weeklong deal")
        self.assertEqual(base_name("Sale Event - 03/14/2026 - Cozy Puzzle Fest"),
                         "cozy puzzle fest")
        self.assertNotEqual(base_name("Indie Games Showcase"), base_name("Indie Games Showcase Live"))

    def test_same_discounts_setting(self):
        from mr_crab.report import DiscountSummary, alias_map, find_previous
        d = lambda i, name, start: DiscountSummary(i, name, 30, start, start, 1, 1.0)
        old, new = d(1, "Indie Games Showcase", date(2025, 9, 16)), d(2, "Indie Games Showcase Live",
                                                                    date(2026, 9, 25))
        self.assertIsNone(find_previous(new, [old, new]))
        aliases = alias_map([["Indie Games Showcase", "Indie Games Showcase Live"]])
        self.assertIs(find_previous(new, [old, new], aliases), old)
        from mr_crab.report import format_discount_group
        new.previous = old
        self.assertIn("↔️ Last sale was with 1 copy, $1", format_discount_group([new]))

    def test_discount_compared_with_previous(self):
        def info(i, name):
            return {"combined_discount_id": i, "combined_discount_name": name,
                    "total_discount_percentage": 30}
        client = FakeClient({"2025/10/01": [row("2025/10/01", 3, 30, discount=1)],
                             "2026/10/01": [row("2026/10/01", 5, 40, discount=2)],
                             "2026/10/20": [row("2026/10/20", 1, 10)]})
        names = {"2025/10/01": [info(1, "Steam Autumn Sale 2025")],
                 "2026/10/01": [info(2, "Steam Autumn Sale 2026")], "2026/10/20": []}
        client.iter_detailed_sales = lambda d: iter([
            {"results": client.data[d], "max_id": 1, "combined_discount_info": names[d]},
            {"results": [], "max_id": 1}])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            main(["--config", str(self.dir / "config.toml"), "--date", "2026-10-20",
                  "--report-past-discounts"], client=client)
        out = plain(out.getvalue())
        self.assertIn("Steam Autumn Sale 2026\n01/10\n\n🎮 Steam sales (−30%)\n"
                      "Copies: 5 (5/day)\nSales: $40 ($40/day)\n"
                      "↔️ Last sale was with 3 copies, $30", out)
        self.assertEqual(out.count("↔️"), 1)  # the 2025 sale has nothing before it

    def test_discount_always_shows_main_product(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ndiscount_end_grace_days = 1\n'
            '[[report.product]]\nname = "Soundtrack"\npackage_ids = [333]\nicon = "🎵"\n')
        ost = dict(row("2026/11/17", 1, 1.5, discount=8), packageid=333)  # only the soundtrack sold
        out = self.run_main({"2026/11/17": [ost], "2026/11/18": [row("2026/11/18", 1, 10)]},
                            "--date", "2026-11-19", "--report-past-discounts", "--force",
                            store={222: 30, 333: 50}, today="2026-11-17")
        self.assertNotIn("Discount ended", out)  # still on the store
        out = self.run_main({"2026/11/19": []}, "--date", "2026-11-19", "--force",
                            store={222: 0, 333: 0}, today="2026-11-20")
        self.assertIn("🏷️ Discount ended\nAutumn Sale\n17/11\n\n🎮 Steam sales (−30%)\nNo sales\n\n"
                      "🎵 Soundtrack (−50%)\nCopies: 1", out)
        # A sale where only the game sold has no soundtrack block.
        self.assertNotIn("🎵 Soundtrack (−", self.run_main({}, "--date", "2026-11-20"))

    def test_discount_wishlist_purchases(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ndaily = false\ndiscount_end_grace_days = 1\n')
        # The fake client's wishlist data has 2 purchases on the 19th, during this discount.
        data = {"2026/11/19": [row("2026/11/19", 3, 30, discount=7)], "2026/11/20": [row("2026/11/20", 1, 10)]}
        out = self.run_main(data, "--date", "2026-11-21", "--report-past-discounts")
        self.assertIn("Sales: $30 ($30/day)\n🛒 Bought from wishlists: 2", out)

    def test_discount_replies_to_previous_sale(self):
        sent = []

        class Recorder:  # stands in for Telegram: remembers messages, gives them IDs
            def send(self, msg):
                sent.append(msg)
                return 100 + len(sent)

        def info(i, name):
            return {"combined_discount_id": i, "combined_discount_name": name, "total_discount_percentage": 30}
        names = {"2025/10/01": [info(1, "Steam Autumn Sale 2025")], "2025/10/09": [],
                 "2026/10/01": [info(2, "Steam Autumn Sale 2026")], "2026/10/09": []}
        data = {"2025/10/01": [row("2025/10/01", 3, 30, discount=1)], "2025/10/09": [row("2025/10/09", 1, 10)],
                "2026/10/01": [row("2026/10/01", 5, 40, discount=2)], "2026/10/09": [row("2026/10/09", 1, 10)]}

        def run(day, dates):
            client = FakeClient({d: data[d] for d in dates})
            client.iter_detailed_sales = lambda d: iter([
                {"results": data[d], "max_id": 1, "combined_discount_info": names[d]}, {"results": [], "max_id": 1}])
            with mock.patch("mr_crab.__main__.make_notifier", return_value=Recorder()), \
                    contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                main(["--config", str(self.dir / "config.toml"), "--date", day, "--report-past-discounts"],
                     client=client)
        run("2025-10-09", ["2025/10/01", "2025/10/09"])
        first = next(m for m in sent if m.kind == "discount")
        self.assertIsNone(first.reply_to)  # nothing before it
        first_id = 101 + sent.index(first)
        run("2026-10-09", ["2026/10/01", "2026/10/09"])
        second = [m for m in sent if m.kind == "discount"][-1]
        self.assertIn("Steam Autumn Sale 2026", second.text)
        self.assertEqual(second.reply_to, first_id)  # a reply to last year's message
