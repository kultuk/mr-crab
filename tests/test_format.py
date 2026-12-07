"""Number and text formatting, names and icons."""
import contextlib
import io

from mr_crab.__main__ import main
from helpers import FakeClient, plain, row, ReportTestCase


class FormatTest(ReportTestCase):
    def test_missing_name_not_looked_up_every_run(self):
        calls = []
        client = FakeClient({"2026/11/20": [row("2026/11/20", 1, 10)]})
        original = client.iter_detailed_sales
        client.iter_detailed_sales = lambda d: (calls.append(d), original(d))[1]
        for _ in range(3):  # the fake data has no app names, so the lookup finds nothing
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                main(["--config", str(self.dir / "config.toml"), "--date", "2026-11-20"], client=client)
        # 3 syncs (the fake client reports the date as changed every time) + 1 name lookup, not 3.
        self.assertEqual(calls.count("2026/11/20"), 4)

    def test_bundle_minus_sign(self):
        from mr_crab.report import format_bundles
        self.assertEqual(format_bundles([("Puzzle Pack", 2), ("Cozy Bundle", -1)]), "2 Puzzle Pack, −1 Cozy Bundle")


    def test_rounding(self):
        from mr_crab.report import delta_money, money, number
        self.assertEqual(money(1234.56), "$1,235")
        self.assertEqual(money(2.5), "$3")  # half rounds up
        self.assertEqual(money(0.45), "$0.45")  # below $1 keeps cents
        self.assertEqual(money(0.999), "$1")
        self.assertEqual(money(0), "$0")
        self.assertEqual(delta_money(-16.12), "−$16")
        self.assertEqual(delta_money(0.4), "+$0.40")
        self.assertEqual(delta_money(0.001), "$0")  # no ± on zero
        from mr_crab.report import delta_int
        self.assertEqual(delta_int(0), "0")
        self.assertEqual(delta_int(1154), "+1,154")
        self.assertEqual(number(3.25), "3")
        self.assertEqual(number(0.43), "0.4")

    def test_split_long_message(self):
        from mr_crab.notify import split_text
        parts = split_text("word " * 2000, 4096)
        self.assertTrue(all(len(p) <= 4096 for p in parts))
        self.assertEqual(" ".join(parts).split(), ["word"] * 2000)

    def test_names_from_sales_data(self):
        # No title, product name or icons in config.toml: names come from the sales data,
        # with 🎮 for the game and 🎵 for a product named like a soundtrack.
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[[report.product]]\npackage_ids = [333]\n')
        data = {"2026/11/20": [row("2026/11/20", 3, 30), dict(row("2026/11/20", 1, 3), packageid=333)]}
        client = FakeClient(data)
        client.iter_detailed_sales = lambda d: iter([
            {"results": data.get(d, []), "max_id": 1,
             "app_info": [{"appid": 0, "app_name": "AppID 0"}, {"appid": 111, "app_name": "Fake Game"}],
             "package_info": [{"packageid": 333, "package_name": "Fake Game Soundtrack"}]},
            {"results": [], "max_id": 1}])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            main(["--config", str(self.dir / "config.toml"), "--date", "2026-11-20"], client=client)
        out = plain(out.getvalue())
        self.assertIn("20/11/2026\n\n🎮 Fake Game\nCopies: 3", out)
        self.assertIn("\n\n🎵 Fake Game Soundtrack\nCopies: 1", out)

    def test_icon_can_be_turned_off(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\nicon = ""\n[[report.product]]\nname = "Artbook"\npackage_ids = [333]\n')
        data = {"2026/11/20": [row("2026/11/20", 3, 30), dict(row("2026/11/20", 1, 3), packageid=333)]}
        out = self.run_main(data, "--date", "2026-11-20")
        self.assertIn("20/11/2026\n\nSteam sales\nCopies: 3", out)  # icon = "": none
        self.assertIn("\n\nArtbook\nCopies: 1", out)  # not a soundtrack: no default icon
