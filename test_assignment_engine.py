"""
Tests for brain/assignment_engine.py and brain/doc_writers.py.

A fake model is used, so no Ollama is needed. Files are written only
inside a temporary folder.

Run from the project root:
    python .\\test_assignment_engine.py
"""

import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timedelta

from brain import assignment_engine as ae
from brain import doc_writers
from brain.assignment_engine import AssignmentEngine

try:
    import docx
    import pptx
    HAVE_OFFICE = True
except ImportError:
    HAVE_OFFICE = False


def sentences(heading, words):

    out = []
    count = 0
    k = 0

    while count < words:
        k += 1
        sentence = (
            f"Point {k} of {heading} explains one idea in clear and "
            "simple terms for every reader."
        )
        out.append(sentence)
        count += len(sentence.split())

    return " ".join(out)


class FakeModel:

    def __init__(self):

        self.calls = []
        self.section_words = None
        self.extra_text = ""
        self.rule_answer = "YES"
        self.junk_plan = False
        self.bad_code_first = False
        self.code_attempts = {}
        self.fail = False
        self.short_first = False
        self.section_calls = {}

    def __call__(self, system, prompt, max_tokens, temperature):

        self.calls.append(prompt)

        if self.fail:
            raise OSError("model down")

        if "section headings" in prompt:

            if self.junk_plan:
                return "I think a good plan would be to write well."

            return ("1. Introduction\n2. Background\n3. Analysis\n"
                    "4. Conclusion")

        if "slide titles" in prompt:

            n = int(re.search(r"exactly (\d+) slide titles", prompt).group(1))

            if self.junk_plan:
                return "no list here"

            titles = [f"{i}. Topic {i}" for i in range(1, n)]
            titles.append(f"{n}. Conclusion")

            return "\n".join(titles)

        if "Write ONLY the section" in prompt:

            heading = re.search(r'section "([^"]+)"', prompt).group(1)
            between = re.search(r"between (\d+) and (\d+) words", prompt)
            about = re.search(r"about (\d+) words", prompt)

            self.section_calls[heading] = self.section_calls.get(heading, 0) + 1

            if between:
                words = (int(between.group(1)) + int(between.group(2))) // 2
            else:
                words = int(about.group(1))

            if self.short_first and not between:
                words = 10

            return sentences(heading, words) + " " + self.extra_text

        if "Does the text follow the rule" in prompt:
            return self.rule_answer

        if "Reply in exactly this format" in prompt:
            return ("- first short point\n- second short point\n"
                    "- third short point about something longer than "
                    "fifteen words in total so that it needs to be cut "
                    "down by the helper function okay\n"
                    "Notes: Say this out loud. Then move on.")

        if "section headings" not in prompt and "Plan a small" in prompt:

            if self.junk_plan:
                return "nothing useful"

            return ("main.py | entry point\nutils.py | helpers\n"
                    "../evil.py | bad path\ntest_main.py | tests")

        if "Write the complete content of the file" in prompt:

            path = re.search(r"file (\S+) \(", prompt).group(1)

            self.code_attempts[path] = self.code_attempts.get(path, 0) + 1

            if (self.bad_code_first and path == "main.py"
                    and self.code_attempts[path] == 1):
                return "```python\ndef broken(:\n    pass\n```"

            return f"```python\n# {path}\nprint('ok')\n```"

        return ""


class EngineTests(unittest.TestCase):

    def setUp(self):

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.root = os.path.join(self.tmp.name, "assignments")
        self.log = os.path.join(self.tmp.name, "log.txt")
        self.now = datetime(2026, 11, 16, 10, 0, 0)
        self.model = FakeModel()
        self.progress = []

        self.engine = AssignmentEngine(
            self.model,
            output_root=self.root,
            clock=lambda: self.now,
            progress=self.progress.append,
            log_path=self.log,
        )

    def essay_to_summary(self, details="default", start=None):

        self.engine.handle(start or "write an essay on climate change")

        return self.engine.handle(details)

    # ---------- helpers ----------

    def test_helpers(self):

        self.assertEqual(ae.count_words("Hello, world. It's fine."), 4)
        self.assertEqual(ae.slugify("Climate Change: A Study!"),
                         "climate-change-a-study")
        self.assertEqual(ae.slugify("!!!"), "assignment")

        for text in ("as shown (Smith, 2019) here", "(Smith et al., 2020)",
                     "(Smith and Jones, 2018)", "(Smith & Jones 2018)",
                     "(Smith, 2019, p. 4)"):
            new, count = ae.scrub_citations(text)
            self.assertEqual(count, 1, text)
            self.assertIn("[add source]", new)

        new, count = ae.scrub_citations("(see figure 3) and (in 2019)")
        self.assertEqual(count, 0)

        cleaned = ae.clean_generated(
            "Sure, here is the section:\n## Introduction\n**Bold** text.\n"
            "(Word count: 120)", "Introduction")
        self.assertEqual(cleaned, "Bold text.")

        self.assertEqual(
            ae.parse_numbered_list("1. A\n2. **B**\n3) C\n4. D", 3, 6),
            ["A", "B", "C", "D"])
        self.assertIsNone(ae.parse_numbered_list("1. A\n2. B", 3, 6))
        self.assertIsNone(ae.parse_numbered_list("no list", 3, 6))

        plan = ae.parse_file_plan(
            "main.py | start\n../x.py | bad\nC:/y.py | bad\n"
            "a b.py | bad\nutil.py | help\nrun.exe | bad", "python")
        self.assertEqual([p for p, _ in plan], ["main.py", "util.py"])

        self.assertLessEqual(
            len(ae.trim_bullet("- " + "word " * 30).split()), 18)

    # ---------- starting ----------

    def test_idle_messages_are_ignored(self):

        for text in ("hello", "what is my name", "write a poem",
                     "essay", "I like football", "yes", "show", ""):
            self.assertIsNone(self.engine.handle(text), text)

        self.assertIsNone(self.engine.handle(None))
        self.assertIsNone(self.engine.handle(5))

    def test_start_phrases(self):

        for text, expected in (
            ("write an essay on climate change", "essay"),
            ("Jarvis, please write me a short essay about the Roman empire",
             "essay"),
            ("create a report on supply chain risk", "report"),
            ("make a presentation on cloud security", "presentation"),
            ("create a powerpoint about databases", "presentation"),
            ("build a python project that tracks expenses", "project"),
            ("write a program to sort numbers", "project"),
        ):
            engine = AssignmentEngine(
                self.model, output_root=self.root, log_path=self.log,
                progress=lambda m: None)

            reply = engine.handle(text)

            self.assertIsNotNone(reply, text)
            self.assertEqual(engine._state["kind"], expected, text)
            self.assertIn("one message", reply)

    def test_nothing_is_written_before_confirmation(self):

        self.essay_to_summary()

        self.assertFalse(os.path.exists(self.root))

    def test_assignment_asks_which_kind(self):

        reply = self.engine.handle("help me with my assignment on databases")

        self.assertIn("Which kind", reply)
        self.assertIn("1. Essay", reply)

        self.assertIn("Please say", self.engine.handle("banana"))

        reply = self.engine.handle("3")
        self.assertIn("presentation", reply)
        self.assertEqual(self.engine._state["kind"], "presentation")

    def test_cancel_and_no_at_every_stage(self):

        for first in ("write an essay on x", "do my assignment on x"):
            for word in ("cancel", "no", "never mind"):

                self.engine.handle(first)
                self.assertIn("cancelled", self.engine.handle(word))
                self.assertIsNone(self.engine._state)

    def test_side_question_is_not_taken_as_the_brief(self):

        self.engine.handle("write an essay on climate change")

        self.assertIsNone(self.engine.handle("what is a thesis statement?"))
        self.assertEqual(self.model.calls, [])
        self.assertEqual(self.engine._state["stage"], "details")

        self.assertIn("Draft ready", self.engine.handle("default"))

    def test_grammar_of_the_question(self):

        self.assertIn("An essay on", self.engine.handle(
            "write an essay on climate change"))
        self.engine.handle("cancel")
        self.assertIn("A report on", self.engine.handle(
            "write a report on climate change"))

    def test_state_expires(self):

        self.engine.handle("write an essay on climate change")
        self.now += timedelta(seconds=ae.EXPIRY_SECONDS + 1)

        self.assertIsNone(self.engine.handle("default"))

    # ---------- details ----------

    def test_details_parsing(self):

        self.engine.handle("write an essay on climate change")

        brief = self.engine._parse_details(
            "1500 words, master level, use APA referencing, include "
            "policy examples; sources: Smith 2019 Book; Jones 2020 Paper")

        self.assertEqual(brief["words"], 1500)
        self.assertEqual(brief["level"], "master")
        self.assertEqual(brief["sources"],
                         ["Smith 2019 Book", "Jones 2020 Paper"])
        self.assertIn("use APA referencing", brief["rules"])
        self.assertIn("include policy examples", brief["rules"])

        brief = self.engine._parse_details("default")
        self.assertEqual(brief["words"], ae.DEFAULT_WORDS)
        self.assertEqual(brief["level"], ae.DEFAULT_LEVEL)

        brief = self.engine._parse_details("99999 words")
        self.assertEqual(brief["words"], 5000)

    # ---------- essay ----------

    def test_essay_summary_and_ask_before_save(self):

        reply = self.essay_to_summary("1000 words, undergraduate")

        self.assertIn("Draft ready", reply)
        self.assertIn("Introduction", reply)
        self.assertIn("Shall I save it to", reply)
        self.assertIn("climate-change_v1.docx", reply)
        self.assertTrue(any("Writing section" in m for m in self.progress))

    def test_unrelated_message_while_waiting_to_save(self):

        self.essay_to_summary()

        self.assertIsNone(self.engine.handle("what time is it"))
        self.assertIsNotNone(self.engine._state)

    def test_show_keeps_the_draft(self):

        self.essay_to_summary()

        shown = self.engine.handle("show")

        self.assertIn("INTRODUCTION", shown)
        self.assertIn("Shall I save it", shown)
        self.assertIsNotNone(self.engine._state)

    def test_discard(self):

        self.essay_to_summary()

        self.assertIn("discarded", self.engine.handle("no"))
        self.assertFalse(os.path.exists(self.root))
        self.assertIsNone(self.engine.handle("yes"))

    @unittest.skipUnless(HAVE_OFFICE, "python-docx not installed")
    def test_save_word_file_and_never_overwrite(self):

        self.essay_to_summary()

        reply = self.engine.handle("yes")
        first = os.path.join(self.root, "climate-change_v1.docx")

        self.assertIn(first, reply)
        self.assertTrue(os.path.isfile(first))

        document = docx.Document(first)
        headings = [p.text for p in document.paragraphs
                    if p.style.name.startswith("Heading")]

        self.assertEqual(headings,
                         ["Introduction", "Background", "Analysis",
                          "Conclusion"])

        size = os.path.getsize(first)

        self.essay_to_summary()
        self.assertIn("climate-change_v2.docx", self.engine.handle("save"))
        self.assertEqual(os.path.getsize(first), size)

    def test_length_is_corrected_once(self):

        self.model.short_first = True

        self.essay_to_summary("800 words")

        self.assertTrue(
            all(n == 2 for n in self.model.section_calls.values()),
            self.model.section_calls)

        total = sum(ae.count_words(t)
                    for _, t in self.engine._state["draft"]["sections"])

        self.assertGreater(total, 600)

    def test_invented_citations_are_replaced_and_reported(self):

        self.model.extra_text = "This is known (Smith, 2019) and 45% of cases."

        reply = self.essay_to_summary()

        draft = self.engine._state["draft"]
        text = " ".join(t for _, t in draft["sections"])

        self.assertNotIn("Smith, 2019", text)
        self.assertIn("[add source]", text)
        self.assertIn("invented", reply)
        self.assertIn("percentage", reply)

    def test_given_sources_are_kept_and_listed(self):

        self.model.extra_text = "As argued (Smith, 2019)."

        self.essay_to_summary(
            "default, APA referencing, sources: Smith, J. (2019). A Book.")

        draft = self.engine._state["draft"]
        text = " ".join(t for _, t in draft["sections"])

        self.assertIn("Smith, 2019", text)
        self.assertEqual(draft["sections"][-1][0], "References")
        self.assertIn("A Book", draft["sections"][-1][1])

    def test_references_placeholder_without_sources(self):

        reply = self.essay_to_summary("default, Harvard referencing")

        self.assertEqual(
            self.engine._state["draft"]["sections"][-1],
            ("References", "[add source]"))
        self.assertIn("placeholder", reply)

    def test_rule_check_reports_possible_gap(self):

        self.model.rule_answer = "NO"

        reply = self.essay_to_summary("default, include two policy examples")

        self.assertIn("may not be fully met", reply)

    def test_junk_plan_falls_back(self):

        self.model.junk_plan = True

        reply = self.essay_to_summary()

        self.assertIn("standard structure", reply)
        self.assertIn("Introduction", reply)
        self.assertIn("Counterarguments", reply)

    def test_repeated_sentences_are_flagged(self):

        self.model.extra_text = ("This exact long sentence is repeated in "
                                 "every single section of the draft.")

        reply = self.essay_to_summary()

        self.assertIn("appear more than once", reply)

    # ---------- presentation ----------

    @unittest.skipUnless(HAVE_OFFICE, "python-pptx not installed")
    def test_presentation_saved_with_notes(self):

        self.engine.handle("make a presentation on cloud security")
        reply = self.engine.handle("8 slides, for managers")

        self.assertIn("8 slides including the title slide", reply)
        self.assertIn(".pptx", reply)

        self.engine.handle("yes")

        path = os.path.join(self.root, "cloud-security_v1.pptx")
        deck = pptx.Presentation(path)

        self.assertEqual(len(deck.slides), 8)

        slide = deck.slides[1]
        bullets = [p.text for p in slide.placeholders[1].text_frame.paragraphs]

        self.assertEqual(len(bullets), 3)
        self.assertLessEqual(max(len(b.split()) for b in bullets), 18)
        self.assertIn("Say this out loud", slide.notes_slide.notes_text_frame.text)

    def test_presentation_plan_fallback(self):

        self.model.junk_plan = True

        self.engine.handle("make a presentation on cloud security")
        reply = self.engine.handle("default")

        self.assertIn("standard slide structure", reply)

    # ---------- code project ----------

    def test_project_plan_is_safe_and_code_is_checked(self):

        self.model.bad_code_first = True

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("python, with unit tests")

        draft = self.engine._state["draft"]
        paths = [p for p, _ in draft["files"]]

        self.assertEqual(paths, ["main.py", "utils.py", "test_main.py",
                                 "README.md"])
        self.assertNotIn("../evil.py", paths)
        self.assertEqual(self.model.code_attempts["main.py"], 2)
        self.assertIn("not run the code", reply)
        self.assertNotIn("still has a problem", reply)

        self.assertIn("python", draft["files"][-1][1])

    def test_project_unfixable_code_is_reported(self):

        original = self.model.__call__

        def always_bad(system, prompt, max_tokens, temperature):
            if "Write the complete content of the file" in prompt:
                return "def broken(:"
            return original(system, prompt, max_tokens, temperature)

        self.engine._llm = always_bad

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        self.assertIn("still has a problem", reply)
        self.assertIn("SyntaxError", reply)

    def test_project_saved_as_folder(self):

        self.engine.handle("build a python project that tracks expenses")
        self.engine.handle("default")

        self.assertFalse(os.path.exists(self.root))

        reply = self.engine.handle("yes")
        folder = os.path.join(self.root, "tracks-expenses_v1")

        self.assertIn(folder, reply)
        self.assertTrue(os.path.isfile(os.path.join(folder, "main.py")))
        self.assertTrue(os.path.isfile(os.path.join(folder, "README.md")))

    def test_write_project_refuses_unsafe_paths(self):

        folder = os.path.join(self.tmp.name, "proj")

        with self.assertRaises(ValueError):
            doc_writers.write_project(folder, [("../escape.py", "x")])

        self.assertFalse(
            os.path.exists(os.path.join(self.tmp.name, "escape.py")))

    # ---------- batch 3b ----------

    def test_slide_bullets_are_capped_and_short(self):

        original = self.model.__call__

        def wordy(system, prompt, max_tokens, temperature):
            if "Reply in exactly this format" in prompt:
                bullets = "\n".join(
                    "- " + "alpha " * 20 + str(i) for i in range(6))
                return bullets + "\nNotes: Say this."
            return original(system, prompt, max_tokens, temperature)

        self.engine._llm = wordy

        self.engine.handle("make a presentation on cloud security")
        self.engine.handle("6 slides")

        for slide in self.engine._state["draft"]["slides"]:
            self.assertLessEqual(len(slide["bullets"]), 4)
            for bullet in slide["bullets"]:
                self.assertLessEqual(len(bullet.split()), 14)

    def test_missing_speaker_notes_are_requested(self):

        original = self.model.__call__

        def no_notes(system, prompt, max_tokens, temperature):
            if "Reply in exactly this format" in prompt:
                return "- first point\n- second point\n- third point"
            if "speaker could say" in prompt:
                return "Say this about the slide. Then move on."
            return original(system, prompt, max_tokens, temperature)

        self.engine._llm = no_notes

        self.engine.handle("make a presentation on cloud security")
        self.engine.handle("6 slides")

        for slide in self.engine._state["draft"]["slides"]:
            self.assertIn("Say this about the slide", slide["notes"])

    def test_project_title_is_tidy(self):

        self.assertEqual(ae.project_title("that tracks expenses"),
                         "Tracks expenses")
        self.assertEqual(ae.project_title("called budget buddy"),
                         "Budget buddy")
        self.assertEqual(ae.project_title("to sort numbers"),
                         "Sort numbers")
        self.assertEqual(ae.project_title("for my university"),
                         "My university")

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        self.assertIn('"Tracks expenses"', reply)
        self.assertIn("tracks-expenses_v1", reply)

    def test_code_repair_gets_the_broken_code_and_two_chances(self):

        prompts = []

        def stubborn(system, prompt, max_tokens, temperature):
            if "Write the complete content of the file" in prompt:
                prompts.append(prompt)
                if len(prompts) < 3:
                    return "def broken(:"
                return "print('fixed')"
            return self.model(system, prompt, max_tokens, temperature)

        self.engine._llm = stubborn

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        self.assertIn("def broken(:", prompts[1])
        self.assertIn("SyntaxError", prompts[1])
        self.assertNotIn("main.py still has a problem", reply)

    @unittest.skipUnless(HAVE_OFFICE, "python-pptx not installed")
    def test_font_size_shrinks_for_long_slides(self):

        path = os.path.join(self.tmp.name, "sizes.pptx")

        doc_writers.write_pptx(path, "T", [
            {"title": "short", "bullets": ["one", "two", "three"]},
            {"title": "long", "bullets": ["word " * 12] * 4},
        ])

        deck = pptx.Presentation(path)

        def sizes(slide):
            return {
                run.font.size.pt
                for p in slide.placeholders[1].text_frame.paragraphs
                for run in p.runs
            }

        self.assertEqual(sizes(deck.slides[1]), {28.0})
        self.assertEqual(sizes(deck.slides[2]), {24.0})

    # ---------- batch 3c ----------

    def test_code_is_not_run_through_the_markdown_cleaner(self):

        code = (
            "```python\n"
            "# a full line comment\n"
            "class A:\n"
            "    def __init__(self, **kwargs):\n"
            "        self.x = kwargs\n\n"
            "if __name__ == \"__main__\":\n"
            "    A()\n"
            "```"
        )

        cleaned = ae.clean_generated(code, code=True)

        for expected in ("# a full line comment", "__init__", "**kwargs",
                         "__name__ == \"__main__\""):
            self.assertIn(expected, cleaned)

        self.assertNotIn("```", cleaned)

        prose = ae.clean_generated("## Heading\n**bold** and __under__")
        self.assertNotIn("**", prose)

    def test_cross_check_finds_real_problems(self):

        good = [
            ("expenses.py", "class Tracker:\n    def __init__(self):\n"
                            "        pass\n\ndef helper():\n    return 1\n"),
            ("main.py", "import expenses\nfrom expenses import helper\n"
                        "t = expenses.Tracker()\nif __name__ == "
                        "\"__main__\":\n    print(helper())\n"),
        ]
        self.assertEqual(ae.cross_check(good), {})

        bad = [
            ("expenses.py", "class Tracker:\n    def init(self):\n"
                            "        pass\n"),
            ("main.py", "import expenses\nfrom expenses import missing\n"
                        "expenses.add_expense()\nif name == \"main\":\n"
                        "    pass\n"),
        ]

        problems = ae.cross_check(bad)

        joined = " ".join(" ".join(v) for v in problems.values())

        self.assertIn("expenses.add_expense", joined)
        self.assertIn("imports missing from expenses", joined)
        self.assertIn("method named init", joined)
        self.assertIn("__name__", joined)

        broken = [("main.py", "def broken(:")]
        self.assertEqual(ae.cross_check(broken), {})

        self.assertIn("class Tracker",
                      ae.describe_interfaces(good))

    def project_model(self, repair_works):

        calls = {"repair": 0}
        base = self.model

        def llm(system, prompt, max_tokens, temperature):

            if "Plan a small" in prompt:
                return "main.py | entry\nexpenses.py | storage"

            if "does not match the other files" in prompt:
                calls["repair"] += 1
                if repair_works:
                    return ("import expenses\n"
                            "tracker = expenses.ExpenseTracker()\n")
                return "import expenses\nexpenses.add_expense()\n"

            if "Write the complete content of the file" in prompt:

                if "file expenses.py" in prompt:
                    return ("class ExpenseTracker:\n"
                            "    def __init__(self):\n"
                            "        self.items = []\n")

                return "import expenses\nexpenses.add_expense()\n"

            return base(system, prompt, max_tokens, temperature)

        return llm, calls

    def test_project_files_are_repaired_against_each_other(self):

        llm, calls = self.project_model(repair_works=True)
        self.engine._llm = llm

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        draft = self.engine._state["draft"]
        main = dict(draft["files"])["main.py"]

        self.assertEqual(calls["repair"], 1)
        self.assertIn("ExpenseTracker", main)
        self.assertNotIn("may not work with the other files", reply)

    def test_unrepaired_mismatch_is_reported(self):

        llm, calls = self.project_model(repair_works=False)
        self.engine._llm = llm

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        self.assertEqual(calls["repair"], 2)
        self.assertIn("main.py may not work with the other files", reply)
        self.assertIn("expenses.add_expense", reply)

    def test_readme_uses_the_tidy_title(self):

        self.engine.handle("build a python project that tracks expenses")
        self.engine.handle("default")

        readme = dict(self.engine._state["draft"]["files"])["README.md"]

        self.assertTrue(readme.startswith("# Tracks expenses"))

    def test_dunder_names_survive_in_saved_code(self):

        def llm(system, prompt, max_tokens, temperature):

            if "Plan a small" in prompt:
                return "main.py | entry\nutil.py | helpers"

            if "Write the complete content of the file" in prompt:
                return ("# comment\nclass A:\n    def __init__(self):\n"
                        "        pass\n\nif __name__ == \"__main__\":\n"
                        "    A()\n")

            return ""

        self.engine._llm = llm

        self.engine.handle("build a python project that tracks expenses")
        self.engine.handle("default")
        self.engine.handle("yes")

        saved = os.path.join(self.root, "tracks-expenses_v1", "main.py")

        with open(saved, encoding="utf-8") as f:
            code = f.read()

        self.assertIn("__init__", code)
        self.assertIn('__name__ == "__main__"', code)
        self.assertIn("# comment", code)

    # ---------- batch 3d ----------

    def test_parse_contract_reads_only_clean_names(self):

        text = (
            "main.py | entry | exposes: none\n"
            "store.py | data | exposes: add_expense(amount, category), "
            "Expense\n"
            "ui.py | window | exposes: run_ui()\n"
            "util.py | helpers | exposes: some helper functions\n"
            "plain.py | no third column"
        )

        contract = ae.parse_contract(
            text, ["main.py", "store.py", "ui.py", "util.py", "plain.py"])

        self.assertEqual(contract, {
            "store.py": [("add_expense", "(amount, category)"),
                         ("Expense", "")],
            "ui.py": [("run_ui", "()")],
        })

        self.assertEqual(ae.parse_contract(text, ["main.py"]), {})
        self.assertEqual(ae.parse_contract(None, []), {})

        plan = ae.parse_file_plan(text, "python")
        self.assertEqual([p for p, _ in plan],
                         ["main.py", "store.py", "ui.py", "util.py",
                          "plain.py"][:6])

    def test_contract_check_finds_unkept_promises(self):

        files = [("ui.py", "class Window:\n    pass\n"),
                 ("store.py", "def add_expense(a):\n    pass\n"
                              "class Expense:\n    pass\n")]

        contract = {"ui.py": [("run_ui", "()")],
                    "store.py": [("add_expense", "(a)"),
                                 ("Expense", "")]}

        problems = ae.contract_check(files, contract)

        self.assertEqual(list(problems), ["ui.py"])
        self.assertIn("run_ui", problems["ui.py"][0])

        self.assertIn("ui.py must define: run_ui()",
                      ae.describe_contract(contract))

        self.assertEqual(ae.format_contract({}), "")

    def contract_model(self, repair_works):

        seen = {"generation": [], "repair": []}

        def llm(system, prompt, max_tokens, temperature):

            if "Plan a small" in prompt:
                return ("main.py | entry | exposes: none\n"
                        "ui.py | window | exposes: run_ui()\n"
                        "store.py | storage | exposes: add_expense(amount), "
                        "Expense")

            if "does not match the other files" in prompt:
                seen["repair"].append(prompt)
                if repair_works:
                    return "def run_ui():\n    pass\n"
                return "class Window:\n    pass\n"

            if "Write the complete content of the file" in prompt:

                seen["generation"].append(prompt)

                if "file ui.py" in prompt:
                    return "class Window:\n    pass\n"

                if "file store.py" in prompt:
                    return ("def add_expense(amount):\n    pass\n\n"
                            "class Expense:\n    pass\n")

                return "import ui\nui.run_ui()\n"

            return ""

        return llm, seen

    def test_contract_guides_generation_and_repair(self):

        llm, seen = self.contract_model(repair_works=True)
        self.engine._llm = llm

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        self.assertTrue(all(
            "ui.py must define: run_ui()" in p for p in seen["generation"]))

        self.assertEqual(len(seen["repair"]), 1)
        self.assertIn("must define: run_ui()", seen["repair"][0])

        files = dict(self.engine._state["draft"]["files"])

        self.assertIn("def run_ui", files["ui.py"])
        self.assertNotIn("may not work", reply)

    def test_broken_promise_is_reported_after_two_rounds(self):

        llm, seen = self.contract_model(repair_works=False)
        self.engine._llm = llm

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        self.assertEqual(len(seen["repair"]), 2)
        self.assertIn("ui.py may not work with the other files", reply)
        self.assertIn("run_ui", reply)

    # ---------- batch 3e ----------

    def test_collect_demands_reads_what_other_files_expect(self):

        files = [
            ("main.py",
             "import ui\nfrom store import add_expense, Expense\n"
             "ui.run_ui()\nui.go(*args)\nadd_expense(1, 2)\n"
             "add_expense(1, 2, 3)\nExpense()\n"),
            ("other.py", "SYNTAX ERROR ((\n"),
        ]

        self.assertEqual(ae.collect_demands(files, "ui.py"),
                         {"run_ui": [0], "go": []})

        self.assertEqual(ae.collect_demands(files, "store.py"),
                         {"add_expense": [2, 3], "Expense": [0]})

        self.assertEqual(ae.collect_demands(files, "main.py"), {})
        self.assertEqual(ae.collect_demands(files, "notes.md"), {})
        self.assertEqual(ae.collect_demands([], "ui.py"), {})

        text = ae.format_demands({"run_ui": [0], "a": [2, 3], "b": [1],
                                  "c": []})

        self.assertIn("- run_ui (called with 0 arguments)", text)
        self.assertIn("- a (called with 2 or 3 arguments)", text)
        self.assertIn("- b (called with 1 argument)", text)
        self.assertIn("- c\n", text)
        self.assertEqual(ae.format_demands({}), "")

    def test_arity_check_finds_wrong_argument_counts(self):

        store = ("def add_expense(amount, category, note=''):\n    pass\n"
                 "def flex(*args):\n    pass\n"
                 "def two(a, b):\n    pass\n")

        bad = [("store.py", store),
               ("ui.py", "import store\nfrom store import two\n"
                         "store.add_expense(1)\n"
                         "two(1, 2, 3)\n")]

        problems = ae.arity_check(bad)

        joined = " ".join(problems["ui.py"])

        self.assertIn("calls store.add_expense with 1 argument, but it "
                      "takes 2 to 3 (amount, category, note)", joined)
        self.assertIn("calls two with 3 arguments, but it takes 2 "
                      "(a, b)", joined)

        good = [("store.py", store),
                ("ui.py", "import store\nfrom store import two\n"
                          "store.add_expense(1, 2)\n"
                          "store.add_expense(1, 2, 'x')\n"
                          "store.add_expense(1, category=2)\n"
                          "store.flex(1, 2, 3, 4)\n"
                          "store.flex(*[1])\n"
                          "two(1, 2)\n"
                          "store.unknown(1, 2)\n")]

        self.assertEqual(ae.arity_check(good), {})
        self.assertEqual(ae.arity_check([("a.py", "def broken(:")]), {})

    def test_entry_point_is_written_first_and_sets_the_demands(self):

        order = []
        prompts = {}

        def llm(system, prompt, max_tokens, temperature):

            if "Plan a small" in prompt:
                return ("ui.py | window\nmain.py | entry\n"
                        "store.py | data")

            if "Write the complete content of the file" in prompt:

                path = re.search(r"file (\S+) \(", prompt).group(1)
                order.append(path)
                prompts[path] = prompt

                if path == "main.py":
                    return ("import ui\nimport store\nui.run_ui()\n"
                            "store.add_expense(1, 2)\n")

                if path == "ui.py":
                    return "def run_ui():\n    pass\n"

                return "def add_expense(a, b):\n    pass\n"

            return ""

        self.engine._llm = llm

        self.engine.handle("build a python project that tracks expenses")
        reply = self.engine.handle("default")

        self.assertEqual(order[0], "main.py")
        self.assertIn("run_ui (called with 0 arguments)", prompts["ui.py"])
        self.assertIn("add_expense (called with 2 arguments)",
                      prompts["store.py"])
        self.assertNotIn("run_ui", prompts["main.py"])

        paths = [p for p, _ in self.engine._state["draft"]["files"]]
        self.assertEqual(paths, ["ui.py", "main.py", "store.py",
                                 "README.md"])

        self.assertNotIn("may not work", reply)

    def test_is_entry_file(self):

        for name in ("main.py", "app.py", "run.py", "index.js",
                     "src/main.py", "__main__.py", "MAIN.PY"):
            self.assertTrue(ae.is_entry_file(name), name)

        for name in ("ui.py", "utils.py", "domain.py", "mainframe.py"):
            self.assertFalse(ae.is_entry_file(name), name)

    # ---------- batch 3f ----------

    def test_plan_with_a_subfolder_is_flattened(self):

        plan = ae.parse_file_plan(
            "pkg/main.py | entry\npkg/ui.py | window\n../x.py | bad\n"
            "a/b/c.py | too deep\nmain.py | duplicate name", "python")

        self.assertEqual([p for p, _ in plan], ["main.py", "ui.py"])

    def test_contract_lines_with_a_folder_prefix_still_match(self):

        text = ("pkg/main.py | entry | exposes: none\n"
                "pkg/ui.py | window | exposes: run_ui()")

        plan = ae.parse_file_plan(text, "python")
        paths = [p for p, _ in plan]

        self.assertEqual(paths, ["main.py", "ui.py"])
        self.assertEqual(ae.parse_contract(text, paths),
                         {"ui.py": [("run_ui", "()")]})

    def test_dunder_names_are_not_contract_names(self):

        contract = ae.parse_contract(
            "expense.py | e | exposes: __init__, Expense\n"
            "main.py | m | exposes: none", ["expense.py", "main.py"])

        self.assertEqual(contract, {"expense.py": [("Expense", "")]})

        files = [("expense.py", "from dataclasses import dataclass\n\n"
                                "@dataclass\nclass Expense:\n    a: int\n")]

        self.assertEqual(ae.contract_check(files, contract), {})

    def test_attribute_on_an_imported_function_is_found(self):

        files = [
            ("ui.py", "def ui(tracker):\n    pass\n\nclass Window:\n"
                      "    pass\n"),
            ("main.py", "from ui import ui, Window\nui.run(1)\n"
                        "Window.show()\nui(1)\n"),
        ]

        problems = ae.arity_check(files)

        self.assertEqual(len(problems["main.py"]), 1)
        self.assertIn("uses ui.run, but ui is a function (from ui.py)",
                      problems["main.py"][0])

    # ---------- failures ----------

    def test_model_failure_is_reported_and_state_cleared(self):

        self.model.fail = True

        self.engine.handle("write an essay on climate change")
        reply = self.engine.handle("default")

        self.assertIn("couldn't reach the language model", reply)
        self.assertIsNone(self.engine._state)

    def test_missing_package_message(self):

        original = doc_writers.missing_package_for
        doc_writers.missing_package_for = lambda kind: "python-docx"
        self.addCleanup(setattr, doc_writers, "missing_package_for", original)

        self.engine.handle("write an essay on climate change")
        reply = self.engine.handle("default")

        self.assertIn("pip install python-docx python-pptx", reply)
        self.assertEqual(self.engine._state["stage"], "details")
        self.assertEqual(self.model.calls, [])

    def test_log_has_no_content(self):

        self.essay_to_summary()
        self.engine.handle("yes") if HAVE_OFFICE else None

        with open(self.log, encoding="utf-8") as f:
            logged = f.read()

        self.assertIn("assignment start | essay", logged)
        self.assertNotIn("climate change", logged)
        self.assertNotIn("Point 1", logged)


if __name__ == "__main__":
    unittest.main()