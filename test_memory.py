import os
import unittest

from memory.memory_manager import MemoryManager


TEST_DATABASE = "memory/test_memory.db"


class TestMemoryManager(unittest.TestCase):

    def setUp(self):
        if os.path.exists(TEST_DATABASE):
            os.remove(TEST_DATABASE)

        self.memory = MemoryManager(TEST_DATABASE)

    def tearDown(self):
        if os.path.exists(TEST_DATABASE):
            os.remove(TEST_DATABASE)

    def test_database_starts_empty(self):
        memories = self.memory.get_memories()

        self.assertEqual(memories, [])

    def test_save_memory_returns_id(self):
        memory_id = self.memory.save_memory(
            "My favorite color is blue.",
            "preference"
        )

        self.assertEqual(memory_id, 1)

    def test_get_memories(self):
        self.memory.save_memory(
            "My favorite color is blue.",
            "preference"
        )

        memories = self.memory.get_memories()

        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0][1], "My favorite color is blue.")
        self.assertEqual(memories[0][2], "preference")

    def test_get_memories_by_category(self):
        self.memory.save_memory(
            "My favorite color is blue.",
            "preference"
        )

        self.memory.save_memory(
            "My name is Rony.",
            "personal_information"
        )

        preferences = self.memory.get_memories_by_category(
            "preference"
        )

        self.assertEqual(len(preferences), 1)
        self.assertEqual(
            preferences[0][1],
            "My favorite color is blue."
        )

    def test_search_memories(self):
        self.memory.save_memory(
            "My favorite color is blue.",
            "preference"
        )

        results = self.memory.search_memories("color")

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0][1],
            "My favorite color is blue."
        )

    def test_update_memory(self):
        memory_id = self.memory.save_memory(
            "My favorite color is blue.",
            "preference"
        )

        result = self.memory.update_memory(
            memory_id,
            "My favorite color is green.",
            "preference"
        )

        self.assertTrue(result)

        memories = self.memory.get_memories()

        self.assertEqual(
            memories[0][1],
            "My favorite color is green."
        )

    def test_update_missing_memory(self):
        result = self.memory.update_memory(
            999,
            "This memory does not exist.",
            "test"
        )

        self.assertFalse(result)

    def test_delete_memory(self):
        memory_id = self.memory.save_memory(
            "Temporary memory.",
            "test"
        )

        result = self.memory.delete_memory(memory_id)

        self.assertTrue(result)
        self.assertEqual(self.memory.get_memories(), [])

    def test_delete_missing_memory(self):
        result = self.memory.delete_memory(999)

        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()