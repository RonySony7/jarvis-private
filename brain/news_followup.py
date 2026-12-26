"""Follow-ups to a news answer. No language model is involved."""

import re
import urllib.error
from datetime import timedelta

_LEAD = re.compile(
    r"^(?:(?:can|cn|could|cud) (?:you|u) )?(?:(?:please|pls|plz) )?",
    re.IGNORECASE,
)

_THEIR = re.compile(
    r"(?:(?:check|look|search|find|get)(?: up| out)?(?: for)? |show me |"
    r"give me |tell me (?:about )?|(?:what|when) (?:is|was|about) )?"
    r"(?:their|its|his|her) (?:latest|last|recent|(?P<next>next)) "
    r"(?P<kind>match|game|result|score|news)",
    re.IGNORECASE,
)

_ABOUT = re.compile(
    r"(?:and )?(?:what|how) about (?:the )?(.+)", re.IGNORECASE
)

_NOT_A_TOPIC = re.compile(
    r"\b(?:i|me|my|you|your|it|its|that|this|these|those|them|they|their|"
    r"his|her|him|he|she|we|us|our|today|tomorrow|yesterday|tonight|now|"
    r"weather|time)\b",
    re.IGNORECASE,
)

_GENERIC = {"", "football", "soccer", "sport", "sports"}

# A request for a match result that no lookup has answered.
_ASKS = re.compile(
    r"(?:check|find|get|show|give|tell|look|what|who|when|did|how)\b",
    re.IGNORECASE,
)

_LIVE = re.compile(
    r"\b(?:latest|last|next|recent|live|today's|todays|yesterday's|"
    r"yesterdays|tonight's|tonights) (?:\w+ )?(?:match|game|score|result)\b"
    r"|\bwho (?:won|is winning)\b.*\b(?:match|game)\b"
    r"|\bscore of\b",
    re.IGNORECASE,
)

_NOT_LIVE = re.compile(
    r"\b(?:i|my|we|our|news|headlines|wikipedia)\b|^(?:search|look ?up)\b",
    re.IGNORECASE,
)


class NewsContext:
    """The last news topic. It lasts two minutes and one message."""

    def __init__(self):
        self._topic = None
        self._expires = None

    def remember(self, topic, now):
        self._topic = topic
        self._expires = now + timedelta(seconds=120)

    def take(self, now):
        topic, self._topic = self._topic, None

        if topic is None or now > self._expires:
            return None

        return topic


def handle_follow_up(router, text, topic):
    """Returns an answer, or None to leave the message to the others."""

    text = _LEAD.sub("", text, count=1)

    if topic is not None:
        reply = _follow(router, text, topic)

        if reply is not None:
            return reply

    if (
        _ASKS.match(text)
        and _LIVE.search(text)
        and not _NOT_LIVE.search(text)
    ):
        return (
            "I can't confirm match results, Sir, and I won't guess. "
            "For headlines, try: news about <team name>"
        )

    return None


def _follow(router, text, topic):

    found = _THEIR.fullmatch(text)
    note = ""
    scores = False

    if found:

        if topic.lower() in _GENERIC:
            router._news_context.remember(topic, router._clock())
            return (
                "Which team do you mean, Sir? "
                "Try: what about <team name>"
            )

        subject = topic
        kind = found.group("kind").lower()
        query = topic

        if kind != "news":

            if found.group("next"):
                query += " next match"
                note = "These are headlines, Sir, not a confirmed fixture.\n"

            else:
                query += " final score"
                scores = True
                note = (
                    "These are search results, Sir, not a confirmed score. "
                    "Please check the dates.\n"
                )

    else:

        found = _ABOUT.fullmatch(text)

        if not found:
            return None

        subject = query = found.group(1).strip()

        if len(subject.split()) > 4 or _NOT_A_TOPIC.search(subject):
            return None

    if not router._valid_query(query):
        return None

    router._news_context.remember(subject, router._clock())

    try:

        if scores:
            return note + router._web_search(query, "w")

        return note + router._news(query)

    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        return router._OFFLINE.format(service=router._service)

    except Exception:
        return router._SOURCE_ERROR.format(service=router._service)