"""
Tests for brain/language_fixes.py and the batch 6 wiring.

The first class tests the helpers alone. The other classes run against
the real OllamaBrain (in demo mode, so no real data is involved) and the
real WebRouter, with no internet and no language model needed.

Run from the project root:
    python .\\test_language_fixes.py
"""

import datetime
import os
import re
import unittest

from brain import language_fixes as lf


class HelperTests(unittest.TestCase):

    def test_contractions(self):

        cases = {
            "whats my age": "what is my age",
            "What's my favorite food": "What is my favorite food",
            "who's my sister": "who is my sister",
            "hows the weather": "how is the weather",
            "wheres my file": "where is my file",
            "whatsapp is fine": "whatsapp is fine",
            "what is my age": "what is my age",
            "I live in Berlin": "I live in Berlin",
        }

        for text, expected in cases.items():
            self.assertEqual(lf.expand_contractions(text), expected, text)

    def test_texting_u_only_in_questions(self):

        self.assertEqual(lf.expand_contractions("do u have a father"),
                         "do you have a father")
        self.assertEqual(lf.expand_contractions("who created u"),
                         "who created you")

        for statement in ("my favorite letter is u", "I like u2",
                          "I study vitamin u", "U is a letter"):
            self.assertEqual(lf.expand_contractions(statement), statement)

        self.assertIsNone(lf.expand_contractions(None))
        self.assertEqual(lf.expand_contractions(""), "")

    def test_restore_case(self):

        self.assertEqual(
            lf.restore_case("alex morgan", "My name is Alex Morgan."),
            "Alex Morgan")
        self.assertEqual(
            lf.restore_case("bmw", "My favorite car is BMW."), "BMW")
        self.assertEqual(
            lf.restore_case("27/07/2004", "I was born on 27/07/2004"),
            "27/07/2004")
        self.assertEqual(lf.restore_case("zzz", "abc"), "zzz")
        self.assertIsNone(lf.restore_case(None, "abc"))
        self.assertEqual(lf.restore_case("", "abc"), "")
        self.assertEqual(lf.restore_case("a.b", "xA.Bx"), "A.B")

    def test_identity_answers(self):

        who = {
            "who created you": "personal project",
            "Who created you?": "personal project",
            "who created u": "personal project",
            "who made jarvis": "personal project",
            "who built you": "personal project",
            "Jarvis, who is your creator": "personal project",
            "what is your name": "JARVIS",
            "what's your name": "JARVIS",
            "who are you": "personal assistant",
            "introduce yourself": "personal assistant",
            "tell me about yourself": "personal assistant",
            "which model are you using": "gemma3:4b",
            "what model do you use": None,
            "are you chatgpt": "No, Sir",
            "are you openai": "No, Sir",
            "are you gemma": "gemma3:4b",
            "do you use the internet": "local database",
            "is my data safe": "local database",
        }

        for text, expected in who.items():

            answer = lf.answer_identity(text, "gemma3:4b")

            if expected is None:
                continue

            self.assertIsNotNone(answer, text)
            self.assertIn(expected, answer, text)
            self.assertNotIn("Stark", answer)

    def test_identity_leaves_other_questions_alone(self):

        for text in ("who am i", "what is my name", "what can you do",
                     "who are you doing this for", "what is the weather",
                     "who created the telephone", "tell me a joke",
                     "are you sure", "", "   "):
            self.assertIsNone(lf.answer_identity(text, "m"), text)

        self.assertIsNone(lf.answer_identity(None, "m"))

    def test_news_rewrites(self):

        cases = {
            "give me football news": "news about football",
            "tell me todays football news": "news about football",
            "Tell me today's football news": "news about football",
            "give me todays news": "latest news",
            "get me the headlines": "latest news",
            "read me the news today": "latest news",
            "show me the latest tech news": "news about tech",
            "give me news about the election": "news about the election",
            "tell me the news about space travel": "news about space travel",
            "i want the top business headlines": "news about business",
        }

        for text, expected in cases.items():
            self.assertEqual(lf.canonical_news(text), expected, text)

    def test_news_rewrite_leaves_other_text_alone(self):

        for text in ("give me a joke", "what is fake news",
                     "tell me about the news anchor",
                     "give me football news about madrid",
                     "give me the top five stories",
                     "weather in berlin", "news", "latest news",
                     "news about football", ""):
            self.assertEqual(lf.canonical_news(text), text, text)

        self.assertIsNone(lf.canonical_news(None))


try:
    from brain.web_router import WebRouter
    HAVE_WEB = True
except Exception:          # pragma: no cover
    HAVE_WEB = False


@unittest.skipUnless(HAVE_WEB, "WebRouter could not be imported")
class NewsRouterTests(unittest.TestCase):

    RSS = (
        b'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0">'
        b"<channel><title>Feed</title>"
        b"<item><title>Headline one</title></item>"
        b"<item><title>Headline two</title></item>"
        b"</channel></rss>"
    )

    def setUp(self):

        self.requested = []

        def fetch(url):
            self.requested.append(url)
            return self.RSS

        self.router = WebRouter(
            config_path=None, fetcher=fetch, search=lambda q, n: []
        )

    def test_rewritten_requests_match_the_real_patterns(self):

        for text in ("give me football news", "give me todays news",
                     "show me the latest tech news"):

            rewritten = lf.canonical_news(text)

            self.assertTrue(
                WebRouter._NEWS.fullmatch(rewritten)
                or WebRouter._NEWS_ABOUT.fullmatch(rewritten),
                (text, rewritten),
            )

    def test_natural_requests_now_reach_the_news_feeds(self):

        reply = self.router.handle("give me football news")
        self.assertIsNotNone(reply)
        self.assertIn("Headline one", reply)
        self.assertTrue(any("news.google.com" in u for u in self.requested))

        self.requested.clear()

        reply = self.router.handle("give me todays news")
        self.assertIn("Headline one", reply)
        self.assertTrue(any("bbci" in u for u in self.requested))

    def test_other_messages_are_not_hijacked(self):

        for text in ("give me a joke", "what is fake news",
                     "tell me about the news anchor"):
            self.assertIsNone(self.router.handle(text), text)


try:
    from brain import demo_mode
    from brain.ollama_brain import OllamaBrain
    HAVE_BRAIN = True
except Exception:          # pragma: no cover
    HAVE_BRAIN = False


@unittest.skipUnless(HAVE_BRAIN, "OllamaBrain could not be imported")
class BrainAccuracyTests(unittest.TestCase):

    def setUp(self):

        self.environment = demo_mode.create_demo_environment(
            private_words_path=os.devnull, register_cleanup=False
        )
        self.addCleanup(self.environment.cleanup)

        self.brain = OllamaBrain(demo=self.environment)
        demo_mode.seed_demo_memories(self.brain, embed=False)

    def expected_age(self):

        today = datetime.date.today()
        born = datetime.date(2000, 3, 12)

        return today.year - born.year - (
            (today.month, today.day) < (born.month, born.day)
        )

    def test_whats_my_age_is_calculated_not_invented(self):

        for text in ("whats my age", "what's my age", "what is my age",
                     "how old am i"):

            answer = self.brain.ask(text)

            self.assertIn(str(self.expected_age()), answer, text)
            self.assertNotIn("Calculating", answer, text)

    def test_names_keep_their_capital_letters(self):

        answer = self.brain.ask("what is my name")

        self.assertIn("Alex Morgan", answer)

        answer = self.brain.ask("whats my first name")

        self.assertIn("Alex", answer)

    def test_favorites_work_with_contractions(self):

        answer = self.brain.ask("whats my favorite food")
        self.assertIn("ramen", answer)

        answer = self.brain.ask("what's my favorite color")
        self.assertIn("teal", answer)

    def test_identity_questions_get_true_answers(self):

        for text in ("who created you", "who created u", "who are you"):

            answer = self.brain.ask(text)

            self.assertNotIn("Stark", answer, text)
            self.assertIn("JARVIS" if "are" in text else "personal project",
                          answer, text)

    def test_news_requests_use_the_web_router(self):

        seen = []

        def fetch(url):
            seen.append(url)
            return NewsRouterTests.RSS

        self.brain.web_router._fetch = fetch

        answer = self.brain.ask("give me football news")

        self.assertIn("Headline one", answer)
        self.assertTrue(seen)


if __name__ == "__main__":
    unittest.main()