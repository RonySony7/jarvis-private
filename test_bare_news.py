import unittest

from brain.language_fixes import canonical_news


class BareNewsTests(unittest.TestCase):

    def test_topic_requests_without_a_verb(self):
        cases = {
            "football news": "football",
            "Football updates": "football",
            "sports news?": "sports",
            "tech updates": "tech",
            "movie news": "movie",
            "movies updates": "movies",
            "latest football news": "football",
            "football news today": "football",
            "any sports updates": "sports",
            "what is the tech news": "tech",
            "football news updates": "football",
            "give me football updates": "football",
        }
        for message, topic in cases.items():
            with self.subTest(message=message):
                self.assertEqual(
                    canonical_news(message), f"news about {topic}"
                )

    def test_breaking_news_is_the_latest_headlines(self):
        self.assertEqual(canonical_news("breaking news"), "latest news")

    def test_other_messages_are_left_alone(self):
        for message in (
            "good news",
            "fake news",
            "i love football news",
            "i have bad news",
            "software updates",
            "windows updates",
            "any updates",
            "football",
            "write an essay about sports news",
        ):
            with self.subTest(message=message):
                self.assertEqual(canonical_news(message), message)


if __name__ == "__main__":
    unittest.main()
