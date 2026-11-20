# cleanup_duplicate_preferences.py
#
# ONE-TIME DATA CLEANUP SCRIPT — not part of the running app.
#
# Deactivates redundant PREFERENCE memories that share the SAME
# subject, SAME polarity, AND SAME favorite-marked status as a
# newer memory (e.g. "I like photography" / "I love photography"
# / "I like photography!" — three separate active entries that
# all mean the same thing).
#
# Keeps only the most recently created memory in each such group
# active; deactivates the rest (does NOT delete — deactivated
# memories remain visible via "/memories all" and are reversible
# with /update or MemoryManager.activate_memory if needed).
#
# Does NOT touch memories with genuinely different subjects, e.g.
# multiple different favorite colors or favorite sports — those
# are intentionally allowed to coexist and are correctly left
# alone, exactly as tested throughout this session.
#
# UPDATED (this step): also does NOT merge a favorite-marked
# statement (e.g. "my favorite sport is football") with a plain
# preference statement about the same subject (e.g. "I really
# like football") — they carry different meaning and must never
# be treated as interchangeable duplicates, even though they
# share subject and polarity. Confirmed necessary by inspecting
# the actual dry-run output against this database, where the
# earlier (unguarded) version would have incorrectly deactivated
# "my favorite sport is football" (#203) as if it were merely a
# restatement of "I really like football" (#208).
#
# Uses the SAME matching functions already in ollama_brain.py
# (_extract_preference_subject, _get_preference_polarity,
# _preference_subjects_match, _is_favorite_statement) so this
# cleanup is guaranteed consistent with the code fix already
# applied there — no new matching logic is introduced here.
#
# SAFE BY DEFAULT: running this script with no arguments only
# PRINTS what it would do. Nothing in the database is changed
# unless you pass --apply.
#
# USAGE:
#
#   python cleanup_duplicate_preferences.py            (dry run)
#   python cleanup_duplicate_preferences.py --apply    (applies changes)
#
# RECOMMENDED: back up the database first:
#
#   Copy-Item memory\jarvis_memory.db memory\jarvis_memory_backup.db

import sys

from brain.ollama_brain import OllamaBrain
from memory.memory_manager import MemoryCategory


def main():

    apply_changes = "--apply" in sys.argv

    brain = OllamaBrain()

    memories = (
        brain.memory.get_memories_by_category(
            MemoryCategory.PREFERENCE
        )
    )

    groups = []

    skipped = []

    for memory in memories:

        memory_id, content, category, created_at = memory

        subject = (
            brain._extract_preference_subject(
                content
            )
        )

        polarity = (
            brain._get_preference_polarity(
                content
            )
        )

        is_favorite = (
            brain._is_favorite_statement(
                content
            )
        )

        if not subject or polarity not in ("positive", "negative"):

            skipped.append(memory)
            continue

        placed = False

        for group in groups:

            if (
                group["polarity"] == polarity
                and
                group["is_favorite"] == is_favorite
                and
                brain._preference_subjects_match(
                    group["subject"],
                    subject
                )
            ):

                group["members"].append(memory)
                placed = True
                break

        if not placed:

            groups.append(
                {
                    "subject": subject,
                    "polarity": polarity,
                    "is_favorite": is_favorite,
                    "members": [memory]
                }
            )

    duplicate_groups = [
        group
        for group in groups
        if len(group["members"]) > 1
    ]

    if not duplicate_groups:

        print("No duplicate preference memories found. Nothing to do.")
        return

    total_to_deactivate = 0

    print(
        f"Found {len(duplicate_groups)} group(s) of duplicate "
        f"preference memories:\n"
    )

    for group in duplicate_groups:

        members_sorted = sorted(
            group["members"],
            key=lambda m: m[0]
        )

        newest = members_sorted[-1]
        older = members_sorted[:-1]

        total_to_deactivate += len(older)

        favorite_label = (
            "favorite-marked"
            if group["is_favorite"]
            else "plain preference"
        )

        print(
            f"Subject '{group['subject']}' "
            f"({group['polarity']}, {favorite_label}):"
        )

        print(
            f"  KEEP    #{newest[0]}: {newest[1]!r} "
            f"(created {newest[3]})"
        )

        for memory in older:

            print(
                f"  {'DEACTIVATE' if apply_changes else 'WOULD DEACTIVATE'} "
                f"#{memory[0]}: {memory[1]!r} "
                f"(created {memory[3]})"
            )

        print()

    if apply_changes:

        deactivated_count = 0

        for group in duplicate_groups:

            members_sorted = sorted(
                group["members"],
                key=lambda m: m[0]
            )

            older = members_sorted[:-1]

            for memory in older:

                if brain.memory.deactivate_memory(memory[0]):

                    deactivated_count += 1

        print(
            f"Done. Deactivated {deactivated_count} "
            f"redundant preference memories."
        )

    else:

        print(
            f"DRY RUN — no changes made. "
            f"{total_to_deactivate} memories would be deactivated.\n"
            f"Re-run with --apply to actually deactivate them:\n\n"
            f"    python cleanup_duplicate_preferences.py --apply"
        )


if __name__ == "__main__":

    main()