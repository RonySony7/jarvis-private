"""
Tests for FileRouter.prepare_summary (the part of "summarise file"
that never touches the language model).

Everything happens inside a temporary folder.

Run from the project root:
    python .\\test_file_summary.py
"""

import os
import tempfile
import unittest
from datetime import datetime

from brain.file_router import FileRouter, MAX_SUMMARY_CHARS


class SummaryPreparationTests(unittest.TestCase):

    def setUp(self):

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.root = os.path.join(self.tmp.name, "approved")
        os.makedirs(self.root)

        self.write("report.txt", "Sales rose by ten percent in October.")
        self.write("long.txt", "word " * (MAX_SUMMARY_CHARS // 2))
        self.write("empty.txt", "")
        self.write("photo.png", "x")
        self.write(".env", "KEY=abc")

        self.log = os.path.join(self.tmp.name, "log.txt")

        self.router = FileRouter(
            config_path=None,
            log_path=self.log,
            folders=[self.root],
            clock=lambda: datetime(2026, 11, 15, 12, 0, 0),
        )

    def write(self, name, content):

        with open(os.path.join(self.root, name), "w",
                  encoding="utf-8") as f:
            f.write(content)

    def test_valid_request_returns_content(self):

        result = self.router.prepare_summary("summarise file report.txt")

        self.assertTrue(result["ok"])
        self.assertEqual(result["name"], "report.txt")
        self.assertIn("ten percent", result["content"])
        self.assertFalse(result["truncated"])

    def test_phrase_variants(self):

        for text in ("summarize file report.txt",
                     "Summarise the file report",
                     "give me a summary of file report.txt",
                     "summary of file report.txt?",
                     "please summarise file REPORT.TXT",
                     "sum up file report.txt"):

            result = self.router.prepare_summary(text)
            self.assertTrue(result and result["ok"], text)

    def test_long_file_is_cut_and_flagged(self):

        result = self.router.prepare_summary("summarise file long.txt")

        self.assertTrue(result["ok"])
        self.assertTrue(result["truncated"])
        self.assertLessEqual(len(result["content"]), MAX_SUMMARY_CHARS)

    def test_refusals_follow_the_read_rules(self):

        cases = {
            "summarise file ..\\\\secret.txt": "approved folder",
            "summarise file sub/x.txt": "approved folder",
            "summarise file C:\\\\Windows\\\\win.ini": "approved folder",
            "summarise file .env": "not permitted",
            "summarise file photo.png": "only read",
            "summarise file nothing.txt": "can't find",
            "summarise file empty.txt": "empty",
        }

        for text, expected in cases.items():

            result = self.router.prepare_summary(text)

            self.assertFalse(result["ok"], text)
            self.assertIn(expected, result["message"], text)

    def test_other_messages_are_not_summary_requests(self):

        for text in ("summarise this article for me",
                     "summarise the news",
                     "read file report.txt",
                     "what is my name",
                     "", "   "):

            self.assertIsNone(self.router.prepare_summary(text), text)

        self.assertIsNone(self.router.prepare_summary(None))
        self.assertIsNone(self.router.prepare_summary(7))

    def test_handle_ignores_summary_requests(self):

        self.assertIsNone(self.router.handle("summarise file report.txt"))

    def test_read_still_works_after_refactor(self):

        self.assertIn("ten percent",
                      self.router.handle("read file report.txt"))

    def test_log_has_name_but_never_contents(self):

        self.router.prepare_summary("summarise file report.txt")

        with open(self.log, encoding="utf-8") as f:
            logged = f.read()

        self.assertIn("summarise | report.txt", logged)
        self.assertNotIn("ten percent", logged)


if __name__ == "__main__":
    unittest.main()