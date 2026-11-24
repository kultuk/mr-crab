"""New review messages and translation."""

from helpers import FakeClient, row, ReportTestCase


class ReviewTest(ReportTestCase):
    def test_new_review_messages(self):
        (self.dir / "config.toml").write_text(
            '[steam]\nfinancial_api_key = "x"\n[report]\ntitle = "My Steam Game"\nicon = "🎮"\n')

        def review(i, ts, up=True, text="Lovely puzzles."):
            return {"recommendationid": str(i), "timestamp_created": ts, "voted_up": up,
                    "language": "english", "review": text, "author": {"playtime_at_review": 150}}

        def run(day, recent, data=None):
            FakeClient.recent_reviews = recent
            try:
                return self.run_main(data or {}, "--date", day)
            finally:
                FakeClient.recent_reviews = None
        old = review(1, 1_795_000_000)
        # First run: existing reviews aren't sent.
        # The game (app 111) is found from its sales; existing reviews aren't sent.
        self.assertNotIn("New review", run("2026-11-20", [old], {"2026/11/20": [row("2026/11/20", 1, 10)]}))
        new = review(2, 1_795_400_000, up=False, text="Too hard for me.\nSecond line.")
        out = run("2026-11-21", [new, old])
        self.assertEqual(out.count("New review"), 1)
        self.assertIn("⭐ New review\n\n🎮 My Steam Game\n👎 · ", out)
        self.assertIn("3 h played · English\n\nToo hard for me.\nSecond line.", out)
        self.assertNotIn("Open on Steam", out)  # no author in the data: no link
        self.assertNotIn("New review", run("2026-11-22", [new, old]))  # sent once
        self.assertNotIn("Translation", out)  # English isn't translated
        german = dict(review(3, 1_795_500_000, text="Sehr schön."), language="german")
        out = run("2026-11-23", [german, new, old])
        self.assertIn("German\n\nSehr schön.\n\n🌐 Translation:\n[german→en] Sehr schön.", out)
        # Translation fails: a header saying so, then the text as its own message.
        klingon = dict(review(4, 1_795_600_000, text="Qapla'!"), language="klingon")
        out = run("2026-11-24", [klingon, german, new, old])
        self.assertIn("Klingon\n\n🌐 Couldn't translate\n\nQapla'!\n", out)  # console: two messages
        self.assertNotIn("New review", run("2026-11-25", [klingon, german, new, old]))
        # With the author's Steam ID, the review links to its page on Steam.
        linked = dict(review(5, 1_795_700_000), author={"steamid": "765611", "playtime_at_review": 30})
        out = run("2026-11-26", [linked, klingon, german, new, old])
        self.assertIn("30 min played · English\n\nLovely puzzles.\n\n"
                      "🔗 Open on Steam: https://steamcommunity.com/profiles/765611/recommended/111/", out)
