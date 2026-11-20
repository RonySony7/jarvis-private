"""
Tests for brain/compound.py (pure text splitting, nothing is run).

Run from the project root:
    python .\\test_compound.py
"""

import unittest

from brain.compound import split_compound


class CompoundTests(unittest.TestCase):

    def test_splits_simple_pairs(self):

        cases = {
            "weather in berlin and what time is it":
                ["weather in berlin", "what time is it"],
            "what's the weather in Berlin and what's the time in Tokyo":
                ["what's the weather in Berlin", "what's the time in Tokyo"],
            "open notepad and what time is it":
                ["open notepad", "what time is it"],
            "list my files; what time is it":
                ["list my files", "what time is it"],
            "what's the weather in berlin, and then what time is it?":
                ["what's the weather in berlin", "what time is it"],
            "Jarvis, please open notepad then open calculator":
                ["Jarvis, please open notepad", "open calculator"],
            "set a timer for 5 minutes and also read my notes":
                ["set a timer for 5 minutes", "read my notes"],
        }

        for text, expected in cases.items():
            self.assertEqual(split_compound(text), expected, text)

    def test_three_parts(self):

        self.assertEqual(
            split_compound(
                "weather in berlin and time in tokyo and open notepad"
            ),
            ["weather in berlin", "time in tokyo", "open notepad"],
        )

    def test_place_commas_are_not_split(self):

        self.assertEqual(
            split_compound(
                "weather in kochi, kerala and what time is it"
            ),
            ["weather in kochi, kerala", "what time is it"],
        )

    def test_names_containing_and_are_not_split(self):

        for text in ("weather in trinidad and tobago",
                     "weather in bosnia and herzegovina",
                     "open notepad and paint"):
            self.assertIsNone(split_compound(text), text)

    def test_ordinary_conversation_is_never_split(self):

        for text in (
            "tell me why cats purr and what they eat",
            "what is the capital of france and what is the capital of spain",
            "I like tea and what is coffee",
            "note that I need milk and what to bring",
            "remind me in 5 minutes to call mom and what is the weather",
            "note that tea and then open notepad",
            "do I like football and what is my name",
        ):
            self.assertIsNone(split_compound(text), text)

    def test_single_requests_are_not_split(self):

        for text in ("what time is it", "weather in berlin",
                     "open notepad", "list my files"):
            self.assertIsNone(split_compound(text), text)

    def test_limits_and_bad_input(self):

        self.assertIsNone(split_compound(None))
        self.assertIsNone(split_compound(42))
        self.assertIsNone(split_compound(""))
        self.assertIsNone(split_compound("   "))
        self.assertIsNone(split_compound(
            "open a and open b and open c and open d and open e"
        ))
        self.assertIsNone(split_compound("what time is it " * 40 + "and open x"))


if __name__ == "__main__":
    unittest.main()