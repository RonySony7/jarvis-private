import unittest
from datetime import datetime, timedelta, timezone

from brain.web_router import WebRouter

RSS = b"<rss><channel><item><title>Headline</title></item></channel></rss>"


class NewsFollowUpTests(unittest.TestCase):

    def setUp(self):
        self.urls = []
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.router = WebRouter(
            config_path=None,
            fetcher=self.fetch,
            clock=lambda: self.now,
        )
        self.router.handle("give me football news")

    def fetch(self, url):
        self.urls.append(url)
        return RSS

    def test_what_about_fetches_the_new_topic(self):
        self.router.handle("what about al nassar fc?")
        self.assertEqual(len(self.urls), 2)
        self.assertIn("q=al+nassar+fc&", self.urls[-1])

    def test_their_latest_match_uses_the_team(self):
        self.router.handle("what about al nassar fc")
        reply = self.router.handle("can you check for their latest match")
        self.assertIn("not a confirmed score", reply or "")
        self.assertIn("q=al+nassar+fc+match&", self.urls[-1])

    def test_texting_lead_in_still_follows_up(self):
        self.router.handle("what about al nassr")
        reply = self.router.handle("cn u check for their latest match")
        self.assertIn("not a confirmed score", reply or "")

    def test_results_are_never_guessed_without_a_topic(self):
        router = WebRouter(config_path=None, fetcher=self.fetch)
        for text in ("cn u check for their latest match",
                     "who won the match yesterday"):
            self.assertIn("won't guess", router.handle(text) or "")

    def test_guard_leaves_other_messages_alone(self):
        router = WebRouter(config_path=None, fetcher=self.fetch)
        for text in ("i watched the last match",
                     "what was my last game",
                     "write an essay on the last game of chess"):
            self.assertIsNone(router.handle(text))

    def test_generic_topic_asks_which_team(self):
        reply = self.router.handle("check for their latest match")
        self.assertIn("Which team", reply or "")
        self.assertEqual(len(self.urls), 1)

    def test_no_news_context_means_no_follow_up(self):
        router = WebRouter(config_path=None, fetcher=self.fetch)
        self.assertIsNone(router.handle("what about basketball"))

    def test_another_message_ends_the_context(self):
        self.router.handle("what is my name")
        self.assertIsNone(self.router.handle("what about basketball"))

    def test_context_expires(self):
        self.now += timedelta(seconds=121)
        self.assertIsNone(self.router.handle("what about basketball"))

    def test_personal_and_date_questions_are_left_alone(self):
        for text in ("what about my car", "what about tomorrow"):
            self.router.handle("latest news")
            self.assertIsNone(self.router.handle(text))


if __name__ == "__main__":
    unittest.main()