"""
Builds sample Word and PowerPoint files in every theme so you can open
them and choose a look. The text is generic: no personal data.

Run from the project root:
    python .\\make_design_samples.py

Files go to Documents\\JARVIS_files\\assignments\\design_samples
(or to a folder you pass as the first argument).
"""

import os
import sys

from brain import design_system, doc_writers

SLIDES = [
    {"title": "Why cloud security matters",
     "bullets": ["Data and applications now live outside the office",
                 "A single misconfiguration can expose thousands of records",
                 "Security is a shared job between provider and customer"],
     "notes": "Open with a recent, well-known incident from the news."},
    {"title": "The shared responsibility model",
     "bullets": ["Providers secure the infrastructure",
                 "Customers secure their data, accounts and settings",
                 "Responsibility shifts with the service model",
                 "Knowing the boundary prevents dangerous gaps"],
     "notes": "Draw the boundary on the whiteboard if possible."},
    {"title": "Common threats",
     "bullets": ["Misconfigured storage and access controls",
                 "Stolen credentials and weak identity management",
                 "Insecure interfaces and interfaces left open"],
     "notes": "Give one concrete example per threat."},
    {"title": "Practical controls",
     "bullets": ["Multi-factor authentication for every account",
                 "Least-privilege access and regular reviews",
                 "Encryption of data at rest and in transit",
                 "Logging, monitoring and tested backups"],
     "notes": "Stress that controls work only when they are maintained."},
    {"title": "Conclusion",
     "bullets": ["Cloud security is ongoing work, not a one-time setup",
                 "Clear ownership and simple controls prevent most incidents",
                 "Review the setup regularly"],
     "notes": "Finish with the three habits to remember."},
]

SECTIONS = [
    ("Introduction",
     "Cloud computing has changed how organisations store data and run "
     "software. This sample document shows how JARVIS formats an essay: "
     "a cover page, numbered pages, clear headings and readable body "
     "text.\n\nThe text here is placeholder content. Real documents use "
     "the length, level and rules you give JARVIS."),
    ("Main discussion",
     "Good formatting makes a document easier to read and easier to mark. "
     "Headings are coloured and underlined, paragraphs have comfortable "
     "spacing, and the page number sits in the footer.\n\n"
     "Claims that need a reference are marked so they cannot be missed "
     "[add source].\n\n- Bullet lists use the same font as the body\n"
     "- Spacing between items stays even"),
    ("Conclusion",
     "A consistent design saves time at the end of an assignment, because "
     "the structure and styling are already in place."),
    ("References",
     "- Author, A. (2020). Example reference one. Example Publisher.\n"
     "- Writer, B. (2021). Example reference two. Example Journal."),
]


def main():

    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        os.path.expanduser("~"), "Documents", "JARVIS_files",
        "assignments", "design_samples",
    )

    os.makedirs(folder, exist_ok=True)

    for name in design_system.theme_names():

        deck = os.path.join(folder, f"sample_deck_{name}.pptx")
        document = os.path.join(folder, f"sample_essay_{name}.docx")

        doc_writers.write_pptx(deck, "Cloud Security", SLIDES, theme=name)
        doc_writers.write_docx(document, "Cloud Computing", SECTIONS,
                               theme=name, kind="essay")

        print(f"{design_system.get_theme(name).label}:")
        print(f"  {deck}")
        print(f"  {document}")

    print("\nOpen them, pick a look, then put the theme name in "
          "config\\design.json like this:")
    print('  {"theme": "corporate"}')


main()