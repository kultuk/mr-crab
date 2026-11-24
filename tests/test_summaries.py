"""Weekly, monthly and yearly summaries."""
from datetime import date

from helpers import row, ReportTestCase


class SummaryTest(ReportTestCase):
    def test_last_period(self):
        from mr_crab.report import last_period
        d = date.fromisoformat
        self.assertEqual(last_period("weekly", d("2026-11-22")), (d("2026-11-16"), d("2026-11-22")))  # a Sunday
        self.assertEqual(last_period("weekly", d("2026-11-21")), (d("2026-11-09"), d("2026-11-15")))
        self.assertEqual(last_period("monthly", d("2026-11-22")), (d("2026-10-01"), d("2026-10-31")))
        self.assertEqual(last_period("monthly", d("2026-11-30")), (d("2026-11-01"), d("2026-11-30")))
        self.assertEqual(last_period("yearly", d("2026-11-22")), (d("2025-01-01"), d("2025-12-31")))
        self.assertEqual(last_period("yearly", d("2026-12-31")), (d("2026-01-01"), d("2026-12-31")))

    def test_weekly_summary(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ndaily = false\nweekly = true\n'
            '[[report.product]]\nname = "Soundtrack"\npackage_ids = [333]\n')
        data = {"2026/11/15": [row("2026/11/15", 9, 90)],  # the week before: not counted
                "2026/11/18": [row("2026/11/18", 4, 40, returned=1), dict(row("2026/11/18", 1, 3), bundleid=48)],
                "2026/11/22": [dict(row("2026/11/22", 2, 6), packageid=333)]}
        out = self.run_main(data, "--date", "2026-11-22")
        self.assertEqual(out, "📅 Week 16/11 - 22/11/2026\n\n"
                              "🎮 Steam sales\nCopies: 4\nSales: $43\n😢 Refunds: 1 (−$6)\n"
                              "❤️ Wishlists: 10 (+10)\n🛒 Bought from wishlists: 2\n📦 Bundles: 1 Bundle 48\n\n"
                              "🎵 Soundtrack\nCopies: 2\nSales: $6\n\n")  # no daily report: daily = false
        self.assertEqual(self.run_main({}, "--date", "2026-11-22"), "")  # sent once

    def test_yearly_summary_has_no_discounts(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ndaily = false\nmonthly = true\nyearly = true\n')
        data = {"2025/12/20": [row("2025/12/20", 3, 30, discount=7)], "2025/12/31": [row("2025/12/31", 1, 10)]}
        out = self.run_main(data, "--date", "2025-12-31")
        monthly, yearly = out.split("📅 2025")
        self.assertIn("📅 December 2025", monthly)
        self.assertIn("🏷️ Discounts: Autumn Sale (−40%)", monthly)
        self.assertIn("Copies: 4", yearly)
        self.assertNotIn("Discounts", yearly)
