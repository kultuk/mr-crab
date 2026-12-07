"""itch.io: totals in the daily report, summaries and milestones."""
from unittest import mock

from helpers import FakeItch, itch_game, row, ReportTestCase

ITCH = '[itch]\napi_key = "k"\n'


class ItchTest(ReportTestCase):
    def setUp(self):
        super().setUp()
        (self.dir / "config.toml").write_text('[steam]\nfinancial_api_key = "x"\n' + ITCH)

    def test_daily_block(self):
        # First report: nothing to compare with yet, so no itch.io block.
        out = self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20",
                            itch=FakeItch([itch_game(purchases=212, cents=60412, downloads=1930, views=18402)]))
        self.assertNotIn("itch.io", out)
        # Next report: changes since the last one, in brackets.
        out = self.run_main({"2026/11/21": [row("2026/11/21", 1, 10)]}, "--date", "2026-11-21",
                            itch=FakeItch([itch_game(purchases=214, cents=61212, downloads=1935, views=18466)]))
        self.assertIn("🕹️ Fake Game on itch.io\nPurchases: 214 (+2)\nEarnings: $612 (+$8)\n"
                      "Downloads: 1,935 (+5)\nViews: 18,466 (+64)", out)

    def test_itch_change_alone_sends_the_report(self):
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20",
                      itch=FakeItch([itch_game(downloads=40, views=100)]))
        out = self.run_main({"2026/11/21": []}, "--date", "2026-11-21",
                            itch=FakeItch([itch_game(downloads=41, views=103)]))
        self.assertIn("Downloads: 41 (+1)\nViews: 103 (+3)", out)

    def test_views_alone_only_at_a_milestone(self):
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20",
                      itch=FakeItch([itch_game(views=180)]))
        # Only views changed: no message at all.
        self.assertEqual(self.run_main({"2026/11/21": []}, "--date", "2026-11-21",
                                       itch=FakeItch([itch_game(views=190)])), "")
        # Steam changed, itch.io only in views: the Steam block goes out, the itch.io block doesn't.
        out = self.run_main({"2026/11/22": [row("2026/11/22", 1, 10)]}, "--date", "2026-11-22",
                            itch=FakeItch([itch_game(views=195)]))
        self.assertIn("Copies: 2 (+1)", out)
        self.assertNotIn("itch.io", out)
        # Views reach a milestone: the block and the milestone both go out.
        out = self.run_main({"2026/11/23": []}, "--date", "2026-11-23", itch=FakeItch([itch_game(views=203)]))
        self.assertIn("🕹️ Fake Game on itch.io\nPurchases: 0\nEarnings: $0\nDownloads: 0\nViews: 203 (+23)", out)  # the change since views were last shown (180)
        self.assertIn("🎉 🕹️ Fake Game on itch.io reached 200 views!", out)

    def test_free_game_downloads_only_at_a_milestone(self):
        free = lambda downloads: FakeItch([itch_game(downloads=downloads, price=0)])
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20", itch=free(92))
        self.assertEqual(self.run_main({"2026/11/21": []}, "--date", "2026-11-21", itch=free(95)), "")
        out = self.run_main({"2026/11/22": []}, "--date", "2026-11-22", itch=free(101))
        self.assertIn("Downloads: 101 (+9)", out)  # since downloads were last shown (92)
        self.assertIn("reached 100 downloads! 🤩🤩", out)

    def test_minor_setting(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\nminor = ["downloads"]\n' + ITCH)
        game = lambda downloads, purchases=0: FakeItch([itch_game(downloads=downloads, purchases=purchases)])
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20", itch=game(30))
        # A paid game's downloads are minor here: a change in them alone sends nothing.
        self.assertEqual(self.run_main({"2026/11/21": []}, "--date", "2026-11-21", itch=game(33)), "")
        out = self.run_main({"2026/11/22": []}, "--date", "2026-11-22", itch=game(35, purchases=1))
        self.assertIn("Purchases: 1 (+1)\nEarnings: $0\nDownloads: 35 (+5)", out)  # since 30

    def test_free_game_downloads_setting(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n' + ITCH + "quiet_free_downloads = false\n")
        free = lambda downloads: FakeItch([itch_game(downloads=downloads, price=0)])
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20", itch=free(92))
        self.assertIn("Downloads: 95 (+3)", self.run_main({"2026/11/21": []}, "--date", "2026-11-21", itch=free(95)))

    def test_unchanged_block_hidden(self):
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20",
                      itch=FakeItch([itch_game(purchases=5)]))
        out = self.run_main({"2026/11/21": [row("2026/11/21", 1, 10)]}, "--date", "2026-11-21",
                            itch=FakeItch([itch_game(purchases=5)]))
        self.assertIn("Copies: 2 (+1)", out)
        self.assertNotIn("itch.io", out)  # nothing changed on itch.io: no block

    def test_which_games(self):
        from mr_crab.stores.itch import store_items
        games = FakeItch([itch_game(1, "Out"), itch_game(2, "Draft", published=False)])
        self.assertEqual([i.title for i in store_items(games)], ["Out on itch.io"])  # unpublished left out…
        self.assertEqual([i.title for i in store_items(games, [2])], ["Draft on itch.io"])  # …unless listed

    def test_milestones(self):
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20",
                      itch=FakeItch([itch_game(purchases=48, views=990)]))
        out = self.run_main({"2026/11/21": []}, "--date", "2026-11-21",
                            itch=FakeItch([itch_game(purchases=51, views=1003)]))
        self.assertIn("🎉 🕹️ Fake Game on itch.io reached 50 purchases and 1,000 views! 🤩🤩", out)
        out = self.run_main({"2026/11/22": []}, "--date", "2026-11-22",
                            itch=FakeItch([itch_game(purchases=52, views=1004)]))
        self.assertNotIn("reached", out)  # each once

    def test_monthly_summary(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ndaily = false\nmonthly = true\n' + ITCH)
        sale = {"2026/10/31": [row("2026/10/31", 1, 10)], "2026/11/30": [row("2026/11/30", 1, 10)]}
        # Totals saved on 31/10 (before November) and 30/11 (its last day).
        out = self.run_main(sale, "--date", "2026-10-31", today="2026-10-31",
                            itch=FakeItch([itch_game(purchases=200, cents=50000, downloads=1000, views=9000)]))
        self.assertNotIn("on itch.io", out)  # October started before itch.io totals were saved: no block
        out = self.run_main(sale, "--date", "2026-11-30", today="2026-11-30",
                            itch=FakeItch([itch_game(purchases=209, cents=52700, downloads=1061, views=10240)]))
        self.assertIn("📅 November 2026", out)
        self.assertIn("🕹️ Fake Game on itch.io\nPurchases: 9\nEarnings: $27\nDownloads: 61\nViews: 1,240", out)

    def test_itch_failure_alert(self):
        sale = lambda d: {d.replace("-", "/"): [row(d.replace("-", "/"), 1, 10)]}
        out = self.run_main(sale("2026-11-20"), "--date", "2026-11-20", itch=FakeItch(error="403 from itch.io"))
        self.assertTrue(out.startswith("⚠️ itch.io isn't working\n403 from itch.io\n\n"), out)
        self.assertIn("Copies: 1 (+1)", out)  # the Steam report still goes out
        out = self.run_main(sale("2026-11-21"), "--date", "2026-11-21", itch=FakeItch(error="403 from itch.io"))
        self.assertNotIn("isn't working", out)  # the same error isn't alerted again
        out = self.run_main(sale("2026-11-22"), "--date", "2026-11-22", itch=FakeItch([itch_game()]))
        self.assertIn("✅ itch.io is working again.", out)

    def test_rating(self):
        url = "https://dev.itch.io/game-1"
        game = lambda rating=None: FakeItch([itch_game(purchases=4)], ratings={url: rating} if rating else {})
        self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20", itch=game((5.0, 4)))
        # Two new ratings: that alone sends the report, with the rating line.
        out = self.run_main({"2026/11/21": []}, "--date", "2026-11-21", itch=game((4.8, 6)))
        self.assertIn("Views: 0\n⭐ Rating: 4.8 (6 ratings, +2)", out)
        # The page couldn't be read this time: no rating line and no change…
        out = self.run_main({"2026/11/22": [row("2026/11/22", 1, 10)]}, "--date", "2026-11-22", itch=game())
        self.assertNotIn("itch.io", out)
        # …and the next new rating is still counted from 6.
        out = self.run_main({"2026/11/23": []}, "--date", "2026-11-23", itch=game((4.8, 7)))
        self.assertIn("⭐ Rating: 4.8 (7 ratings, +1)", out)

    def test_page_rating(self):
        from mr_crab.stores.itch import page_rating
        page = lambda d: '<script type="application/ld+json">' + d + "</script>"
        self.assertEqual(page_rating(page('{"aggregateRating":{"ratingCount":19,"ratingValue":"4.9"}}')), (4.9, 19))
        self.assertEqual(page_rating(page('{"aggregateRating":{"ratingValue":"5.0","ratingCount":4}}')), (5.0, 4))
        self.assertIsNone(page_rating(page('{"name":"No ratings yet"}')))
        self.assertIsNone(page_rating("<html>not a game page</html>"))

    def test_comments(self):
        url = "https://dev.itch.io/game-1"
        old = (100, 5, "Early Fan", "2026-11-01 10:00:00", "<p>Love it</p>")
        new = (120, 6, "Pat &amp; Co", "2026-11-21 08:30:00", "<p>So cute!</p><p>More levels please</p>")
        mine = (121, 99, "Me", "2026-11-21 09:00:00", "<p>Thank you!</p>")  # your own reply
        game = lambda *posts: FakeItch([itch_game()], comments={url: list(posts)})
        # First run: comments already there aren't sent.
        out = self.run_main({"2026/11/20": [row("2026/11/20", 1, 10)]}, "--date", "2026-11-20", itch=game(old))
        self.assertNotIn("New comment", out)
        out = self.run_main({"2026/11/21": []}, "--date", "2026-11-21", itch=game(old, new, mine))
        self.assertEqual(out.count("New comment"), 1)  # not your own reply
        self.assertIn("💬 New comment\n\n🕹️ Fake Game on itch.io\nPat & Co · 21/11/2026\n\n"
                      "So cute!\nMore levels please\n\n🔗 Open on itch.io: https://itch.io/post/120", out)
        self.assertNotIn("New comment", self.run_main({"2026/11/22": []}, "--date", "2026-11-22",
                                                      itch=game(old, new, mine)))  # sent once

    def test_page_comments_from_real_markup(self):
        from mr_crab.stores.itch import page_comments
        # Trimmed from a real itch.io game page.
        page = ('<div data-post="{&quot;id&quot;:14733219,&quot;user_id&quot;:13033973}" class="community_post '
                'has_vote_column has_replies" id="post-14733219"><div class="post_header"><span class="post_author">'
                '<a href="https://itch.io/profile/fort-kenmei">Fort Kenmei</a></span><span title="2025-11-09 07:03:17" '
                'class="post_date"><a href="https://itch.io/post/14733219">1 year ago</a></span></div><div '
                'class="post_content"><div class="post_body user_formatted" dir="auto"><p>A little gameplay, a tiny bit '
                'of critique ;)</p><p><a href="https://youtu.be/x">Watch on YouTube!</a><br></p></div><div '
                'class="post_footer"></div></div>')
        swapped = page.replace('<div data-post="{&quot;id&quot;:14733219,&quot;user_id&quot;:13033973}" class="community_post',
                               '<div class="community_post" data-post="{&quot;user_id&quot;:13033973,&quot;id&quot;:14733219}" x="')
        self.assertEqual(len(page_comments(swapped)), 1)  # the other attribute and key order, as itch.io also sends
        [c] = page_comments(page)
        self.assertEqual((c.id, c.user_id, c.author, c.posted.isoformat()),
                         (14733219, 13033973, "Fort Kenmei", "2025-11-09T07:03:17"))
        self.assertEqual(c.text, "A little gameplay, a tiny bit of critique ;)\nWatch on YouTube!")

    def test_free_games_setting(self):
        from mr_crab.stores.itch import store_items
        games = FakeItch([itch_game(1, "Paid"), itch_game(2, "Free", price=0)])
        self.assertEqual(len(store_items(games)), 2)
        self.assertEqual([i.title for i in store_items(games, free_games=False)], ["Paid on itch.io"])
        (self.dir / "config.toml").write_text('[steam]\nfinancial_api_key = "x"\n' + ITCH + "free_games = false\n")
        from mr_crab.config import load_config
        self.assertFalse(load_config(self.dir / "config.toml").itch_free_games)

    def test_client(self):
        from mr_crab.stores.itch import ItchClient, usd_earnings
        self.assertEqual(usd_earnings({"earnings": [{"currency": "USD", "amount": 5047},
                                                   {"currency": "EUR", "amount": 900}]}), 50.47)
        with mock.patch("requests.Session.get") as get:
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"games": [itch_game()]}
            self.assertEqual(len(ItchClient("secret").get_games()), 1)
            self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer secret"})


class ItchOnlyTest(ReportTestCase):
    """No Steam key: the reports cover itch.io alone."""

    def setUp(self):
        super().setUp()
        (self.dir / "config.toml").write_text(ITCH)

    def test_daily_report_without_steam(self):
        game = lambda n: FakeItch([itch_game(purchases=n)])
        self.assertEqual(self.run_main({}, "--date", "2026-11-20", steam=False, itch=game(5)), "")  # first: nothing to compare
        out = self.run_main({}, "--date", "2026-11-21", steam=False, itch=game(7))
        self.assertEqual(out, "21/11/2026\n\n🕹️ Fake Game on itch.io\nPurchases: 7 (+2)\nEarnings: $0\n"
                              "Downloads: 0\nViews: 0\n\n")
        self.assertEqual(self.run_main({}, "--date", "2026-11-21", steam=False, itch=game(8)), "")  # once a day

    def test_summary_without_steam(self):
        (self.dir / "config.toml").write_text("[report]\ndaily = false\nmonthly = true\n" + ITCH)
        game = lambda n: FakeItch([itch_game(purchases=n)])
        self.run_main({}, "--date", "2026-10-31", today="2026-10-31", steam=False, itch=game(10))
        self.assertEqual(self.run_main({}, "--date", "2026-11-30", today="2026-11-30", steam=False, itch=game(19)), "")
        out = self.run_main({}, "--date", "2026-12-01", today="2026-12-01", steam=False, itch=game(20))
        self.assertTrue(out.startswith("📅 November 2026\n\n🕹️ Fake Game on itch.io\nPurchases: 9\n"), out)

    def test_no_store_set_up(self):
        (self.dir / "config.toml").write_text('[itch]\napi_key = "YOUR_ITCH_API_KEY"\n')
        with self.assertRaises(SystemExit) as e:
            self.run_main({}, steam=False)
        self.assertIn("at least one store", str(e.exception))
