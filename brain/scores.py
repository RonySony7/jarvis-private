"""
Football scores from football-data.org, decided and written by Python.

The API key is read from the FOOTBALL_DATA_KEY environment variable.
Only a date range is sent. No language model is used, and no score is
ever guessed. Free scores can be delayed, and every reply says so.
"""

import json
import os
import re
import unicodedata
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

API_URL = "https://api.football-data.org/v4/matches"
DAYS_BACK = 8
FOOTER = "Source: football-data.org (free scores can be delayed)"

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

_STARTED = {"IN_PLAY", "PAUSED", "FINISHED", "AWARDED", "SUSPENDED"}


def parse(message):
    """The team or competition asked about, or None."""

    text = " ".join(message.lower().split()).rstrip(" ?.!")
    text = _LEAD.sub("", text, count=1)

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


def answer(message, fetch=fetch_matches, today=None, key=None):
    """A reply for a football score question, or None for anything else."""

    name = parse(message)

    if not name:
        return None

    is_competition = name in _COMPETITIONS
    known = is_competition or name in _KNOWN_CLUBS
    key = key or os.environ.get("FOOTBALL_DATA_KEY")

    if not key:
        if not known:
            return None
        return "I have no football-data.org key, Sir, so I can't check that."

    today = today or date.today()

    try:
        matches = fetch(key, today - timedelta(days=DAYS_BACK), today)
    except urllib.error.HTTPError as error:
        if not known:
            return None
        return f"The score service refused the request, Sir (error {error.code})."
    except (OSError, ValueError, KeyError):
        if not known:
            return None
        return "I couldn't reach the score service, Sir."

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
            )

        latest = _day(played[0])
        heading = (
            "Today's scores, Sir:" if latest == today
            else f"No scores today, Sir. The latest were on {latest:%d %b}:"
        )
        lines = [_line(m) for m in reversed(played) if _day(m) == latest]

        return "\n".join([heading, *lines, FOOTER])

    found = {}

    for match in matches:
        for team in (match["homeTeam"], match["awayTeam"]):
            if team.get("name") and _is_team(name, team):
                found.setdefault(team["name"], []).append(match)

    if len(found) > 1:
        return f"Which one do you mean, Sir: {' or '.join(sorted(found))}?"

    played = [
        m for m in next(iter(found.values()), [])
        if m["status"] in _STARTED
    ]

    if played:
        return "\n".join(["Latest score, Sir:", _line(played[0]), FOOTER])

    if not (known or found):
        return None

    return (
        f"I found no {name.title()} score in the last {DAYS_BACK} days in "
        f"the competitions the free plan covers, Sir.\n{FOOTER}"
    )


def install(web_router):
    """Score questions are answered first; everything else is unchanged."""

    original = web_router.handle

    def handle(message, *args, **kwargs):
        reply = answer(message)

        if reply is not None:
            return reply

        return original(message, *args, **kwargs)

    web_router.handle = handle
