"""
File writers for the assignment engine: Word (.docx), PowerPoint (.pptx)
and code-project folders.

These functions only write what they are given, to the exact path they
are given. The caller (AssignmentEngine) is responsible for asking the
user first and for choosing a safe, new path.

Word and PowerPoint support needs two free packages:

    pip install python-docx python-pptx
"""

import os
import re


class MissingPackage(Exception):
    """A required package is not installed. .package names it."""

    def __init__(self, package):
        super().__init__(package)
        self.package = package


INSTALL_HINT = "pip install python-docx python-pptx"

PLACEHOLDER = "[add source]"


def missing_package_for(kind):
    """
    Returns the name of the package that is needed for this kind of
    output but not installed, or None when everything is available.
    """

    if kind in ("essay", "report"):

        try:
            import docx  # noqa: F401
        except ImportError:
            return "python-docx"

    if kind == "presentation":

        try:
            import pptx  # noqa: F401
        except ImportError:
            return "python-pptx"

    return None


# =========================================================
# WORD
# =========================================================

def write_docx(path, title, sections):
    """
    sections: list of (heading, text). Blank lines separate paragraphs.
    Lines starting with "- " become bullets. Every "[add source]"
    placeholder is highlighted in yellow so it is easy to find.
    """

    try:
        import docx
        from docx.enum.text import WD_COLOR_INDEX
    except ImportError:
        raise MissingPackage("python-docx")

    document = docx.Document()

    document.add_heading(title, level=0)

    def add_runs(paragraph, text):

        for part in re.split(r"(\[add source\])", text):

            if not part:
                continue

            run = paragraph.add_run(part)

            if part == PLACEHOLDER:
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW

    for heading, text in sections:

        if heading:
            document.add_heading(heading, level=1)

        for block in re.split(r"\n\s*\n", (text or "").strip()):

            lines = [line for line in block.split("\n") if line.strip()]

            if not lines:
                continue

            if all(
                line.strip().startswith(("- ", "\u2022 ", "* "))
                for line in lines
            ):

                for line in lines:

                    paragraph = document.add_paragraph(
                        style="List Bullet"
                    )

                    add_runs(paragraph, line.strip()[2:].strip())

            else:

                paragraph = document.add_paragraph()

                add_runs(paragraph, " ".join(l.strip() for l in lines))

    document.save(path)


# =========================================================
# POWERPOINT
# =========================================================

def write_pptx(path, title, slides):
    """
    slides: list of dicts with "title", "bullets" (list of str) and
    optional "notes" (speaker notes). A title slide is added first.
    """

    try:
        from pptx import Presentation
    except ImportError:
        raise MissingPackage("python-pptx")

    presentation = Presentation()

    first = presentation.slides.add_slide(presentation.slide_layouts[0])
    first.shapes.title.text = title

    for slide in slides:

        page = presentation.slides.add_slide(presentation.slide_layouts[1])
        page.shapes.title.text = slide.get("title", "")

        frame = page.placeholders[1].text_frame

        bullets = slide.get("bullets") or [""]

        frame.text = bullets[0]

        for bullet in bullets[1:]:
            frame.add_paragraph().text = bullet

        # Choose the font size from the amount of text so that nothing
        # runs off the bottom of the slide.
        from pptx.util import Pt

        amount = sum(len(b) for b in bullets)
        size = 28 if amount <= 170 else 24 if amount <= 380 else 20

        for paragraph in frame.paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(size)

        notes = slide.get("notes")

        if notes:
            page.notes_slide.notes_text_frame.text = notes

    presentation.save(path)


# =========================================================
# CODE PROJECT FOLDER
# =========================================================

def write_project(folder, files):
    """
    files: list of (relative_path, content). The folder must not exist
    yet. Every file must stay inside the folder.
    """

    os.makedirs(folder, exist_ok=False)

    root = os.path.realpath(folder)

    for relative, content in files:

        target = os.path.realpath(os.path.join(root, relative))

        if os.path.commonpath([root, target]) != root:
            raise ValueError(f"unsafe path: {relative}")

        os.makedirs(os.path.dirname(target), exist_ok=True)

        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)