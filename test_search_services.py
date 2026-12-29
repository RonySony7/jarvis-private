import unittest

from brain import search_services, web_router

Router = next(
    value for value in vars(web_router).values()
    if isinstance(value, type) and "_SEARCH" in vars(value)
)

HIT = [{"title": "A title", "body": "Text", "href": "https://example.com"}]


class SearchServiceTests(unittest.TestCase):

    def setUp(self):
        self.now = 0.0
        self.asked = []
        self.working = {"duckduckgo", "yahoo"}
        self.search = search_services.Search(
            run=self.run_fake, clock=lambda: self.now
        )

    def run_fake(self, query, max_results, timelimit, backend):
        self.asked.append(backend)
        if backend not in self.working:
            raise RuntimeError("No results found.")
        return HIT

    def test_duckduckgo_is_tried_first(self):
        self.assertEqual(self.search("x", 5).source, "DuckDuckGo")
        self.assertEqual(self.asked, ["duckduckgo"])

    def test_yahoo_answers_and_the_reply_says_so(self):
        self.working = {"yahoo"}
        source = self.search("x", 5).source
        self.assertEqual(source, "Yahoo (DuckDuckGo did not answer)")

    def test_duckduckgo_is_skipped_then_tried_again(self):
        self.working = {"yahoo"}
        self.search("x", 5)
        self.asked.clear()
        self.assertEqual(self.search("y", 5).source, "Yahoo")
        self.assertEqual(self.asked, ["yahoo"])
        self.now = search_services.SKIP_SECONDS + 1
        self.working = {"duckduckgo"}
        self.assertEqual(self.search("z", 5).source, "DuckDuckGo")

    def test_both_failing_skips_nothing(self):
        self.working = set()
        with self.assertRaises(search_services.SearchRefused):
            self.search("x", 5)
        self.assertIsNone(self.search.skip_until)

    def test_the_router_names_the_service(self):
        self.working = {"yahoo"}
        router = Router(config_path=None, search=self.search)
        reply = router.handle("search for cheap flights")
        self.assertIn("Source: Yahoo (DuckDuckGo did not answer)", reply)

    def test_the_router_reports_refusals(self):
        self.working = set()
        router = Router(config_path=None, search=self.search)
        reply = router.handle("search for cheap flights")
        self.assertIn("Neither DuckDuckGo nor Yahoo", reply)


if __name__ == "__main__":
    unittest.main()
