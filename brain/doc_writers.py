"""
File writers for the assignment engine: Word (.docx), PowerPoint (.pptx)
and code-project folders.

These functions only write what they are given, to the exact path they
are given. The caller (AssignmentEngine) is responsible for asking the
user first and for choosing a safe, new path.

The look of Word and PowerPoint files comes from brain/design_system.py
(themes: corporate, modern, minimal).

Word and PowerPoint support needs two free packages:

    pip install python-docx python-pptx
"""

import os

from brain import design_system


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

def write_docx(path, title, sections, theme=None, kind=None):
    """
    sections: list of (heading, text). Blank lines separate paragraphs.
    Lines starting with "- " become bullets. Every "[add source]"
    placeholder is highlighted in yellow so it is easy to find.
    """

    try:
        import docx  # noqa: F401
    except ImportError:
        raise MissingPackage("python-docx")

    design_system.build_docx(path, title, sections, theme=theme, kind=kind)


# =========================================================
# POWERPOINT
# =========================================================

def write_pptx(path, title, slides, theme=None):
    """
    slides: list of dicts with "title", "bullets" (list of str) and
    optional "notes" (speaker notes). A cover slide is added first.
    """

    try:
        import pptx  # noqa: F401
    except ImportError:
        raise MissingPackage("python-pptx")

    design_system.build_pptx(path, title, slides, theme=theme)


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