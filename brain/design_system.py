"""
Design system for JARVIS documents: one set of themes (colours, fonts,
layouts) used to build professional Word documents and PowerPoint decks.

A theme is plain data. The builders read the theme, so changing the look
of every document means changing one theme, not the writing code.

Everything here is free: python-docx and python-pptx only, no templates
to download, no images required.

Theme choice: pass a theme name, or put {"theme": "modern"} in
config/design.json. Available: corporate, modern, minimal.
"""

import json
import os
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Theme:

    name: str
    label: str

    # slides
    cover_bg: str
    cover_title: str
    cover_sub: str
    deco: str
    content_bg: str
    content_title: str
    text: str
    muted: str
    border: str
    bullet: str
    accent: str

    # word documents (always printed on white paper)
    doc_primary: str
    doc_accent: str
    doc_text: str

    heading_font: str
    body_font: str


THEMES = {

    "corporate": Theme(
        name="corporate", label="Corporate blue",
        cover_bg="1B365D", cover_title="FFFFFF", cover_sub="BFD4EE",
        deco="24477A", content_bg="FFFFFF", content_title="1B365D",
        text="1F2933", muted="6B7785", border="D8DEE6",
        bullet="2E86DE", accent="2E86DE",
        doc_primary="1B365D", doc_accent="2E86DE", doc_text="1F2933",
        heading_font="Calibri", body_font="Calibri",
    ),

    "modern": Theme(
        name="modern", label="Modern dark",
        cover_bg="0B1220", cover_title="FFFFFF", cover_sub="7DD3FC",
        deco="13203A", content_bg="0F172A", content_title="FFFFFF",
        text="E2E8F0", muted="94A3B8", border="233047",
        bullet="22D3EE", accent="22D3EE",
        doc_primary="0F172A", doc_accent="0891B2", doc_text="1E293B",
        heading_font="Segoe UI", body_font="Segoe UI",
    ),

    "minimal": Theme(
        name="minimal", label="Minimal clean",
        cover_bg="FFFFFF", cover_title="111111", cover_sub="777777",
        deco="F3F3F3", content_bg="FFFFFF", content_title="111111",
        text="2B2B2B", muted="8A8A8A", border="E3E3E3",
        bullet="B3261E", accent="B3261E",
        doc_primary="111111", doc_accent="B3261E", doc_text="2B2B2B",
        heading_font="Georgia", body_font="Calibri",
    ),
}

DEFAULT_THEME = "corporate"


def theme_names():

    return list(THEMES)


def load_theme_name(config_path="config/design.json"):
    """Theme chosen in config/design.json, or the default."""

    try:

        with open(config_path, "r", encoding="utf-8") as f:
            name = json.load(f).get("theme")

        if name in THEMES:
            return name

    except (OSError, ValueError, AttributeError):
        pass

    return DEFAULT_THEME


def get_theme(name=None):

    if isinstance(name, Theme):
        return name

    return THEMES.get(name) or THEMES[load_theme_name()]


# =========================================================
# POWERPOINT
# =========================================================

SLIDE_W = 13.333
SLIDE_H = 7.5


def build_pptx(path, title, slides, theme=None, subtitle=None):
    """
    slides: list of {"title", "bullets", "notes"}. A cover slide is added
    first. 16:9, themed backgrounds, accent shapes, real bullets, footer
    with the deck title and the slide number, speaker notes.
    """

    from lxml import etree
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from pptx.oxml.ns import qn
    from pptx.util import Inches, Pt

    t = get_theme(theme)

    def rgb(value):
        return RGBColor.from_string(value)

    def shape(slide, kind, left, top, width, height, color):

        item = slide.shapes.add_shape(
            kind, Inches(left), Inches(top), Inches(width), Inches(height)
        )
        item.fill.solid()
        item.fill.fore_color.rgb = rgb(color)
        item.line.fill.background()
        item.shadow.inherit = False

        return item

    def style_runs(paragraph, size, color, bold=False, font=None):

        for run in paragraph.runs:
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.color.rgb = rgb(color)
            run.font.name = font or t.body_font

    def place(item, left, top, width, height):

        item.left = Inches(left)
        item.top = Inches(top)
        item.width = Inches(width)
        item.height = Inches(height)

    def text_frame(item, anchor):

        frame = item.text_frame
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.vertical_anchor = anchor
        frame.margin_left = frame.margin_right = Inches(0.05)

        return frame

    def bullet(paragraph, color, indent=0.4):

        properties = paragraph._p.get_or_add_pPr()
        properties.set("marL", str(int(Inches(indent))))
        properties.set("indent", str(-int(Inches(indent))))

        for tag in ("a:buNone", "a:buAutoNum", "a:buChar", "a:buClr",
                    "a:buFont"):
            for element in properties.findall(qn(tag)):
                properties.remove(element)

        colour = etree.SubElement(properties, qn("a:buClr"))
        etree.SubElement(colour, qn("a:srgbClr")).set("val", color)

        font = etree.SubElement(properties, qn("a:buFont"))
        font.set("typeface", "Arial")

        etree.SubElement(properties, qn("a:buChar")).set("char", "\u25cf")

    def fixed_box(item):
        """Fixed width, wrapping on, no shrink-to-text."""

        frame = item.text_frame
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.NONE

        return frame

    def background(slide, color):

        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = rgb(color)

    presentation = Presentation()
    presentation.slide_width = Inches(SLIDE_W)
    presentation.slide_height = Inches(SLIDE_H)

    properties = presentation.core_properties
    properties.title = title
    properties.author = ""
    properties.last_modified_by = ""
    properties.comments = ""
    properties.subject = ""

    # ---------- cover ----------
    cover = presentation.slides.add_slide(presentation.slide_layouts[0])
    background(cover, t.cover_bg)

    shape(cover, MSO_SHAPE.OVAL, 9.2, -1.6, 6.2, 6.2, t.deco)
    shape(cover, MSO_SHAPE.OVAL, 10.8, 4.6, 3.8, 3.8, t.deco)
    shape(cover, MSO_SHAPE.RECTANGLE, 0.9, 2.55, 1.3, 0.1, t.accent)

    heading = cover.shapes.title
    place(heading, 0.9, 2.85, 8.1, 2.0)
    frame = text_frame(heading, MSO_ANCHOR.TOP)
    frame.text = title
    size = 46 if len(title) <= 28 else 38 if len(title) <= 50 else 30
    for paragraph in frame.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        style_runs(paragraph, size, t.cover_title, True, t.heading_font)

    sub = cover.placeholders[1]
    place(sub, 0.9, 5.2, 8.1, 0.9)
    frame = text_frame(sub, MSO_ANCHOR.TOP)
    frame.text = subtitle or datetime.now().strftime("%d %B %Y").lstrip("0")
    for paragraph in frame.paragraphs:
        paragraph.alignment = PP_ALIGN.LEFT
        style_runs(paragraph, 18, t.cover_sub, False, t.body_font)

    # ---------- content slides ----------
    footer_title = title if len(title) <= 70 else title[:67] + "..."

    for number, slide_data in enumerate(slides, 2):

        slide = presentation.slides.add_slide(presentation.slide_layouts[1])
        background(slide, t.content_bg)

        shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, 0.22, SLIDE_H, t.accent)

        heading = slide.shapes.title
        place(heading, 0.9, 0.5, 11.6, 1.05)
        frame = text_frame(heading, MSO_ANCHOR.MIDDLE)
        frame.text = slide_data.get("title", "")
        heading_size = 32 if len(frame.text) <= 42 else 26
        for paragraph in frame.paragraphs:
            paragraph.alignment = PP_ALIGN.LEFT
            style_runs(paragraph, heading_size, t.content_title, True,
                       t.heading_font)

        shape(slide, MSO_SHAPE.RECTANGLE, 0.95, 1.62, 1.3, 0.07, t.accent)

        bullets = slide_data.get("bullets") or [""]
        amount = sum(len(b) for b in bullets)
        size = 28 if amount <= 170 else 24 if amount <= 380 else 20

        body = slide.placeholders[1]
        place(body, 0.9, 2.0, 11.4, 4.55)
        frame = text_frame(body, MSO_ANCHOR.TOP)
        frame.text = bullets[0]

        for extra in bullets[1:]:
            frame.add_paragraph().text = extra

        for paragraph in frame.paragraphs:
            paragraph.alignment = PP_ALIGN.LEFT
            paragraph.space_after = Pt(22 if len(bullets) <= 3 else 16)
            paragraph.line_spacing = 1.1
            style_runs(paragraph, size, t.text, False, t.body_font)
            bullet(paragraph, t.bullet)

        # footer
        shape(slide, MSO_SHAPE.RECTANGLE, 0.95, 6.88, 11.45, 0.012, t.border)

        left = slide.shapes.add_textbox(
            Inches(0.9), Inches(6.95), Inches(9.0), Inches(0.35)
        )
        frame = fixed_box(left)
        frame.text = footer_title
        frame.paragraphs[0].alignment = PP_ALIGN.LEFT
        style_runs(frame.paragraphs[0], 11, t.muted, False, t.body_font)

        right = slide.shapes.add_textbox(
            Inches(11.4), Inches(6.95), Inches(1.0), Inches(0.35)
        )
        frame = fixed_box(right)
        frame.text = str(number - 1)
        frame.paragraphs[0].alignment = PP_ALIGN.RIGHT
        style_runs(frame.paragraphs[0], 11, t.accent, True, t.body_font)

        notes = slide_data.get("notes")

        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    presentation.save(path)


# =========================================================
# WORD
# =========================================================

def build_docx(path, title, sections, theme=None, kind=None, subtitle=None):
    """
    sections: list of (heading, text). Cover page, themed styles, header
    and footer with page numbers (not on the cover), highlighted
    [add source] placeholders, hanging-indent reference list.
    """

    import docx
    from docx.enum.text import (
        WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX,
    )
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    import re

    t = get_theme(theme)

    def rgb(value):
        return RGBColor.from_string(value)

    def set_font(style, name, size, color, bold=None, italic=None):

        style.font.name = name
        style.font.size = Pt(size)
        style.font.color.rgb = rgb(color)

        if bold is not None:
            style.font.bold = bold

        if italic is not None:
            style.font.italic = italic

        properties = style.element.get_or_add_rPr()
        fonts = properties.find(qn("w:rFonts"))

        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            properties.append(fonts)

        for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            fonts.set(qn(attribute), name)

        for attribute in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme",
                          "w:cstheme"):
            if fonts.get(qn(attribute)) is not None:
                del fonts.attrib[qn(attribute)]

    # Elements that must come AFTER w:pBdr inside w:pPr (OOXML order).
    after_border = (
        "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku",
        "w:wordWrap", "w:overflowPunct", "w:topLinePunct",
        "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi", "w:adjustRightInd",
        "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
        "w:mirrorIndents", "w:suppressOverlap", "w:jc",
        "w:textDirection", "w:textAlignment", "w:textboxTightWrap",
        "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr",
        "w:pPrChange",
    )

    def border(paragraph_or_style, side, color, size=6, space=1):

        properties = paragraph_or_style._element.get_or_add_pPr() \
            if hasattr(paragraph_or_style, "_element") \
            else paragraph_or_style.get_or_add_pPr()

        edges = properties.find(qn("w:pBdr"))

        if edges is None:
            edges = OxmlElement("w:pBdr")
            properties.insert_element_before(edges, *after_border)

        line = OxmlElement(f"w:{side}")
        line.set(qn("w:val"), "single")
        line.set(qn("w:sz"), str(size))
        line.set(qn("w:space"), str(space))
        line.set(qn("w:color"), color)
        edges.append(line)

    def field(paragraph, instruction, size=9, color=t.doc_accent):

        run = paragraph.add_run()
        run.font.size = Pt(size)
        run.font.color.rgb = rgb(color)

        for kind_, text in (("begin", None), (None, instruction),
                            ("separate", None), ("text", "1"),
                            ("end", None)):

            if kind_ in ("begin", "separate", "end"):
                element = OxmlElement("w:fldChar")
                element.set(qn("w:fldCharType"), kind_)
            elif kind_ == "text":
                element = OxmlElement("w:t")
                element.text = text
            else:
                element = OxmlElement("w:instrText")
                element.set(qn("xml:space"), "preserve")
                element.text = text

            run._r.append(element)

    document = docx.Document()

    # ---------- properties ----------
    core = document.core_properties
    core.title = title
    core.author = ""
    core.last_modified_by = ""
    core.comments = ""
    core.subject = ""
    core.keywords = ""

    # ---------- page ----------
    section = document.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.5)
    section.top_margin = Cm(2.4)
    section.bottom_margin = Cm(2.2)
    section.different_first_page_header_footer = True

    # ---------- styles ----------
    styles = document.styles

    normal = styles["Normal"]
    set_font(normal, t.body_font, 11, t.doc_text)
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.15

    title_style = styles["Title"]
    set_font(title_style, t.heading_font, 32, t.doc_primary, True)
    title_style.paragraph_format.space_after = Pt(10)
    title_style.paragraph_format.line_spacing = 1.0

    first = styles["Heading 1"]
    set_font(first, t.heading_font, 17, t.doc_primary, True)
    first.paragraph_format.space_before = Pt(20)
    first.paragraph_format.space_after = Pt(8)
    first.paragraph_format.keep_with_next = True
    border(first.element, "bottom", t.doc_accent, 6, 3)

    second = styles["Heading 2"]
    set_font(second, t.heading_font, 13.5, t.doc_accent, True)
    second.paragraph_format.space_before = Pt(14)
    second.paragraph_format.space_after = Pt(4)
    second.paragraph_format.keep_with_next = True

    bullets = styles["List Bullet"]
    set_font(bullets, t.body_font, 11, t.doc_text)
    bullets.paragraph_format.space_after = Pt(4)

    # ---------- cover page ----------
    spacer = document.add_paragraph()
    spacer.paragraph_format.space_before = Pt(150)
    spacer.paragraph_format.space_after = Pt(0)

    if kind:
        label = document.add_paragraph()
        run = label.add_run(kind.upper())
        run.font.size = Pt(11)
        run.font.bold = True
        run.font.color.rgb = rgb(t.doc_accent)
        run.font.name = t.body_font
        label.paragraph_format.space_after = Pt(6)

        properties = run._r.get_or_add_rPr()
        spacing = OxmlElement("w:spacing")
        spacing.set(qn("w:val"), "60")
        properties.insert_element_before(
            spacing, "w:w", "w:kern", "w:position", "w:sz", "w:szCs",
            "w:highlight", "w:u", "w:effect", "w:bdr", "w:shd",
            "w:fitText", "w:vertAlign", "w:rtl", "w:cs", "w:em",
            "w:lang", "w:eastAsianLayout", "w:specVanish", "w:oMath",
        )

    document.add_heading(title, level=0)

    rule = document.add_paragraph()
    rule.paragraph_format.space_after = Pt(14)
    border(rule, "bottom", t.doc_accent, 18, 1)

    date_line = document.add_paragraph()
    run = date_line.add_run(
        subtitle or datetime.now().strftime("%d %B %Y").lstrip("0")
    )
    run.font.size = Pt(12)
    run.font.color.rgb = rgb("6B7785")

    date_line.add_run().add_break(WD_BREAK.PAGE)

    # ---------- header and footer (not on the cover) ----------
    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    text = title if len(title) <= 70 else title[:67] + "..."
    run = header.add_run(text)
    run.font.size = Pt(9)
    run.font.color.rgb = rgb("6B7785")
    border(header, "bottom", "D8DEE6", 4, 4)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("Page ")
    run.font.size = Pt(9)
    run.font.color.rgb = rgb("6B7785")
    field(footer, "PAGE")
    run = footer.add_run(" of ")
    run.font.size = Pt(9)
    run.font.color.rgb = rgb("6B7785")
    field(footer, "NUMPAGES")

    # ---------- body ----------
    def add_runs(paragraph, content):

        for part in re.split(r"(\[add source\])", content):

            if not part:
                continue

            run = paragraph.add_run(part)

            if part == "[add source]":
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW

    for heading, body in sections:

        if heading:
            document.add_heading(heading, level=1)

        is_references = (heading or "").strip().lower() in (
            "references", "bibliography", "sources",
        )

        for block in re.split(r"\n\s*\n", (body or "").strip()):

            lines = [line for line in block.split("\n") if line.strip()]

            if not lines:
                continue

            listed = all(
                line.strip().startswith(("- ", "\u2022 ", "* "))
                for line in lines
            )

            if listed and is_references:

                for line in lines:

                    paragraph = document.add_paragraph()
                    paragraph.paragraph_format.left_indent = Cm(1.0)
                    paragraph.paragraph_format.first_line_indent = Cm(-1.0)
                    paragraph.paragraph_format.space_after = Pt(6)
                    add_runs(paragraph, line.strip()[2:].strip())

            elif listed:

                for line in lines:

                    paragraph = document.add_paragraph(style="List Bullet")
                    add_runs(paragraph, line.strip()[2:].strip())

            else:

                paragraph = document.add_paragraph()
                add_runs(paragraph, " ".join(l.strip() for l in lines))

    document.save(path)