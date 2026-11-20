"""
Splits a message that contains several simple requests into its parts,
for example:

    "what's the weather in Berlin and what time is it"
    -> ["what's the weather in Berlin", "what time is it"]

The split is deliberately conservative. A message is only split when
EVERY part starts like one of JARVIS's deterministic requests (time,
date, weather, news, opening an app, timers, maths, files). Ordinary
conversation, notes and reminders are never split, so a sentence such
as "tell me why cats purr and what they eat" is left alone.

This module only splits text. It never runs anything.
"""

import re

MAX_PARTS = 4

_OPENER = (
    r"(?:"
    r"what(?:'s|s| is)\s+(?:the\s+)?(?:time|date|day|weather|forecast"
    r"|latest\s+news|news|headlines)"
    r"|what\s+time\s+is\s+it"
    r"|what(?:'s|s| is)\s+[\d(]"
    r"|how(?:'s|s| is)\s+the\s+weather"
    r"|(?:tell\s+me|give\s+me)\s+(?:the\s+)?(?:time|date|weather|news|headlines)"
    r"|(?:weather|forecast)\s+(?:in|for|at|today|tomorrow)\b"
    r"|time\s+(?:in|at|for)\s"
    r"|is\s+it\s+the\s+time\s+in\s"
    r"|(?:latest\s+)?(?:news|headlines)\b"
    r"|(?:open|launch)\s+\w"
    r"|(?:set|start)\s+(?:a\s+|an\s+)?(?:\d+[\w\s-]*\s+)?timer"
    r"|(?:calculate|compute)\s"
    r"|(?:list|show|read)\s+(?:me\s+)?(?:my\s+|the\s+)?"
    r"(?:files|notes|timers|reminders|commands)"
    r"|(?:read|show|summari[sz]e)\s+(?:the\s+)?file\s"
    r"|find\s+(?:the\s+)?files?\s"
    r"|search\s+(?:my\s+|the\s+)?files?\s+for\s"
    r")"
)

_SPLIT = re.compile(
    r"\s*;\s*"
    r"|\s*,?\s+(?:and\s+then|and\s+also|and|then|also)\s+(?=" + _OPENER + r")",
    re.IGNORECASE,
)

_OPENER_AT_START = re.compile(_OPENER, re.IGNORECASE)

_POLITE_PREFIX = re.compile(
    r"^(?:jarvis[\s,:]+)?(?:(?:please|could you|can you|would you|will you)\s+)*",
    re.IGNORECASE,
)


def split_compound(text):
    """
    Returns a list of 2 to MAX_PARTS request strings, or None when the
    message should be handled as a single request.
    """

    if not isinstance(text, str):
        return None

    cleaned = text.strip()

    if not cleaned or len(cleaned) > 400:
        return None

    parts = [
        part.strip(" \t,;:.!?")
        for part in _SPLIT.split(cleaned)
        if part and part.strip(" \t,;:.!?")
    ]

    if len(parts) < 2 or len(parts) > MAX_PARTS:
        return None

    for part in parts:

        stripped = _POLITE_PREFIX.sub("", part, count=1)

        if not _OPENER_AT_START.match(stripped):
            return None

    return parts