"""
Tests for brain/demo_mode.py and the demo wiring in OllamaBrain.

The key test is the proof that demo mode never opens the real database:
every SQLite file opened while the demo brain is built, filled and used
is recorded, and all of them must be inside the temporary demo folder.

Run from the project root:
    python .\\test_demo_mode.py
"""

import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from brain import demo_mode

REAL_DATABASE = os.path.abspath(os.path.join("memory", "jarvis_memory.db"))


def inside(path, folder):

    path = os.path.normcase(os.path.abspath(path))
    folder = os.path.normcase(os.path.abspath(folder))

    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:
        # Windows: paths on different drives cannot be compared,
        # and different drives are certainly not "inside".
        return False


class DemoEnvironmentTests(unittest.TestCase):

    def setUp(self):

        self.environment = demo_mode.create_demo_environment(
            private_words_path=os.devnull, register_cleanup=False
        )
        self.addCleanup(self.environment.cleanup)

    def test_everything_lives_in_one_temporary_folder(self):

        env = self.environment

        for path in (env.database, env.notes, env.log, env.files,
                     env.assignments):
            self.assertTrue(inside(path, env.root), path)

        self.assertTrue(os.path.isdir(env.files))
        self.assertTrue(os.path.isdir(env.assignments))
        self.assertFalse(os.path.exists(env.database))

        self.assertNotEqual(os.path.abspath(env.database), REAL_DATABASE)
        self.assertFalse(inside(env.root, "memory"))

    def test_inside_treats_different_drives_as_outside(self):

        with mock.patch(
            "os.path.commonpath",
            side_effect=ValueError("Paths don't have the same drive"),
        ):
            self.assertFalse(inside("C:\\Temp\\a", "E:\\JARVIS"))

    def test_user_name_is_masked_only_as_a_whole_word(self):

        with mock.patch.dict(os.environ, {"USERNAME": "rony"}):
            masked = self.environment.mask(
                "It is ironic, irony and Rony here, RONY's file"
            )

        self.assertEqual(
            masked, "It is ironic, irony and demo here, demo's file"
        )

    def test_demo_files_exist_and_are_made_up(self):

        names = sorted(os.listdir(self.environment.files))

        self.assertEqual(names, sorted(demo_mode.DEMO_FILES))

    def test_cleanup_removes_everything(self):

        root = self.environment.root
        self.environment.cleanup()

        self.assertFalse(os.path.exists(root))

    def test_demo_profile_is_complete_and_made_up(self):

        texts = [t for t, _ in demo_mode.DEMO_MEMORIES]

        self.assertIn("My name is Alex Morgan.", texts)
        self.assertEqual(len(texts), len(set(texts)))

        for _, kind in demo_mode.DEMO_MEMORIES:
            self.assertIn(kind, ("personal_information", "preference"))

    def test_mask_hides_paths_user_and_private_words(self):

        env = self.environment
        env.private_words = ("Secretword",)

        home = os.path.expanduser("~")
        user = os.environ.get("USERNAME") or os.environ.get("USER") or ""

        text = (
            f"Saved, Sir: {os.path.join(env.assignments, 'essay_v1.docx')}\n"
            f"also {env.root.replace(chr(92), '/')}/x and "
            f"{home}\\Documents\\a.txt and SECRETWORD here"
        )

        masked = env.mask(text)

        self.assertNotIn(env.root, masked)
        self.assertNotIn(env.root.replace("\\", "/"), masked)
        self.assertNotIn("Secretword".lower(), masked.lower())
        self.assertIn("[hidden]", masked)

        if home not in ("~", os.sep, ""):
            self.assertNotIn(home.lower(), masked.lower())

        if len(user) >= 4:
            self.assertNotIn(user.lower(), masked.lower())

        self.assertEqual(env.mask("nothing personal here"),
                         "nothing personal here")
        self.assertIsNone(env.mask(None))

    def test_seeding_survives_a_missing_embedding_model(self):

        calls = []

        class FakeVectors:

            def create_embedding(self, text):
                raise ConnectionError("no model")

            def store_embedding(self, memory_id, embedding):
                calls.append(memory_id)

        class FakeBrain:

            vector_memory = FakeVectors()
            saved = []

            def save_memory(self, content, category):
                self.saved.append((content, category))
                return len(self.saved)

        brain = FakeBrain()

        count = demo_mode.seed_demo_memories(brain, embed=True)

        self.assertEqual(count, len(demo_mode.DEMO_MEMORIES))
        self.assertEqual(len(brain.saved), count)
        self.assertEqual(calls, [])


try:
    from brain.ollama_brain import OllamaBrain
    HAVE_BRAIN = True
except Exception:          # pragma: no cover
    HAVE_BRAIN = False


@unittest.skipUnless(HAVE_BRAIN, "OllamaBrain could not be imported")
class DemoBrainProofTests(unittest.TestCase):

    def setUp(self):

        self.environment = demo_mode.create_demo_environment(
            private_words_path=os.devnull, register_cleanup=False
        )
        self.addCleanup(self.environment.cleanup)

        self.opened = []
        real_connect = sqlite3.connect

        def spy(database, *args, **kwargs):
            self.opened.append(os.path.abspath(str(database)))
            return real_connect(database, *args, **kwargs)

        patcher = mock.patch("sqlite3.connect", spy)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.real_before = (
            os.stat(REAL_DATABASE).st_mtime_ns, os.stat(REAL_DATABASE).st_size
        ) if os.path.exists(REAL_DATABASE) else None

        self.brain = OllamaBrain(demo=self.environment)
        demo_mode.seed_demo_memories(self.brain, embed=False)

    def test_the_real_database_is_never_opened(self):

        self.brain.ask("what is my name")
        self.brain.ask("list my files")

        self.assertTrue(self.opened, "no database was opened at all")

        for path in self.opened:
            self.assertTrue(inside(path, self.environment.root), path)
            self.assertNotEqual(path, REAL_DATABASE)

        after = (
            os.stat(REAL_DATABASE).st_mtime_ns, os.stat(REAL_DATABASE).st_size
        ) if os.path.exists(REAL_DATABASE) else None

        self.assertEqual(self.real_before, after)

    def test_demo_answers_come_from_the_made_up_profile(self):

        answer = self.brain.ask("what is my name").lower()

        self.assertIn("alex morgan", answer)

    def test_demo_files_folder_is_used(self):

        answer = self.brain.ask("list my files")

        self.assertIn("project_ideas.txt", answer)
        self.assertNotIn("test_note", answer)

    def test_every_data_location_is_temporary(self):

        env = self.environment

        self.assertTrue(inside(self.brain.command_router.notes_path,
                               env.root))
        self.assertTrue(inside(self.brain.command_router.log_path, env.root))
        self.assertTrue(inside(self.brain.assignment_engine.output_root,
                               env.root))
        self.assertEqual([os.path.abspath(f)
                          for f in self.brain.file_router.folders],
                         [os.path.abspath(env.files)])
        self.assertEqual(self.brain.web_router.default_city,
                         demo_mode.DEMO_CITY)

    def test_normal_mode_still_uses_the_normal_paths(self):

        normal_dir = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(
            normal_dir, ignore_errors=True))

        cwd = os.getcwd()
        os.chdir(normal_dir)
        self.addCleanup(os.chdir, cwd)
        os.makedirs("memory")

        brain = OllamaBrain()

        self.assertEqual(brain.memory.database_path,
                         "memory/jarvis_memory.db")
        self.assertIsNone(brain.demo)


if __name__ == "__main__":
    unittest.main()