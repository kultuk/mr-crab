"""Aligned rows (the default) and quiet mode (emoji and numbers only)."""
from datetime import date
import unittest

from mr_crab.report.align import width
from mr_crab.report.formatting import Row, layout
from helpers import ReportTestCase, row

PADS = "      "


class AlignTest(unittest.TestCase):
    def rows(self):
        return [Row("💿", "Copies", "1,240 (+3)", labelled_icon=False),
                Row("💵", "Sales", "$5,180 (+$12)", labelled_icon=False),
                Row("😢", "Refunds", "1 (−$4)"),
                Row("❤️", "Wishlists", "3,912 (+6)"),
                Row("🏷️", None, "Discount started today! (−40%)", quiet="−40% started today", align=False),
                Row("📦", "Bundles", "2 Puzzle Pack", align=False)]

    def test_values_line_up(self):
        lines = layout(self.rows())
        values = ["1,240 (+3)", "$5,180 (+$12)", "1 (−$4)", "3,912 (+6)"]
        starts = [width(line[:line.index(v)]) for line, v in zip(lines, values)]
        self.assertLess(max(starts) - min(starts), 0.03, starts)  # under half a pixel at Telegram's size
        for line, v in zip(lines, values):
            pad = line[line.index(":") + 1:line.index(v)]
            self.assertTrue(pad and all(c in PADS for c in pad), repr(pad))

    def test_unaligned_rows_unchanged(self):
        lines = layout(self.rows())
        self.assertEqual(lines[4:], ["🏷️ Discount started today! (−40%)", "📦 Bundles: 2 Puzzle Pack"])

    def test_single_row_not_padded(self):
        self.assertEqual(layout([Row("💿", "Copies", "5", labelled_icon=False)]), ["Copies: 5"])

    def test_quiet(self):
        self.assertEqual(layout(self.rows(), quiet=True),
                         ["💿 1,240 (+3)", "💵 $5,180 (+$12)", "😢 1 (−$4)", "❤️ 3,912 (+6)",
                          "🏷️ −40% started today", "📦 2 Puzzle Pack"])


class QuietReportTest(ReportTestCase):
    def setUp(self):
        super().setUp()
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\nquiet = true\ndiscount_end_grace_days = 1\n')

    def test_daily_report(self):
        out = self.run_main({"2026/11/20": [row("2026/11/20", 3, 30, returned=1)]}, "--date", "2026-11-20")
        self.assertIn("🎮 Steam sales\n💿 2 (+2)\n💵 $30 (+$30)\n😢 1 (−$6)", out)
        self.assertNotIn("Copies", out)

    def test_discount_ended(self):
        from mr_crab.report import DiscountSummary, format_discount_group
        d = lambda i, start: DiscountSummary(i, "Autumn Sale", 30, start, start, 1, 1.0, "My Game", "🎮")
        new = d(2, date(2026, 11, 20))
        new.previous = d(1, date(2025, 11, 20))
        self.assertEqual(format_discount_group([new], quiet=True),
                         "🏷️ Discount ended\nAutumn Sale\n20/11\n\n🎮 My Game (−30%)\n"
                         "💿 1 (1/day)\n💵 $1 ($1/day)\n↔️ 1, $1")

    def test_itch_block(self):
        from mr_crab.report.totals import StoreItem, TotalsReport
        from mr_crab.stores.itch import MEASURES
        item = StoreItem("itch", "1", "My Game on itch.io", "🕹️",
                         {"purchases": 212, "earnings": 604.0, "downloads": 1930, "views": 18402,
                          "rating": 4.8, "ratings": 6}, MEASURES)
        prev = {"purchases": 210, "earnings": 596.0, "downloads": 1925, "views": 18338, "ratings": 4}
        self.assertEqual(TotalsReport(item, prev).format(quiet=True),
                         "🕹️ My Game on itch.io\n🛍️ 212 (+2)\n💵 $604 (+$8)\n⬇️ 1,930 (+5)\n"
                         "👀 18,402 (+64)\n⭐ 4.8 (6, +2)")
