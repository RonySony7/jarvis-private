"""
Football scores from football-data.org, decided and written by Python.

The API key is read from the FOOTBALL_DATA_KEY environment variable.
Only a date range is sent. No language model is used, and no score is
ever guessed. Free scores can be delayed, and every reply says so.

Short follow-ups ("united", "what about Chelsea", "their last game")
are understood for a few minutes after a score question.
"""

import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

API_URL = "https://api.football-data.org/v4/matches"
DAYS_BACK = 8
FOOTER = "Source: football-data.org (free scores can be delayed)"
FOLLOW_UP_SECONDS = 180

_COMPETITIONS = {
    "champions league": "CL",
    "premier league": "PL",
    "bundesliga": "BL1",
    "la liga": "PD",
    "serie a": "SA",
    "ligue 1": "FL1",
    "eredivisie": "DED",
    "championship": "ELC",
    "world cup": "WC",
    "football": None,
    "soccer": None,
}

_ALIASES = {
    "barca": "barcelona",
    "spurs": "tottenham",
    "man utd": "man united",
    "inter milan": "inter",
    "bayern munich": "bayern",
    "atletico madrid": "atleti",
}

# Used only to tell "no recent match" apart from "not about football".
_KNOWN_CLUBS = {
    "arsenal", "chelsea", "liverpool", "man city", "man united",
    "manchester city", "manchester united", "manchester", "tottenham",
    "newcastle", "aston villa", "everton", "west ham", "barcelona",
    "real madrid", "atleti", "juventus", "milan", "inter", "napoli",
    "roma", "bayern", "dortmund", "leverkusen", "leipzig", "psg",
    "marseille", "ajax", "benfica", "porto",
}

_NOT_FOOTBALL = {
    "credit", "test", "exam", "iq", "my", "our", "your", "z", "gpa",
    "sleep", "review", "cricket", "nba", "nfl", "nhl", "basketball",
    "tennis", "golf", "hockey", "baseball", "rugby", "search", "google",
    "find", "look", "web", "check", "write", "explain", "how", "why",
}

_LEAD = re.compile(
    r"^(?:hey |ok )?(?:jarvis[, ]+)?(?:(?:can|cn|could) (?:you|u) )?"
    r"(?:please )?(?:(?:tell|give|show) me )?"
    r"(?:(?:what is|what's|whats|what was) )?(?:the )?(?:(?:latest|last) )?"
)

_WHEN = r"(?: (?:today|tonight|now|yesterday|last night|please))*"

_SHAPES = (
    re.compile(r"(?P<name>.+?)(?: (?:match|game))? scores?" + _WHEN),
    re.compile(r"(?P<name>.+?) (?:match|game) results?" + _WHEN),
    re.compile(
        r"(?:scores?|results?) (?:of|for|in) (?:the )?(?P<name>.+?)"
        r"(?: (?:match|game))?" + _WHEN
    ),
)

_LAST_GAME = (
    re.compile(
        r"(?:(?:when|what) (?:was|is) )?(?P<name>.+?) "
        r"(?:last|latest|previous) (?:match|game)(?: result)?"
    ),
    re.compile(
        r"(?:(?:when|what) (?:was|is) )?(?:the )?"
        r"(?:last|latest|previous) (?:match|game) (?:of|for) (?P<name>.+)"
    ),
)

_ABOUT = re.compile(r"(?:and )?(?:what|how) about (?P<name>.+)|and (?P<other>.+)")

_PICK = re.compile(r"^(?:(?:no|sorry)[, ]+)?(?:i (?:meant|mean) )?(?:the )?")

_STARTED = {"IN_PLAY", "PAUSED", "FINISHED", "AWARDED", "SUSPENDED"}


def _clean(message):
    return " ".join(message.lower().split()).rstrip(" ?.!")


def parse(message):
    """The team or competition asked about, or None."""

    text = _LEAD.sub("", _clean(message), count=1)

    for shape in _SHAPES:
        found = shape.fullmatch(text)

        if found:
            name = found.group("name").removesuffix("'s").strip()
            words = name.split()

            if len(words) > 4 or _NOT_FOOTBALL.intersection(words):
                return None

            return _ALIASES.get(name, name)

    return None


def _words(text):
    plain = unicodedata.normalize("NFKD", text or "")
    plain = plain.encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z0-9]+", plain))


def _is_team(name, team):
    wanted = _words(name)

    if not wanted:
        return False

    if name == (team.get("tla") or "").lower():
        return True

    return any(
        wanted <= _words(team.get(key)) for key in ("shortName", "name")
    )


def _day(match):
    moment = datetime.fromisoformat(match["utcDate"].replace("Z", "+00:00"))
    return moment.astimezone().date()


def _side(score, side):
    """v4 uses home/away; some of its own examples use homeTeam/awayTeam."""
    node = score or {}
    value = node.get(side)
    return node.get(side + "Team") if value is None else value


def _line(match):
    home = match["homeTeam"].get("shortName") or match["homeTeam"]["name"]
    away = match["awayTeam"].get("shortName") or match["awayTeam"]["name"]
    score = match.get("score") or {}
    goals = [_side(score.get("fullTime"), s) for s in ("home", "away")]
    status = match["status"]

    if status not in _STARTED:
        result = f"{home} v {away}, {status.lower().replace('_', ' ')}"
    elif None in goals:
        result = f"{home} v {away}, score not available yet"
    else:
        result = f"{home} {goals[0]}-{goals[1]} {away}"

    notes = [match["competition"]["name"], f"{_day(match):%d %b}"]

    if status in ("IN_PLAY", "PAUSED"):
        notes.append("in play")
    elif status == "SUSPENDED":
        notes.append("suspended")
    elif score.get("duration") == "PENALTY_SHOOTOUT":
        notes.append("total includes the penalty shoot-out")

    return f"- {result} ({', '.join(notes)})"


def fetch_matches(key, start, end):
    # dateTo itself is not included by the service.
    url = f"{API_URL}?dateFrom={start}&dateTo={end + timedelta(days=1)}"
    request = urllib.request.Request(url, headers={"X-Auth-Token": key})

    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))["matches"]


def _lookup(name, fetch, today, key):
    """(reply or None, the one team answered, teams to choose between)."""

    is_competition = name in _COMPETITIONS
    known = is_competition or name in _KNOWN_CLUBS
    key = key or os.environ.get("FOOTBALL_DATA_KEY")

    def failed(text):
        return (text if known else None), None, []

    if not key:
        return failed(
            "I have no football-data.org key, Sir, so I can't check that."
        )

    today = today or date.today()

    try:
        matches = fetch(key, today - timedelta(days=DAYS_BACK), today)
    except urllib.error.HTTPError as error:
        return failed(
            f"The score service refused the request, Sir (error {error.code})."
        )
    except (OSError, ValueError, KeyError):
        return failed("I couldn't reach the score service, Sir.")

    matches = sorted(matches, key=lambda m: m["utcDate"], reverse=True)

    if is_competition:
        code = _COMPETITIONS[name]
        played = [
            m for m in matches
            if m["status"] in _STARTED
            and (code is None or m["competition"].get("code") == code)
        ]

        if not played:
            return (
                f"I found no {name} results in the last {DAYS_BACK} days, "
                f"Sir.\n{FOOTER}"
            ), None, []

        latest = _day(played[0])
        heading = (
            "Today's scores, Sir:" if latest == today
            else f"No scores today, Sir. The latest were on {latest:%d %b}:"
        )
        lines = [_line(m) for m in reversed(played) if _day(m) == latest]

        return "\n".join([heading, *lines, FOOTER]), None, []

    found = {}

    for match in matches:
        for team in (match["homeTeam"], match["awayTeam"]):
            if team.get("name") and _is_team(name, team):
                found.setdefault(team["name"], []).append(match)

    if len(found) > 1:
        options = sorted(found)
        return (
            f"Which one do you mean, Sir: {' or '.join(options)}?",
            None,
            options,
        )

    team = next(iter(found), None)
    played = [m for m in found.get(team, []) if m["status"] in _STARTED]

    if played:
        reply = "\n".join(["Latest score, Sir:", _line(played[0]), FOOTER])
        return reply, team, []

    if not (known or found):
        return None, None, []

    return (
        f"I found no {name.title()} score in the last {DAYS_BACK} days in "
        f"the competitions the free plan covers, Sir.\n{FOOTER}"
    ), team or name, []


# Team answered and teams offered by the latest answer() call.
_last = (None, [])


def answer(message, fetch=fetch_matches, today=None, key=None):
    """A reply for a football score question, or None for anything else."""

    global _last
    name = parse(message)

    if not name:
        return None

    reply, team, options = _lookup(name, fetch, today, key)
    _last = (team, options)
    return reply


def _known_name(name):
    """A club or competition we recognise, allowing "madrids", or None."""

    name = name.strip().removesuffix("'s").removeprefix("the ")

    for candidate in (name, name.removesuffix("s")):
        candidate = _ALIASES.get(candidate, candidate)

        if candidate in _KNOWN_CLUBS or candidate in _COMPETITIONS:
            return candidate

    return None


def _picked(text, options):
    """The single offered team that a short answer points to, or None."""

    reply = _PICK.sub("", text, count=1)
    words = {"manchester" if w == "man" else w for w in _words(reply)}

    if not words or len(words) > 4:
        return None

    hits = [team for team in options if words <= _words(team)]
    return hits[0] if len(hits) == 1 else None


class Conversation:
    """Remembers just enough about the last score question."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.forget()

    def forget(self):
        self.asked_at = None
        self.team = None
        self.options = []

    def _follow_up(self, text):
        """The team or competition a follow-up points to, or None."""

        picked = _picked(text, self.options)

        if picked:
            return picked

        for shape in _LAST_GAME:
            found = shape.fullmatch(text)

            if found and found.group("name") in ("their", "his"):
                return self.team

            if found:
                return _known_name(found.group("name"))

        if self.asked_at is None:
            return None

        found = _ABOUT.fullmatch(text)

        if found:
            return _known_name(found.group("name") or found.group("other"))

        return _known_name(_PICK.sub("", text, count=1))

    def reply(self, message, **source):
        """source (fetch, today, key) is only passed in by tests."""

        global _last

        if (
            self.asked_at is not None
            and self.clock() - self.asked_at > FOLLOW_UP_SECONDS
        ):
            self.forget()

        reply, team, options = None, None, []

        if parse(message):
            _last = (None, [])
            reply = answer(message, **source)
            team, options = _last
        else:
            name = self._follow_up(_clean(message))

            if name:
                reply, team, options = _lookup(
                    name,
                    source.get("fetch", fetch_matches),
                    source.get("today"),
                    source.get("key"),
                )

        if reply is not None:
            self.asked_at = self.clock()
            self.team = team
            self.options = options
            return reply

        # Another subject: stop treating short messages as football.
        # A question about a game or match keeps the team in mind.
        if {"game", "match"}.intersection(_words(message)):
            self.options = []
        else:
            self.forget()

        return None


def install(web_router):
    """Score questions are answered first; everything else is unchanged."""

    original = web_router.handle
    conversation = Conversation()

    def handle(message, *args, **kwargs):
        reply = conversation.reply(message)

        if reply is not None:
            return reply

        return original(message, *args, **kwargs)

    web_router.handle = handle
