"""
Tests for brain/file_router.py.

Everything happens inside a temporary folder. No real personal files
are read, and nothing is written outside the temporary folder.

Run from the project root:
    python .\\test_file_router.py
"""

import os
import tempfile
import unittest
from datetime import datetime

from brain.file_router import FileRouter, MAX_READ_CHARS


class FileRouterTests(unittest.TestCase):

    def setUp(self):

        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "approved")
        self.outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(self.root)
        os.makedirs(self.outside)

        self.write("test_note.txt", "The deadline for the project is 15 December.")
        self.write("budget.csv", "item,cost\nbooks,40\n")
        self.write("long.txt", "x" * (MAX_READ_CHARS + 500))
        self.write("empty.txt", "")
        self.write("photo.png", "not text")
        self.write(".env", "KEY=abc")
        self.write("my_password.txt", "hunter2")
        self.write("dup.txt", "one")
        self.write(os.path.join("sub", "dup.md"), "two")
        self.write(os.path.join("sub", "nested.txt"), "nested deadline text")

        with open(os.path.join(self.outside, "private.txt"), "w") as f:
            f.write("outside secret")

        self.log = os.path.join(self.tmp.name, "log.txt")

        self.router = FileRouter(
            config_path=None,
            log_path=self.log,
            folders=[self.root],
            clock=lambda: datetime(2026, 11, 15, 12, 0, 0),
        )

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, content):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)

    # ---------- list ----------

    def test_list_shows_readable_files_only(self):
        reply = self.router.handle("list my files")
        self.assertIn("test_note.txt", reply)
        self.assertIn("budget.csv", reply)
        self.assertNotIn("photo.png", reply)
        self.assertNotIn(".env", reply)
        self.assertNotIn("my_password.txt", reply)

    def test_list_variants(self):
        for phrase in ("show my files", "Jarvis, list my files?",
                       "list files", "show me all my files"):
            self.assertIsNotNone(self.router.handle(phrase), phrase)

    # ---------- read ----------

    def test_read_file(self):
        reply = self.router.handle("read file test_note.txt")
        self.assertIn("15 December", reply)

    def test_read_without_extension(self):
        self.assertIn("15 December", self.router.handle("read file test_note"))

    def test_read_is_case_insensitive(self):
        self.assertIn("15 December", self.router.handle("read file TEST_NOTE.TXT"))

    def test_read_truncates_long_file(self):
        reply = self.router.handle("read file long.txt")
        self.assertIn("shortened", reply)
        self.assertLess(len(reply), MAX_READ_CHARS + 200)

    def test_read_empty_file(self):
        self.assertIn("empty", self.router.handle("read file empty.txt"))

    def test_read_missing_file(self):
        self.assertIn("can't find", self.router.handle("read file nothing.txt"))

    def test_read_ambiguous_name(self):
        self.assertIn("More than one", self.router.handle("read file dup"))

    def test_read_subfolder_file_by_name(self):
        self.assertIn("nested", self.router.handle("read file nested.txt"))

    # ---------- safety ----------

    def test_refuses_path_traversal(self):
        for phrase in ("read file ..\\outside\\private.txt",
                       "read file ../outside/private.txt",
                       "read file a..b.txt",
                       "read file C:\\Windows\\win.ini",
                       "read file sub/dup.md"):
            reply = self.router.handle(phrase)
            self.assertNotIn("outside secret", reply, phrase)
            self.assertIn("approved folder", reply, phrase)

    def test_refuses_wildcards(self):
        self.assertIn("approved folder", self.router.handle("read file *.txt"))

    def test_refuses_secret_names(self):
        self.assertIn("not permitted", self.router.handle("read file .env"))
        self.assertIn("not permitted",
                      self.router.handle("read file my_password.txt"))

    def test_refuses_other_extensions(self):
        self.assertIn("only read", self.router.handle("read file photo.png"))
        self.assertIn("only read", self.router.handle("read file run.exe"))

    def test_symlink_escape_is_blocked(self):
        link = os.path.join(self.root, "escape.txt")
        try:
            os.symlink(os.path.join(self.outside, "private.txt"), link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        self.assertNotIn("escape.txt", self.router.handle("list my files"))
        self.assertNotIn("outside secret",
                         self.router.handle("read file escape.txt"))

    # ---------- find ----------

    def test_find_by_name(self):
        reply = self.router.handle("find file budget")
        self.assertIn("budget.csv", reply)

    def test_find_no_match(self):
        self.assertIn("no file", self.router.handle("find file zzz"))

    # ---------- search ----------

    def test_search_phrase_variants(self):
        for phrase in ("search file for deadline",
                       "search in files for deadline",
                       "search my files for deadline"):
            self.assertIn("test_note.txt", self.router.handle(phrase), phrase)

    def test_search_contents_with_snippet(self):
        reply = self.router.handle("search files for deadline")
        self.assertIn("test_note.txt", reply)
        self.assertIn("nested.txt", reply)
        self.assertIn("deadline", reply)

    def test_search_never_reads_blocked_files(self):
        self.assertIn("no files", self.router.handle("search files for hunter2"))
        self.assertIn("no files", self.router.handle("search files for KEY=abc"))

    def test_search_too_short(self):
        self.assertIn("at least", self.router.handle("search files for a"))

    # ---------- fallthrough ----------

    def test_unrelated_messages_return_none(self):
        for phrase in ("hello", "what is my name", "I like football",
                       "what is the weather in Berlin",
                       "search for python tutorials",
                       "open notepad", "tell me about files in Linux",
                       "read me a story", "", "   "):
            self.assertIsNone(self.router.handle(phrase), phrase)

    def test_non_string_returns_none(self):
        self.assertIsNone(self.router.handle(None))
        self.assertIsNone(self.router.handle(42))

    # ---------- folder / config / log ----------

    def test_missing_folder_is_reported(self):
        router = FileRouter(config_path=None, log_path=self.log,
                            folders=[os.path.join(self.tmp.name, "nope")])
        self.assertIn("approved folder", router.handle("list my files"))

    def test_broken_config_is_not_fatal(self):
        cfg = os.path.join(self.tmp.name, "files.json")
        with open(cfg, "w") as f:
            f.write("{not json")
        router = FileRouter(config_path=cfg, log_path=self.log)
        self.assertTrue(router.config_warnings)

    def test_config_adds_folder(self):
        cfg = os.path.join(self.tmp.name, "files.json")
        with open(cfg, "w") as f:
            f.write('{"folders": ["%s", 5]}' % self.root.replace("\\", "\\\\"))
        router = FileRouter(config_path=cfg, log_path=self.log)
        self.assertIn(self.root, router.folders)
        self.assertEqual(len(router.config_warnings), 1)

    def test_log_has_names_but_never_contents(self):
        self.router.handle("read file test_note.txt")
        self.router.handle("search files for deadline")
        with open(self.log, encoding="utf-8") as f:
            logged = f.read()
        self.assertIn("test_note.txt", logged)
        self.assertNotIn("15 December", logged)

    def test_unwritable_log_is_not_fatal(self):
        router = FileRouter(config_path=None,
                            log_path=os.path.join(self.tmp.name, "no", "log.txt"),
                            folders=[self.root])
        self.assertIn("15 December", router.handle("read file test_note.txt"))


if __name__ == "__main__":
    unittest.main()