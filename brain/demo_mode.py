"""
Demo mode for JARVIS: a fake person, a throw-away database and temporary
folders, so screenshots and recordings can never show real data.

Start it with:   python .\\main.py --demo

What demo mode does:
  * uses a NEW empty database inside a temporary folder (the real
    database file is never opened), filled with a made-up profile
  * notes, logs, the approved files folder and the assignments folder
    are temporary too, with a few made-up files
  * the default weather city is the made-up person's city
  * everything JARVIS prints goes through a mask that replaces your
    Windows user name, your home folder, the temporary folder and any
    words from your private word list
  * the temporary folder is deleted when JARVIS exits

Nothing here contains real personal data.
"""

import atexit
import os
import re
import shutil
import tempfile
from dataclasses import dataclass

DEMO_NAME = "Alex Morgan"
DEMO_CITY = "Hamburg"

MASK_ROOT = "C:\\Demo"
MASK_HOME = "C:\\Users\\demo"
MASK_WORD = "[hidden]"

# (text, kind). kind is "personal_information" or "preference".
DEMO_MEMORIES = (
    ("My name is Alex Morgan.", "personal_information"),
    ("I was born on 12/03/2000", "personal_information"),
    ("I live in Hamburg.", "personal_information"),
    ("I study computer science.", "personal_information"),
    ("I work at Northwind Analytics.", "personal_information"),
    ("My favorite color is teal.", "preference"),
    ("My favorite food is ramen.", "preference"),
    ("My favorite sport is football.", "preference"),
    ("I like hiking.", "preference"),
    ("I like jazz music.", "preference"),
    ("I dislike mushrooms.", "preference"),
    ("I dislike horror movies.", "preference"),
)

DEMO_FILES = {
    "project_ideas.txt": (
        "Project ideas\n"
        "1. A budgeting tool that reads a bank export and groups spending.\n"
        "2. A study planner that turns deadlines into weekly tasks.\n"
        "3. A small weather dashboard for a university project.\n"
        "The deadline for the first draft is 15 December.\n"
    ),
    "reading_list.md": (
        "# Reading list\n"
        "- Clean Code\n"
        "- Designing Data-Intensive Applications\n"
        "- The Pragmatic Programmer\n"
    ),
    "meeting_notes.txt": (
        "Team meeting\n"
        "Agreed to finish the database design by Friday.\n"
        "Next review: Monday at 10:00.\n"
    ),
    "budget.csv": (
        "item,cost\n"
        "books,40\n"
        "transport,55\n"
        "software,20\n"
    ),
}

_CATEGORY_NAMES = {
    "personal_information": "PERSONAL_INFORMATION",
    "preference": "PREFERENCE",
    "general": "GENERAL",
}


def _variants(path):
    """The same path written with backslashes and with slashes."""

    return {path, path.replace("\\", "/"), path.replace("/", "\\")}


@dataclass
class DemoEnvironment:

    root: str
    database: str
    notes: str
    log: str
    files: str
    assignments: str
    default_city: str = DEMO_CITY
    private_words: tuple = ()

    def mask_rules(self):
        """(text to find, replacement) pairs, longest first."""

        rules = []

        for needle in _variants(self.root):
            rules.append((re.escape(needle), MASK_ROOT))

        home = os.path.expanduser("~")

        if home and home not in ("~", os.sep):
            for needle in _variants(home):
                rules.append((re.escape(needle), MASK_HOME))

        user = os.environ.get("USERNAME") or os.environ.get("USER") or ""

        if len(user) >= 4:
            rules.append((
                r"(?<![A-Za-z0-9])" + re.escape(user)
                + r"(?![A-Za-z0-9])",
                "demo",
            ))

        for word in self.private_words:
            if word.strip():
                rules.append((re.escape(word.strip()), MASK_WORD))

        return sorted(rules, key=lambda rule: -len(rule[0]))

    def mask(self, text):
        """Hides anything personal in text before it reaches the screen."""

        if not isinstance(text, str):
            return text

        for needle, replacement in self.mask_rules():

            text = re.sub(
                needle, lambda m: replacement, text,
                flags=re.IGNORECASE,
            )

        return text

    def cleanup(self):

        shutil.rmtree(self.root, ignore_errors=True)


def _read_private_words(path):

    try:

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return tuple(w.strip() for w in f.read().splitlines()
                         if w.strip())

    except OSError:
        return ()


def create_demo_environment(
    base=None,
    private_words_path=None,
    register_cleanup=True,
):
    """Creates the temporary demo folders and the demo files."""

    root = tempfile.mkdtemp(prefix="jarvis_demo_", dir=base)

    environment = DemoEnvironment(
        root=root,
        database=os.path.join(root, "demo_memory.db"),
        notes=os.path.join(root, "notes.txt"),
        log=os.path.join(root, "command_log.txt"),
        files=os.path.join(root, "files"),
        assignments=os.path.join(root, "assignments"),
        private_words=_read_private_words(
            private_words_path
            or os.path.join(os.path.expanduser("~"), "JARVIS_private",
                            "private_words.txt")
        ),
    )

    os.makedirs(environment.files)
    os.makedirs(environment.assignments)

    for name, content in DEMO_FILES.items():

        with open(os.path.join(environment.files, name), "w",
                  encoding="utf-8", newline="\n") as f:
            f.write(content)

    if register_cleanup:
        atexit.register(environment.cleanup)

    return environment


def seed_demo_memories(brain, embed=True):
    """
    Fills the demo database with the made-up profile. Returns how many
    memories were saved. Embeddings are created so semantic search works;
    if the embedding model is not available they are skipped.
    """

    from memory.memory_manager import MemoryCategory

    saved = 0

    for content, kind in DEMO_MEMORIES:

        category = getattr(MemoryCategory, _CATEGORY_NAMES[kind])
        memory_id = brain.save_memory(content, category)
        saved += 1

        if not embed:
            continue

        try:

            embedding = brain.vector_memory.create_embedding(content)
            brain.vector_memory.store_embedding(memory_id, embedding)

        except Exception:
            embed = False

    return saved