import unittest

from brain.language_fixes import canonical_news


class NewsPhraseTests(unittest.TestCase):

    def test_me_is_optional(self):
        for text in ("give football news", "show football news"):
            self.assertEqual(canonical_news(text), "news about football")

    def test_texting_lead_in(self):
        self.assertEqual(
            canonical_news("cn u give football news"),
            "news about football",
        )

    def test_other_messages_are_unchanged(self):
        for text in ("give me a recipe", "show my notes",
                     "read the news file", "tell a joke"):
            self.assertEqual(canonical_news(text), text)


if __name__ == "__main__":
    unittest.main()