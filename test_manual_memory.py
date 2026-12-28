import unittest
from unittest import mock

from brain import demo_mode, manual_memory
from brain.ollama_brain import OllamaBrain
from memory.memory_manager import MemoryCategory

PREF = MemoryCategory.PREFERENCE
PERSONAL = MemoryCategory.PERSONAL_INFORMATION


class ManualMemoryTests(unittest.TestCase):

    def setUp(self):
        demo = demo_mode.create_demo_environment()
        self.brain = OllamaBrain(demo=demo)
        vectors = self.brain.vector_memory
        self.embed = mock.patch.object(
            vectors, "create_embedding", side_effect=lambda text: [len(text)]
        ).start()
        self.addCleanup(mock.patch.stopall)

    def active(self):
        return [m[1] for m in self.brain.memory.get_memories()]

    def test_contradiction_is_deactivated(self):
        manual_memory.remember(self.brain, "I like football.", PREF)
        reply = manual_memory.remember(self.brain, "I hate football.", PREF)
        self.assertEqual(self.active(), ["I hate football."])
        self.assertIn("replaced by this", reply)

    def test_two_favorites_both_stay(self):
        for sport in ("tennis", "football"):
            manual_memory.remember(
                self.brain, f"My favorite sport is {sport}.", PREF
            )
        self.assertEqual(len(self.active()), 2)

    def test_newer_personal_fact_replaces_older(self):
        manual_memory.remember(self.brain, "I live in Testville.", PERSONAL)
        manual_memory.remember(self.brain, "I live in Sample City.", PERSONAL)
        self.assertEqual(self.active(), ["I live in Sample City."])

    def test_remember_creates_an_embedding(self):
        manual_memory.remember(self.brain, "I like tea.", PREF)
        memory_id = self.brain.memory.get_memories()[0][0]
        self.assertEqual(
            self.brain.vector_memory.get_embedding(memory_id), [11]
        )

    def test_repeated_preference_keeps_only_the_newest(self):
        manual_memory.remember(self.brain, "I like tea.", PREF)
        manual_memory.remember(self.brain, "I like tea.", PREF)
        self.assertEqual(self.active(), ["I like tea."])

    def test_duplicate_note_is_not_saved_twice(self):
        note = "The spare key is in the blue box."
        manual_memory.remember(self.brain, note, MemoryCategory.GENERAL)
        reply = manual_memory.remember(
            self.brain, note, MemoryCategory.GENERAL
        )
        self.assertEqual(reply, "That is already stored.")
        self.assertEqual(self.active(), [note])

    def test_automatic_memory_still_stores(self):
        result = (
            '{"should_remember": true, "memory_type": "new", '
            '"content": "I like tea.", "category": "preference"}'
        )
        with mock.patch.object(
            self.brain.memory_extractor, "extract", return_value=result
        ):
            self.brain.create_automatic_memory("I like tea.")
        self.assertEqual(self.active(), ["I like tea."])

    def test_update_refreshes_embedding_and_handles_contradiction(self):
        manual_memory.remember(self.brain, "I like tea.", PREF)
        manual_memory.remember(self.brain, "I like football.", PREF)
        first = self.brain.memory.get_memories()[0][0]
        manual_memory.update(self.brain, first, "I hate football.", PREF)
        self.assertEqual(self.active(), ["I hate football."])
        self.assertEqual(
            self.brain.vector_memory.get_embedding(first), [16]
        )

    def test_ollama_down_still_saves_and_says_so(self):
        self.embed.side_effect = OSError("offline")
        reply = manual_memory.remember(self.brain, "I like tea.", PREF)
        self.assertEqual(self.active(), ["I like tea."])
        self.assertIn("search index could not be updated", reply)


if __name__ == "__main__":
    unittest.main()
