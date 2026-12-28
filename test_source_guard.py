import io
import json
import unittest
from unittest import mock

from brain import demo_mode
from brain.ollama_brain import OllamaBrain
from brain.source_guard import NOT_LOOKED_UP, guard_sources

FAKE = "Headlines:\n- Something happened\nSource: Google News (Worldwide)"


class SourceGuardTests(unittest.TestCase):

    def test_claimed_sources_are_replaced(self):
        for answer in (
            FAKE,
            "**Source:** BBC News",
            "It rained. (Source: BBC)",
            "Sources:\n1. Reuters",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(
                    guard_sources("good news", answer), NOT_LOOKED_UP
                )

    def test_headlines_without_a_source_are_replaced(self):
        for answer in (
            "Certainly, Sir. Here are some positive news headlines:\n\n"
            "- Global Startup Funding Hits Record High - Bloomberg",
            "Here are some headlines regarding good news:\n- A - BBC",
            "Latest headlines:\n- A - Reuters",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(
                    guard_sources("good news", answer), NOT_LOOKED_UP
                )

    def test_requested_example_headlines_are_left_alone(self):
        answer = "Here are three headlines:\n- Cat elected mayor"
        self.assertEqual(
            guard_sources("write three example headlines", answer), answer
        )

    def test_ordinary_replies_are_left_alone(self):
        for answer in (
            "Very good, Sir.",
            "That is good news, Sir.",
            "Here is a study tip: test yourself often.",
            "The source of the Nile is disputed: here is why.",
            "Open-source: code anyone may read.",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(guard_sources("hello", answer), answer)

    def test_questions_about_sources_are_left_alone(self):
        self.assertEqual(
            guard_sources("how do i cite a website", FAKE), FAKE
        )

    def test_the_brain_replaces_it_in_reply_and_history(self):
        demo = demo_mode.create_demo_environment()
        brain = OllamaBrain(demo=demo)
        reply = io.BytesIO(json.dumps({"response": FAKE}).encode())

        with mock.patch("urllib.request.urlopen", return_value=reply):
            answer = brain.ask("good news")

        self.assertEqual(answer, NOT_LOOKED_UP)
        self.assertEqual(
            brain.conversation_history[-1]["content"], NOT_LOOKED_UP
        )


if __name__ == "__main__":
    unittest.main()
