"""
Web router for JARVIS (Session 5, stage 2).

Answers four kinds of request from free, keyless public services. The
answers are assembled by plain Python, so nothing here can be
hallucinated and every answer names its source:

  * weather            -> Open-Meteo
  * "look up <topic>"  -> Wikipedia
  * news headlines     -> BBC News RSS ("news about X" -> Google News RSS)
  * "search for <x>"   -> DuckDuckGo, then Yahoo (optional: needs  pip install ddgs)

Design rules:

  1. Only the words you typed (a city, a topic, a search query) ever
     leave the machine. Memories and notes are never sent anywhere.
  2. Network access is limited to a fixed list of hosts over https. A
     redirect to any other host is refused.
  3. Responses are size-limited, and XML containing a DOCTYPE or ENTITY
     declaration is refused before parsing.
  4. Web text is treated as data. It is cleaned, length-capped and
     displayed; it is never executed and never treated as instructions.
  5. Anything the router does not recognise returns None, so the normal
     pipeline handles the message exactly as before. If a request IS
     recognised but the service fails, JARVIS says so plainly instead of
     guessing.
"""

import json
import unicodedata
from datetime import datetime, timedelta, timezone

from brain.language_fixes import canonical_news
from brain.news_followup import NewsContext, handle_follow_up
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree


ALLOWED_HOSTS = {
    "geocoding-api.open-meteo.com",
    "api.open-meteo.com",
    "en.wikipedia.org",
    "feeds.bbci.co.uk",
    "news.google.com",
}

USER_AGENT = (
    "JARVIS-local-assistant/1.0 "
    "(personal, non-commercial project)"
)

MAX_RESPONSE_BYTES = 1_000_000
REQUEST_TIMEOUT_SECONDS = 10
MAX_QUERY_LENGTH = 200

BBC_WORLD_FEED = "https://feeds.bbci.co.uk/news/world/rss.xml"

# WMO weather interpretation codes used by Open-Meteo.
WEATHER_CODES = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "freezing fog",
    51: "light drizzle",
    53: "drizzle",
    55: "heavy drizzle",
    56: "light freezing drizzle",
    57: "freezing drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    66: "light freezing rain",
    67: "freezing rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    77: "snow grains",
    80: "light rain showers",
    81: "rain showers",
    82: "violent rain showers",
    85: "light snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with slight hail",
    99: "thunderstorm with heavy hail",
}


# =============================================================
# NETWORK (allowlisted, size-limited)
# =============================================================

def check_url(url):

    parts = urllib.parse.urlsplit(url)

    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"URL not allowed: {url}")


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):

    def redirect_request(self, req, fp, code, msg, headers, newurl):

        check_url(newurl)

        return super().redirect_request(
            req, fp, code, msg, headers, newurl
        )


def default_fetcher(url):

    check_url(url)

    opener = urllib.request.build_opener(_AllowlistRedirectHandler)

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, text/xml, */*",
        }
    )

    with opener.open(
        request, timeout=REQUEST_TIMEOUT_SECONDS
    ) as response:

        data = response.read(MAX_RESPONSE_BYTES + 1)

    if len(data) > MAX_RESPONSE_BYTES:
        raise ValueError("response too large")

    return data


from brain import search_services

default_search = search_services.Search()


# =============================================================
# TEXT HELPERS
# =============================================================

def clean_text(value, limit):

    if not isinstance(value, str):
        return ""

    value = re.sub(r"[\x00-\x1f\x7f]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()

    if len(value) > limit:
        value = value[: limit - 3].rstrip() + "..."

    return value


def shorten(text, max_chars=450, max_sentences=3):

    text = clean_text(text, 5000)

    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text)

    result = ""

    for sentence in sentences[:max_sentences]:

        if len(result) + len(sentence) + 1 > max_chars and result:
            break

        result = f"{result} {sentence}".strip()

    return clean_text(result, max_chars)


def number(value):

    if value is None:
        return "n/a"

    return f"{value:g}"


class WebRouter:

    _SOURCE_ERROR = (
        "I ran into a problem with {service}, Sir. "
        "Please try again in a moment."
    )

    _OFFLINE = (
        "I couldn't reach {service}, Sir. "
        "Are we connected to the internet?"
    )

    _WEATHER_HERE = re.compile(
        r"(?:(?:what(?:'s|s| is)|how(?:'s|s| is)) (?:the )?)?"
        r"(?:weather|forecast)(?: forecast)?(?: like)?"
        r"(?: today| tomorrow| now| right now)?",
        re.IGNORECASE
    )

    _WEATHER_IN = re.compile(
        r"(?:(?:what(?:'s|s| is)|how(?:'s|s| is)) (?:the )?)?"
        r"(?:weather|forecast)(?: forecast)?(?: like)? "
        r"(?:in|for|at) (.+?)"
        r"(?: today| tomorrow| now| right now)?",
        re.IGNORECASE
    )

    _NEWS = re.compile(
        r"(?:(?:what(?:'s| is) (?:in )?the|tell me the|give me the|"
        r"show me the|read me the) )?"
        r"(?:latest |top |today's )?(?:news|headlines)(?: today)?",
        re.IGNORECASE
    )

    _NEWS_ABOUT = re.compile(
        r"(?:what(?:'s| is) )?(?:the )?(?:latest )?news "
        r"(?:about|on|for) (.+)",
        re.IGNORECASE
    )

    _WIKIPEDIA = re.compile(
        r"(?:look ?up|wiki(?:pedia)?|search wikipedia for|"
        r"what does wikipedia say about)\s+(.+?)"
        r"(?:\s+on wikipedia)?",
        re.IGNORECASE
    )

    _SEARCH = re.compile(
        r"(?:(?:can|cn|could) (?:u|you)\s+)?(?:please\s+)?"
        r"(?:search(?: the web| the internet| online)? for|"
        r"we[bd] ?search(?: for)?|"
        r"(?:do|run) (?:a )?we[bd] ?search(?: for| on| about)?|"
        r"google(?!\s+(?:news|is|was|has|did|does|drive|docs|maps|"
        r"calendar|chrome|sheets|slides|translate)\b)(?: for)?)\s+(.+)",
        re.IGNORECASE
    )

    # =========================================================
    # SETUP
    # =========================================================

    def __init__(
        self,
        config_path="config/web.json",
        fetcher=None,
        search=None,
        clock=None
    ):

        self._fetch = fetcher or default_fetcher
        self._search = search or default_search
        self._clock = clock or self._utc_now
        self._pending = None
        self.always_ask = False
        self._news_context = NewsContext()

        self.enabled = True
        self.default_city = "Berlin"
        self.config_warnings = []

        self._service = "the web service"

        self._load_config(config_path)

    def _load_config(self, config_path):

        if not config_path or not os.path.exists(config_path):
            return

        try:

            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)

        except (OSError, ValueError) as error:

            self.config_warnings.append(
                f"Could not read {config_path}: {error}"
            )
            return

        if not isinstance(config, dict):

            self.config_warnings.append(
                f"{config_path} must contain a JSON object."
            )
            return

        city = config.get("default_city")

        if isinstance(city, str) and city.strip():
            self.default_city = city.strip()
        elif "default_city" in config:
            self.config_warnings.append("Ignored invalid default_city.")

        if config.get("enabled") is False:
            self.enabled = False

        if config.get("always_ask") is True:
            self.always_ask = True

    # =========================================================
    # ENTRY POINT
    #
    # Returns a response string if the message was a web request, or
    # None so the normal assistant pipeline handles it.
    # =========================================================

    def handle(self, text):

        if not self.enabled or not isinstance(text, str):
            return None

        cleaned = self._clean(text)

        if not cleaned:
            return None

        topic = self._news_context.take(self._clock())
        follow_up = handle_follow_up(self, cleaned, topic)

        if follow_up is not None:
            return follow_up

        # "give me football news" -> "news about football"
        cleaned = canonical_news(cleaned)

        matchers = (
            self._match_choice,
            self._match_wikipedia,
            self._match_search,
            self._match_weather,
            self._match_time,
            self._match_news,
        )

        try:

            for matcher in matchers:

                response = matcher(cleaned)

                if response is not None:

                    if matcher == self._match_news:
                        about = self._NEWS_ABOUT.fullmatch(cleaned)
                        self._news_context.remember(
                            about.group(1) if about else "",
                            self._clock()
                        )

                    return response

        except (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
            OSError
        ):

            return self._OFFLINE.format(service=self._service)

        except Exception:

            return self._SOURCE_ERROR.format(service=self._service)

        return None

    def _clean(self, text):

        text = text.strip().replace("\u2019", "'")

        text = re.sub(r"[?!.,;:\s]+$", "", text)

        text = re.sub(
            r"^jarvis[\s,:]+", "", text, flags=re.IGNORECASE
        )

        text = re.sub(
            r"^(?:please\s+|could you\s+|can you\s+|"
            r"would you\s+|will you\s+)+",
            "",
            text,
            flags=re.IGNORECASE
        )

        text = re.sub(
            r"\s+please$", "", text, flags=re.IGNORECASE
        )

        return re.sub(r"\s+", " ", text).strip()

    def _get_json(self, url):

        return json.loads(self._fetch(url).decode("utf-8"))

    @staticmethod
    def _valid_query(query):

        return bool(query) and len(query) <= MAX_QUERY_LENGTH

    # =========================================================
    # WEATHER (Open-Meteo)
    # =========================================================

    def _match_weather(self, text):

        match = self._WEATHER_IN.fullmatch(text)

        if match:

            city = match.group(1).strip()

            if not self._valid_query(city):
                return None

            return self._weather(city)

        if self._WEATHER_HERE.fullmatch(text):
            return self._weather(self.default_city)

        return None

    def _weather(self, city):

        place, reply = self._pick_place(city, "weather")

        if place is None:
            return reply

        return self._weather_for_place(place)

    # =========================================================
    # PLACE LOOKUP WITH "WHICH ONE?" QUESTIONS
    #
    # One match (or one overwhelmingly larger place, or your default
    # city) is used directly. Otherwise JARVIS lists the options and
    # waits for a number or a region. Any other reply cancels the
    # question, and the question also expires after two minutes.
    # =========================================================

    _CHOICE_FILLER = {
        "the", "one", "please", "option", "number", "no", "i", "mean",
        "choose", "pick", "select", "it", "is", "in", "go", "with",
        "city", "town", "place",
    }

    _ORDINALS = {
        "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3,
        "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5,
    }

    _TIME_IN = re.compile(
        r"(?:is it )?(?:(?:what(?:'s|s| is)?|tell me|give me) )?"
        r"(?:the )?(?:current |local )?time(?: is it)?"
        r"(?: right now| now)? (?:in|at|for) (.+?)(?: right now| now)?",
        re.IGNORECASE
    )

    def _utc_now(self):

        return datetime.now(timezone.utc)

    @staticmethod
    def _norm(value):

        if not isinstance(value, str):
            return ""

        value = unicodedata.normalize("NFKD", value)
        value = "".join(c for c in value if not unicodedata.combining(c))

        return " ".join(re.sub(r"[^a-z0-9]+", " ", value.lower()).split())

    def _words(self, value):

        return set(self._norm(value).split())

    def _place_words(self, place):

        words = set()

        for key in ("name", "admin1", "country", "country_code"):
            words |= self._words(place.get(key))

        return words

    def _label(self, place):

        parts = []

        for key in ("name", "admin1", "country"):

            part = clean_text(place.get(key), 60)

            if part and (not parts or part.lower() != parts[-1].lower()):
                parts.append(part)

        return ", ".join(parts)

    def _pick_place(self, query, kind):

        self._service = "Open-Meteo"
        self._pending = None

        name_part, _, hint = query.partition(",")
        name_part = name_part.strip()
        hint = hint.strip()
        hint_words = self._words(hint)

        not_found = f"I couldn't find a place called \"{query}\", Sir."

        if not name_part:
            return None, not_found

        geocode_url = (
            "https://geocoding-api.open-meteo.com/v1/search?"
            + urllib.parse.urlencode(
                {
                    "name": name_part,
                    "count": 10,
                    "language": "en",
                    "format": "json",
                }
            )
        )

        places = self._get_json(geocode_url).get("results") or []

        if not places:
            return None, not_found

        seen = set()
        unique = []

        for place in places:

            key = (
                self._norm(place.get("name")),
                self._norm(place.get("country")),
                self._norm(place.get("admin1")),
            )

            if key in seen:
                continue

            seen.add(key)
            unique.append(place)

        if hint_words:

            unique = [
                p for p in unique
                if hint_words <= self._place_words(p)
            ]

            if not unique:
                shown = (
                    clean_text(places[0].get("name"), 60) or name_part
                )
                return None, (
                    f"I couldn't find {shown} "
                    f"in {clean_text(hint, 60)}, Sir."
                )

        wanted = self._norm(name_part)

        exact = [
            p for p in unique if self._norm(p.get("name")) == wanted
        ]

        candidates = exact or unique[:1]

        if len(candidates) == 1:
            return candidates[0], None

        if (
            not hint_words
            and wanted == self._norm(self.default_city)
        ):
            return candidates[0], None

        if not self.always_ask:

            populations = [
                p.get("population") or 0 for p in candidates
            ]

            if (
                populations[0] > 0
                and populations[0] >= 5 * populations[1]
            ):
                return candidates[0], None

        options = candidates[:5]

        self._pending = {
            "kind": kind,
            "options": options,
            "expires": self._clock() + timedelta(seconds=120),
        }

        shown = clean_text(candidates[0].get("name"), 60) or name_part

        lines = [
            f"I found more than one {shown}, Sir. "
            "Which one do you mean?"
        ]

        for number_, place in enumerate(options, 1):
            lines.append(f"{number_}. {self._label(place)}")

        lines.append("Reply with the number or the region.")

        return None, "\n".join(lines)

    def _choose(self, text, options):

        words = [
            w for w in self._norm(text).split()
            if w not in self._CHOICE_FILLER
        ]

        if not words:
            return None

        if len(words) == 1:

            word = words[0]

            index = None

            if word.isdigit():
                index = int(word)
            elif word in self._ORDINALS:
                index = self._ORDINALS[word]

            if index is not None:
                return index - 1 if 1 <= index <= len(options) else None

        matches = [
            i for i, place in enumerate(options)
            if set(words) <= self._place_words(place)
        ]

        return matches[0] if len(matches) == 1 else None

    def _match_choice(self, text):

        pending = self._pending

        if not pending:
            return None

        # One chance only: any reply, matching or not, ends the question.
        self._pending = None

        if self._clock() > pending["expires"]:
            return None

        index = self._choose(text, pending["options"])

        if index is None:
            return None

        place = pending["options"][index]

        if pending["kind"] == "time":
            return self._time_for_place(place)

        return self._weather_for_place(place)

    # =========================================================
    # TIME IN ANOTHER PLACE
    #
    # Computed from the UTC offset the weather service reports for
    # that place, so no time-zone database is needed on this PC.
    # =========================================================

    def _match_time(self, text):

        match = self._TIME_IN.fullmatch(text)

        if not match:
            return None

        place_text = match.group(1).strip()

        if not self._valid_query(place_text):
            return None

        place, reply = self._pick_place(place_text, "time")

        if place is None:
            return reply

        return self._time_for_place(place)

    def _time_for_place(self, place):

        self._service = "Open-Meteo"

        url = (
            "https://api.open-meteo.com/v1/forecast?"
            + urllib.parse.urlencode(
                {
                    "latitude": place["latitude"],
                    "longitude": place["longitude"],
                    "current": "temperature_2m",
                    "timezone": "auto",
                    "forecast_days": 1,
                }
            )
        )

        offset = self._get_json(url).get("utc_offset_seconds")

        label = self._label(place)

        if isinstance(offset, bool) or not isinstance(offset, (int, float)):
            return f"I couldn't work out the time zone for {label}, Sir."

        local = self._clock() + timedelta(seconds=offset)

        sign = "+" if offset >= 0 else "-"
        hours, minutes = divmod(abs(int(offset)) // 60, 60)

        return (
            f"The time in {label} is {local:%H:%M} "
            f"(UTC{sign}{hours:02d}:{minutes:02d}), Sir.\n"
            "Source: Open-Meteo time zone data"
        )

    # =========================================================
    # WEATHER RENDERING
    # =========================================================

    def _weather_for_place(self, place):

        self._service = "Open-Meteo"

        city = clean_text(place.get("name"), 60) or "that place"


        forecast_url = (
            "https://api.open-meteo.com/v1/forecast?"
            + urllib.parse.urlencode(
                {
                    "latitude": place["latitude"],
                    "longitude": place["longitude"],
                    "current": (
                        "temperature_2m,apparent_temperature,"
                        "weather_code,wind_speed_10m"
                    ),
                    "daily": (
                        "weather_code,temperature_2m_max,"
                        "temperature_2m_min,"
                        "precipitation_probability_max"
                    ),
                    "timezone": "auto",
                    "forecast_days": 2,
                }
            )
        )

        data = self._get_json(forecast_url)

        current = data["current"]
        daily = data["daily"]

        label = self._label(place) or city

        def condition(code):
            return WEATHER_CODES.get(code, "unsettled conditions")

        def day_line(index, title):

            chance = daily["precipitation_probability_max"][index]

            chance_text = (
                f", {number(chance)}% chance of precipitation"
                if chance is not None else ""
            )

            return (
                f"- {title}: {condition(daily['weather_code'][index])}, "
                f"high {number(daily['temperature_2m_max'][index])}\u00b0C, "
                f"low {number(daily['temperature_2m_min'][index])}\u00b0C"
                f"{chance_text}"
            )

        lines = [
            f"Weather in {label}, Sir:",
            f"- Now: {condition(current['weather_code'])}, "
            f"{number(current['temperature_2m'])}\u00b0C "
            f"(feels like {number(current['apparent_temperature'])}\u00b0C), "
            f"wind {number(current['wind_speed_10m'])} km/h",
            day_line(0, "Today"),
            day_line(1, "Tomorrow"),
            "Source: Open-Meteo",
        ]

        return "\n".join(lines)

    # =========================================================
    # WIKIPEDIA
    # =========================================================

    def _match_wikipedia(self, text):

        match = self._WIKIPEDIA.fullmatch(text)

        if not match:
            return None

        topic = match.group(1).strip()

        if not self._valid_query(topic):
            return None

        return self._wikipedia(topic)

    def _wikipedia(self, topic):

        self._service = "Wikipedia"

        search_url = (
            "https://en.wikipedia.org/w/rest.php/v1/search/page?"
            + urllib.parse.urlencode({"q": topic, "limit": 1})
        )

        pages = self._get_json(search_url).get("pages") or []

        if not pages:
            return (
                f"I couldn't find a Wikipedia article for "
                f"\"{topic}\", Sir."
            )

        key = pages[0]["key"]

        summary = self._get_json(
            "https://en.wikipedia.org/api/rest_v1/page/summary/"
            + urllib.parse.quote(key, safe="")
        )

        title = clean_text(summary.get("title"), 100) or topic

        page_url = (
            summary.get("content_urls", {})
            .get("desktop", {})
            .get("page")
            or "https://en.wikipedia.org/wiki/"
            + urllib.parse.quote(key, safe="")
        )

        if summary.get("type") == "disambiguation":

            return (
                f"\"{title}\" could mean several things, Sir. "
                f"Please be more specific.\n"
                f"Source: Wikipedia ({page_url})"
            )

        extract = shorten(summary.get("extract"))

        if not extract:
            return (
                f"Wikipedia has a page called \"{title}\", Sir, "
                f"but no summary.\nSource: Wikipedia ({page_url})"
            )

        return f"{title}: {extract}\nSource: Wikipedia ({page_url})"

    # =========================================================
    # NEWS (RSS)
    # =========================================================

    def _match_news(self, text):

        match = self._NEWS_ABOUT.fullmatch(text)

        if match:

            topic = match.group(1).strip()

            if not self._valid_query(topic):
                return None

            return self._news(topic)

        if self._NEWS.fullmatch(text):
            return self._news(None)

        return None

    @staticmethod
    def _news_query(topic):

        # Returns (query, label, hl, gl, ceid).
        #
        # Football/soccer covers the whole world: one query naming the
        # main leagues and competitions, with the American game excluded.
        # Google News ranks by query, not country, so the regional
        # editions would only narrow the results.
        #
        # "american football" and "nfl" use the US edition instead.

        if re.search(r"\bamerican football\b|\bnfl\b|\bncaa\b",
                     topic, re.IGNORECASE):
            return (topic, "US", "en", "US", "US:en")

        if re.search(r"\bfootball\b|\bsoccer\b", topic, re.IGNORECASE):
            query = (
                '(soccer OR football) AND '
                '("Premier League" OR "La Liga" OR "Serie A" OR '
                '"Bundesliga" OR "Ligue 1" OR "Champions League" OR '
                '"Europa League" OR "World Cup" OR "Copa Libertadores" OR '
                'FIFA OR UEFA) '
                '-"American football" -NFL -NCAA'
            )
            return (query, "worldwide soccer", "en", "US", "US:en")

        return (topic, "US", "en", "US", "US:en")

    def _news(self, topic):

        if topic:

            self._service = "Google News"

            query, label, hl, gl, ceid = self._news_query(topic)

            url = (
                "https://news.google.com/rss/search?"
                + urllib.parse.urlencode(
                    {
                        "q": query,
                        "hl": hl,
                        "gl": gl,
                        "ceid": ceid,
                    }
                )
            )

            heading = f"Headlines about \"{clean_text(topic, 60)}\""
            source = f"Google News ({label})"

        else:

            self._service = "BBC News"

            url = BBC_WORLD_FEED
            heading = "Top headlines"
            source = "BBC News"

        titles = self._parse_rss_titles(self._fetch(url), limit=5)

        if not titles:
            return "I couldn't find any headlines right now, Sir."

        lines = [f"{heading}, Sir:"]
        lines += [f"- {title}" for title in titles]
        lines.append(f"Source: {source}")

        return "\n".join(lines)

    @staticmethod
    def _parse_rss_titles(data, limit):

        # ElementTree does not defend against entity-expansion attacks,
        # so refuse any document that declares a DOCTYPE or ENTITY.
        if re.search(rb"<!(?:DOCTYPE|ENTITY)", data, re.IGNORECASE):
            raise ValueError("unsafe XML")

        root = ElementTree.fromstring(data)

        titles = []

        for item in root.iter("item"):

            title = clean_text(item.findtext("title"), 160)

            if title:
                titles.append(title)

            if len(titles) >= limit:
                break

        return titles

    # =========================================================
    # GENERAL WEB SEARCH (DuckDuckGo then Yahoo, optional)
    # =========================================================

    def _match_search(self, text):

        match = self._SEARCH.fullmatch(text)

        if not match:
            return None

        query = match.group(1).strip()

        if not self._valid_query(query):
            return None

        return self._web_search(query)

    def _web_search(self, query, timelimit=None):

        self._service = "DuckDuckGo"

        try:

            extra = {"timelimit": timelimit} if timelimit else {}
            results = self._search(query, 5, **extra)

        except ImportError:

            return (
                "Web search needs one small extra package, Sir. "
                "Please run:  pip install ddgs"
            )

        except search_services.SearchRefused:

            return (
                "Neither DuckDuckGo nor Yahoo returned results "
                f"for \"{clean_text(query, 80)}\", Sir. They may be "
                "refusing automated searches."
            )

        source = getattr(results, "source", "DuckDuckGo")
        results = [r for r in (results or []) if isinstance(r, dict)][:3]

        if not results:
            return f"I found nothing for \"{clean_text(query, 80)}\", Sir."

        lines = [f"Top results for \"{clean_text(query, 80)}\", Sir:"]

        for index, result in enumerate(results, start=1):

            title = clean_text(result.get("title"), 100) or "(untitled)"
            body = clean_text(result.get("body"), 180)
            href = str(result.get("href") or "").strip()

            lines.append(f"{index}. {title}")

            if body:
                lines.append(f"   {body}")

            if href.lower().startswith(("http://", "https://")):
                lines.append(f"   {clean_text(href, 200)}")

        lines.append(f"Source: {source}")

        return "\n".join(lines)