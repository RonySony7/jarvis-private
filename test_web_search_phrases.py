import unittest

from brain import web_router

Router = next(
    value for value in vars(web_router).values()
    if isinstance(value, type) and "_SEARCH" in vars(value)
)


def offline(*args, **kwargs):
    raise OSError("offline in tests")


class WebSearchPhraseTests(unittest.TestCase):

    def searched(self, message):
        queries = []

        def search(query, max_results, timelimit=None):
            queries.append(query)
            return []

        Router(config_path=None, fetcher=offline, search=search).handle(message)
        return queries

    def test_new_phrases_search_the_web(self):
        for message in (
            "do a web search for real madrids next game",
            "can u do a web search on real madrids next game",
            "can you do a wed search for real madrids next game?",
            "google real madrids next game",
            "cn u google real madrids next game",
        ):
            with self.subTest(message=message):
                self.assertEqual(
                    self.searched(message), ["real madrids next game"]
                )

    def test_old_phrases_still_work(self):
        for message in (
            "search for cheap flights",
            "search the web for cheap flights",
            "search online for cheap flights",
            "web search cheap flights",
        ):
            with self.subTest(message=message):
                self.assertEqual(self.searched(message), ["cheap flights"])

    def test_other_google_messages_do_not_search(self):
        for message in (
            "google news",
            "google news about cars",
            "google is a big company",
            "what is google",
        ):
            with self.subTest(message=message):
                self.assertEqual(self.searched(message), [])


if __name__ == "__main__":
    unittest.main()
