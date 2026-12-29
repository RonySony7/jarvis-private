"""
Web search through named services only: DuckDuckGo first, then Yahoo.

The reply names the service that answered. A search that DuckDuckGo
does not answer has still been sent to it, and the reply says so.
When Yahoo answers where DuckDuckGo did not, DuckDuckGo is skipped
for 30 minutes. Nothing here tries to get around a bot check.
"""

import time

SKIP_SECONDS = 30 * 60
FIRST = ("duckduckgo", "DuckDuckGo")
SECOND = ("yahoo", "Yahoo")


class SearchRefused(Exception):
    """Neither service returned anything."""


class Results(list):

    def __init__(self, items, source):
        super().__init__(items)
        self.source = source


def run_ddgs(query, max_results, timelimit, backend):

    # Optional dependency, imported only when a web search is asked for.
    from ddgs import DDGS
    from ddgs.engines import ENGINES

    # An unknown backend would silently become "any service".
    if backend not in ENGINES["text"]:
        raise LookupError(f"search service {backend} is not available")

    return list(DDGS().text(
        query, max_results=max_results, timelimit=timelimit, backend=backend
    ))


class Search:

    def __init__(self, run=run_ddgs, clock=time.monotonic):
        self.run = run
        self.clock = clock
        self.skip_until = None

    def _ask(self, backend, query, max_results, timelimit):

        try:
            return self.run(query, max_results, timelimit, backend)

        except ImportError:
            raise

        # ddgs raises the same error for a refusal and for no results.
        except Exception:
            return []

    def __call__(self, query, max_results, timelimit=None):

        skipping = (
            self.skip_until is not None and self.clock() < self.skip_until
        )

        if not skipping:
            found = self._ask(FIRST[0], query, max_results, timelimit)

            if found:
                self.skip_until = None
                return Results(found, FIRST[1])

        found = self._ask(SECOND[0], query, max_results, timelimit)

        if not found:
            raise SearchRefused()

        if skipping:
            return Results(found, SECOND[1])

        self.skip_until = self.clock() + SKIP_SECONDS
        return Results(found, f"{SECOND[1]} ({FIRST[1]} did not answer)")
