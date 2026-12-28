import time
import unittest

from brain.holding_reply import HOLDING_LINE, ask_with_holding


class FakeBrain:

    def __init__(self, seconds, error=False):
        self.seconds = seconds
        self.error = error

    def ask(self, prompt):
        time.sleep(self.seconds)
        if self.error:
            raise RuntimeError("failed")
        return "done: " + prompt


class HoldingReplyTests(unittest.TestCase):

    def run_ask(self, brain):
        shown = []
        reply = ask_with_holding(brain, "hi", delay=0.1, show=shown.append)
        return reply, shown

    def test_quick_reply_shows_nothing_extra(self):
        reply, shown = self.run_ask(FakeBrain(0))
        time.sleep(0.2)
        self.assertEqual((reply, shown), ("done: hi", []))

    def test_slow_reply_shows_the_line_once(self):
        reply, shown = self.run_ask(FakeBrain(0.3))
        self.assertEqual((reply, shown), ("done: hi", [HOLDING_LINE]))

    def test_quick_error_leaves_no_late_line(self):
        shown = []
        with self.assertRaises(RuntimeError):
            ask_with_holding(
                FakeBrain(0, True), "hi", delay=0.1, show=shown.append
            )
        time.sleep(0.2)
        self.assertEqual(shown, [])


if __name__ == "__main__":
    unittest.main()
