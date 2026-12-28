"""
Small, tested language helpers for JARVIS. Pure text in, text out.

  expand_contractions   "whats my age" -> "what is my age"
  restore_case          gives a lowercased value its original capitals
  answer_identity       truthful answers about JARVIS itself
  canonical_news        "give me football news" -> "news about football"

Nothing here calls the language model or the network.
"""

import re

# ---------------------------------------------------------
# CONTRACTIONS
# ---------------------------------------------------------

_WH = re.compile(
    r"\b(what|who|where|how|when|why)(?:['\u2019]s|s)\b", re.IGNORECASE
)

_QUESTION_START = re.compile(
    r"^\s*(?:jarvis[\s,]+)?(?:please\s+)?"
    r"(?:who|what|where|when|why|how|do|does|did|are|is|can|could|will|"
    r"would|tell)\b",
    re.IGNORECASE,
)

_TEXTING_U = re.compile(r"\bu\b")


def expand_contractions(text):
    """
    what's / whats / who's ...  ->  what is / who is ...
    A lone "u" becomes "you", but only when the message is a question,
    so statements that get stored in memory are never altered.
    """

    if not isinstance(text, str):
        return text

    text = _WH.sub(lambda m: f"{m.group(1)} is", text)

    if _QUESTION_START.match(text):
        text = _TEXTING_U.sub("you", text)

    return text


# ---------------------------------------------------------
# CAPITAL LETTERS
# ---------------------------------------------------------

def restore_case(value, original):
    """
    The brain reads values from a lowercased copy of the text. This finds
    the same words in the original and returns them as the user typed
    them: "alex morgan" -> "Alex Morgan". If the words cannot be found
    the value is returned unchanged.
    """

    if (
        not isinstance(value, str)
        or not value
        or not isinstance(original, str)
    ):
        return value

    match = re.search(re.escape(value), original, re.IGNORECASE)

    if not match:
        return value

    return original[match.start():match.end()]


# ---------------------------------------------------------
# IDENTITY
# ---------------------------------------------------------

def _plain(text):

    text = expand_contractions(text).lower().replace("\u2019", "'")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    text = re.sub(
        r"^(?:hey |hi |hello )?(?:jarvis )?(?:please )?"
        r"(?:(?:can|could) you )?(?:tell me )?",
        "", text,
    )

    return text.strip()


_CREATOR = re.compile(
    r"(?:who|what company) (?:created|made|built|developed|programmed|"
    r"designed|invented|trained|owns|wrote) (?:you|jarvis)"
    r"|who is your (?:creator|maker|developer|owner|author|programmer)"
)

_WHO_ARE_YOU = re.compile(
    r"(?:who|what) are you|introduce yourself|describe yourself"
    r"|about yourself|(?:who|what) is jarvis"
)

_YOUR_NAME = re.compile(r"what is your name|what are you called")

_MODEL = re.compile(
    r"(?:what|which) (?:language )?(?:model|llm|ai|brain) "
    r"(?:are you using|do you use|are you running|are you|powers you)"
    r"|what (?:are you running on|powers you)"
)

_ARE_YOU = re.compile(
    r"are you (?:chat ?gpt|gpt ?\d*|openai|gemini|claude|copilot|siri|"
    r"alexa|bard|llama|gemma)(?: .*)?"
)

_PRIVACY = re.compile(
    r"(?:are you|do you work) (?:online|offline)"
    r"|do you (?:use|need) (?:the )?internet"
    r"|are you connected to the internet"
    r"|do you send (?:my )?data (?:anywhere|to the cloud)"
    r"|is my data (?:safe|private|secure)"
    r"|where (?:is|do you (?:keep|store)) my (?:data|memories)"
)


def answer_identity(text, model_name="the local language model"):
    """
    Returns a truthful answer about JARVIS itself, or None when the
    message is not an identity question.
    """

    if not isinstance(text, str):
        return None

    plain = _plain(text)

    if not plain:
        return None

    if _CREATOR.fullmatch(plain):
        return (
            "I was built as a personal project and I run entirely on "
            "this computer, Sir. My language model is "
            f"{model_name}, running locally through Ollama."
        )

    if _YOUR_NAME.fullmatch(plain):
        return "My name is JARVIS, Sir."

    if _WHO_ARE_YOU.fullmatch(plain):
        return (
            "I am JARVIS, Sir, a personal assistant that runs entirely on "
            "this computer. I remember what you tell me, handle simple "
            "commands, look things up on the web, read your approved "
            "files and help write essays, reports, presentations and "
            "small code projects."
        )

    if _MODEL.fullmatch(plain):
        return (
            f"I use {model_name} through Ollama, running locally on this "
            "computer, Sir."
        )

    found = _ARE_YOU.fullmatch(plain)

    if found:

        if "gemma" in plain:
            return (
                f"My language model is {model_name}, Sir. I am JARVIS, "
                "the assistant built around it."
            )

        return (
            "No, Sir. I am JARVIS. I run a local language model "
            f"({model_name}) through Ollama on this computer."
        )

    if _PRIVACY.fullmatch(plain):
        return (
            "I run on this computer, Sir. Your memories stay in a local "
            "database. I use the internet only when you ask for "
            "something like weather, Wikipedia or news, and then only the "
            "words of that request, for example a city name, are sent to "
            "the public service that answers it."
        )

    return None


# ---------------------------------------------------------
# NEWS REQUESTS
# ---------------------------------------------------------

_NEWS_VERB = re.compile(
    r"^(?:(?:cn|cud|can|could) u |(?:cn|cud) you )?"
    r"(?:(?:tell|give|show|read|get|find|bring)(?: me)?|i want|i need|"
    r"can i (?:get|have|see)|could you (?:tell|give|show)(?: me)?)\s+"
    r"(?:the |some |any )?",
    re.IGNORECASE,
)

_NEWS_ADJECTIVES = re.compile(
    r"^(?:(?:latest|top|todays|today's|current|recent|breaking|new|big)"
    r"\s+)+",
    re.IGNORECASE,
)

_NEWS_TAIL = re.compile(
    r"\s+(?:for today|right now|today|now|please)$", re.IGNORECASE
)

_NEWS_SHAPE = re.compile(
    r"(?:(?P<topic>.+?)\s+)?(?:news|headlines)"
    r"(?:\s+(?:about|on|for|from)\s+(?P<after>.+))?"
)

# Topics that may be asked for without a verb: "football news",
# "movie updates". A fixed list, so that "good news", "fake news"
# or "software updates" are never mistaken for a headline request.
_TOPICS = (
    r"(?P<topic>football|soccer|sports?|tech|technology|business|"
    r"science|world|movies?|films?|music|gaming|health)"
)

_BARE_NEWS = re.compile(
    r"(?:(?:what is|what are) (?:the )?|any |the )?"
    r"(?:(?:latest|top|todays|today's|current|recent|breaking|new|big)"
    r"\s+)*"
    + _TOPICS +
    r"\s+(?:news(?:\s+updates)?|headlines|updates)"
    r"(?:\s+(?:for today|right now|today|now|please))*"
)

# "give me football updates": "updates" counts only for listed topics.
_TOPIC_UPDATES = re.compile(_TOPICS + r"\s+(?:news\s+)?updates")


def canonical_news(text):
    """
    Rewrites natural news requests into the two forms the web router
    already understands:  "latest news"  and  "news about <topic>".
    Everything else is returned unchanged.
    """

    if not isinstance(text, str):
        return text

    lowered = text.strip().replace("\u2019", "'").lower()

    # The whole message is a listed topic plus "news" or "updates".
    bare = _BARE_NEWS.fullmatch(lowered.rstrip(" ?.!"))

    if bare:
        return f"news about {bare.group('topic')}"

    if lowered.rstrip(" ?.!") == "breaking news":
        return "latest news"

    if not _NEWS_VERB.match(lowered):
        return text

    rest = _NEWS_VERB.sub("", lowered, count=1)
    rest = _NEWS_TAIL.sub("", rest)
    rest = _NEWS_ADJECTIVES.sub("", rest)

    updates = _TOPIC_UPDATES.fullmatch(rest.strip())

    if updates:
        return f"news about {updates.group('topic')}"

    found = _NEWS_SHAPE.fullmatch(rest.strip())

    if not found:
        return text

    topic = (found.group("topic") or "").strip()
    after = (found.group("after") or "").strip()

    topic = re.sub(r"^the\s+", "", topic)

    if topic and after:
        return text

    chosen = topic or after

    if not chosen:
        return "latest news"

    if len(chosen.split()) > 4:
        return text

    return f"news about {chosen}"