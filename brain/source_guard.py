"""
Stops the language model claiming a source it never looked up.

Real lookups are answered by the routers before the model runs, so a
"Source:" line or a list of "headlines" in a model reply has nothing
behind it. No model is used here.
"""

import re

NOT_LOOKED_UP = (
    "I haven't looked that up, Sir, so I can't give you headlines or "
    "a source. Say 'news' for the latest headlines."
)

# "Source: X", "**Sources:**" at the start of a line, or "(Source: X)".
_CLAIM = re.compile(
    r"(?:^[ \t>*_\-\[(]*|\()sources?[ \t*_]*:",
    re.IGNORECASE | re.MULTILINE,
)

# The user is asking about sources, so the word belongs in the reply.
_ASKED = re.compile(
    r"\b(?:sources?|cite|cites|citing|citations?|referenc\w*)\b",
    re.IGNORECASE,
)

# "Here are some positive news headlines:" or "Headlines about X:".
_HEADLINES = re.compile(
    r"\bhere(?: are| is|['\u2019]s)\b[^.!?:\n]{0,60}"
    r"\b(?:headlines?|news stories|news items)\b"
    r"|^[ \t>*_\-]*(?:(?:latest|top|today['\u2019]?s) )?(?:news )?headlines\b"
    r"[^.!?\n]{0,60}:",
    re.IGNORECASE | re.MULTILINE,
)

# The user wants invented text, so example headlines are expected.
_WRITING = re.compile(
    r"\b(?:write|draft|invent|imagine|make up|example|sample|fictional|story)\b",
    re.IGNORECASE,
)


def guard_sources(prompt, answer):

    if _ASKED.search(prompt):
        return answer

    if _CLAIM.search(answer):
        return NOT_LOOKED_UP

    if _HEADLINES.search(answer) and not _WRITING.search(prompt):
        return NOT_LOOKED_UP

    return answer
