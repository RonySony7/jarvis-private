"""
Tests for brain/design_system.py (themes, PowerPoint and Word builders).

Everything is written to a temporary folder.

Run from the project root:
    python .\\test_design_system.py
"""

import json
import os
import tempfile
import unittest
import zipfile

from lxml import etree

from brain import design_system as ds
from brain import doc_writers

try:
    import docx
    import pptx
    from pptx.util import Inches
    HAVE_OFFICE = True
except ImportError:
    HAVE_OFFICE = False

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# Child order required by the Word file format. Word can refuse a file
# whose elements are in another order, so this is tested explicitly.
PPR_ORDER = [
    "pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr",
    "widowControl", "numPr", "suppressLineNumbers", "pBdr", "shd", "tabs",
    "suppressAutoHyphens", "kinsoku", "wordWrap", "overflowPunct",
    "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi",
    "adjustRightInd", "snapToGrid", "spacing", "ind",
    "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc",
    "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl",
    "divId", "cnfStyle", "rPr", "sectPr", "pPrChange",
]
RPR_ORDER = [
    "rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps",
    "strike", "dstrike", "outline", "shadow", "emboss", "imprint",
    "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing",
    "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect",
    "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang",
    "eastAsianLayout", "specVanish", "oMath",
]

SLIDES = [
    {"title": "Introduction", "bullets": ["First point", "Second point"],
     "notes": "Say this."},
    {"title": "A very long slide title that needs a smaller font size "
              "to fit", "bullets": ["word " * 12] * 4, "notes": ""},
    {"title": "Conclusion", "bullets": ["Done"], "notes": "Wrap up."},
]

SECTIONS = [
    ("Introduction", "Opening text [add source] here.\n\nSecond paragraph."),
    ("Main points", "- one\n- two"),
    ("References", "- Author (2020). A Book.\n- Other (2021). A Paper."),
]


@unittest.skipUnless(HAVE_OFFICE, "python-docx / python-pptx not installed")
class DesignSystemTests(unittest.TestCase):

    def setUp(self):

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    # ---------- themes ----------

    def test_themes_are_complete(self):

        self.assertEqual(sorted(ds.theme_names()),
                         ["corporate", "minimal", "modern"])

        for name in ds.theme_names():

            theme = ds.get_theme(name)

            for field, value in vars(theme).items():

                self.assertTrue(value, (name, field))

                if field in ("cover_bg", "cover_title", "cover_sub",
                             "deco", "content_bg", "content_title",
                             "text", "muted", "border", "bullet",
                             "accent", "doc_primary", "doc_accent",
                             "doc_text"):
                    int(value, 16)
                    self.assertEqual(len(value), 6, (name, field))

    def test_theme_choice_from_config(self):

        config = self.path("design.json")

        with open(config, "w") as f:
            json.dump({"theme": "modern"}, f)

        self.assertEqual(ds.load_theme_name(config), "modern")

        with open(config, "w") as f:
            json.dump({"theme": "nonsense"}, f)

        self.assertEqual(ds.load_theme_name(config), ds.DEFAULT_THEME)

        with open(config, "w") as f:
            f.write("{broken")

        self.assertEqual(ds.load_theme_name(config), ds.DEFAULT_THEME)
        self.assertEqual(ds.load_theme_name(self.path("missing.json")),
                         ds.DEFAULT_THEME)
        self.assertEqual(ds.get_theme("modern").name, "modern")
        self.assertEqual(ds.get_theme(ds.THEMES["minimal"]).name, "minimal")

    # ---------- PowerPoint ----------

    def test_deck_structure_for_every_theme(self):

        for name in ds.theme_names():

            path = self.path(f"deck_{name}.pptx")
            doc_writers.write_pptx(path, "Cloud Security", SLIDES,
                                   theme=name)

            deck = pptx.Presentation(path)
            theme = ds.get_theme(name)

            self.assertEqual(deck.slide_width, Inches(ds.SLIDE_W))
            self.assertEqual(deck.slide_height, Inches(ds.SLIDE_H))
            self.assertEqual(len(deck.slides), 1 + len(SLIDES))

            cover = deck.slides[0]
            self.assertEqual(cover.shapes.title.text, "Cloud Security")
            self.assertEqual(str(cover.background.fill.fore_color.rgb),
                             theme.cover_bg)

            content = deck.slides[1]
            self.assertEqual(str(content.background.fill.fore_color.rgb),
                             theme.content_bg)
            self.assertEqual(content.shapes.title.text, "Introduction")

    def test_content_slide_details(self):

        path = self.path("deck.pptx")
        doc_writers.write_pptx(path, "Cloud Security", SLIDES,
                               theme="corporate")
        deck = pptx.Presentation(path)

        slide = deck.slides[1]
        theme = ds.get_theme("corporate")

        paragraphs = slide.placeholders[1].text_frame.paragraphs
        self.assertEqual([p.text for p in paragraphs],
                         ["First point", "Second point"])

        for paragraph in paragraphs:

            xml = etree.tostring(paragraph._p).decode()
            self.assertIn("buChar", xml)
            self.assertIn(theme.bullet, xml)

            for run in paragraph.runs:
                self.assertEqual(run.font.name, theme.body_font)
                self.assertEqual(str(run.font.color.rgb), theme.text)

        texts = [s.text_frame.text for s in slide.shapes
                 if s.has_text_frame]

        self.assertIn("Cloud Security", texts)      # footer title
        self.assertIn("1", texts)                    # page number
        self.assertIn("Say this.", slide.notes_slide.notes_text_frame.text)

        self.assertEqual(
            deck.slides[3].notes_slide.notes_text_frame.text, "Wrap up.")

    def test_long_titles_get_smaller_text(self):

        path = self.path("deck.pptx")
        doc_writers.write_pptx(path, "T", SLIDES)
        deck = pptx.Presentation(path)

        def title_size(slide):
            return slide.shapes.title.text_frame.paragraphs[0].runs[0] \
                .font.size.pt

        self.assertEqual(title_size(deck.slides[1]), 32.0)
        self.assertEqual(title_size(deck.slides[2]), 26.0)

    def test_footer_boxes_have_a_fixed_width_and_wrap(self):

        path = self.path("deck.pptx")
        doc_writers.write_pptx(path, "Cloud Security", SLIDES)
        slide = pptx.Presentation(path).slides[1]

        found = 0

        for item in slide.shapes:

            if item.has_text_frame and item.text_frame.text in (
                "Cloud Security", "1"
            ):
                body = item.text_frame._txBody.bodyPr
                self.assertEqual(body.get("wrap"), "square")
                self.assertIsNone(body.find(
                    "{http://schemas.openxmlformats.org/drawingml/2006/"
                    "main}spAutoFit"))
                found += 1

        self.assertEqual(found, 2)

    def test_no_tool_names_in_file_properties(self):

        path = self.path("deck.pptx")
        doc_writers.write_pptx(path, "My Title", SLIDES)
        props = pptx.Presentation(path).core_properties

        self.assertEqual(props.title, "My Title")
        self.assertEqual(props.author, "")
        self.assertEqual(props.last_modified_by, "")

        path = self.path("doc.docx")
        doc_writers.write_docx(path, "My Title", SECTIONS)
        props = docx.Document(path).core_properties

        self.assertEqual(props.title, "My Title")
        self.assertEqual(props.author, "")
        self.assertNotIn("python-docx", props.author + props.comments)

    # ---------- Word ----------

    def test_document_structure_for_every_theme(self):

        for name in ds.theme_names():

            path = self.path(f"doc_{name}.docx")
            doc_writers.write_docx(path, "Cloud Computing", SECTIONS,
                                   theme=name, kind="essay")

            document = docx.Document(path)
            theme = ds.get_theme(name)

            section = document.sections[0]
            self.assertAlmostEqual(section.page_width.cm, 21.0, places=1)
            self.assertAlmostEqual(section.page_height.cm, 29.7, places=1)
            self.assertTrue(section.different_first_page_header_footer)

            headings = [p.text for p in document.paragraphs
                        if p.style.name == "Heading 1"]
            self.assertEqual(headings,
                             ["Introduction", "Main points", "References"])

            h1 = document.styles["Heading 1"]
            self.assertEqual(h1.font.name, theme.heading_font)
            self.assertEqual(str(h1.font.color.rgb), theme.doc_primary)

            normal = document.styles["Normal"]
            self.assertEqual(normal.font.name, theme.body_font)
            self.assertEqual(str(normal.font.color.rgb), theme.doc_text)

    def test_cover_header_footer_and_references(self):

        path = self.path("doc.docx")
        doc_writers.write_docx(path, "Cloud Computing", SECTIONS,
                               theme="corporate", kind="essay")
        document = docx.Document(path)

        texts = [p.text for p in document.paragraphs]
        self.assertIn("ESSAY", texts)

        self.assertEqual(document.paragraphs[2].style.name, "Title")

        section = document.sections[0]
        self.assertEqual(section.header.paragraphs[0].text, "Cloud Computing")

        footer_xml = etree.tostring(section.footer._element).decode()
        self.assertIn("PAGE", footer_xml)
        self.assertIn("NUMPAGES", footer_xml)

        self.assertEqual(section.first_page_header.paragraphs[0].text, "")

        references = [p for p in document.paragraphs
                      if p.text.startswith(("Author", "Other"))]

        self.assertEqual(len(references), 2)

        for paragraph in references:
            self.assertLess(paragraph.paragraph_format.first_line_indent, 0)

        bullets = [p for p in document.paragraphs
                   if p.style.name == "List Bullet"]
        self.assertEqual([p.text for p in bullets], ["one", "two"])

    def test_placeholders_stay_highlighted(self):

        path = self.path("doc.docx")
        doc_writers.write_docx(path, "T", SECTIONS)
        document = docx.Document(path)

        marked = [r.text for p in document.paragraphs for r in p.runs
                  if r.font.highlight_color]

        self.assertEqual(marked, ["[add source]"])

    def test_word_xml_is_in_the_order_word_requires(self):

        for name in ds.theme_names():

            path = self.path(f"order_{name}.docx")
            doc_writers.write_docx(path, "Order check", SECTIONS,
                                   theme=name, kind="report")

            archive = zipfile.ZipFile(path)
            checked = 0

            for part in archive.namelist():

                if not (part.startswith("word/") and part.endswith(".xml")):
                    continue

                tree = etree.fromstring(archive.read(part))

                for tag, order in (("pPr", PPR_ORDER), ("rPr", RPR_ORDER)):

                    for element in tree.iter(W + tag):

                        names = [c.tag.replace(W, "") for c in element
                                 if c.tag.startswith(W)]
                        positions = [order.index(n) for n in names
                                     if n in order]

                        checked += 1

                        self.assertEqual(
                            positions, sorted(positions),
                            f"{name} {part} {tag}: {names}")

            self.assertGreater(checked, 100)


if __name__ == "__main__":
    unittest.main()