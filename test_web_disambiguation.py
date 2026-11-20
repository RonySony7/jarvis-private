"""
Tests for place disambiguation and time-in-another-place in
brain/web_router.py.

No network is used: a fake fetcher returns canned responses.

Run from the project root:
    python .\\test_web_disambiguation.py
"""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from brain.web_router import WebRouter


def place(name, admin1, country, code, lat, population=None):
    p = {
        "name": name, "admin1": admin1, "country": country,
        "country_code": code, "latitude": lat, "longitude": 1.0,
    }
    if population is not None:
        p["population"] = population
    return p


KOCHI_KERALA = place("Kochi", "Kerala", "India", "IN", 9.93, 600000)
KOCHI_JAPAN = place("Kochi", "K\u014dchi", "Japan", "JP", 33.55, 330000)
BERLIN_DE = place("Berlin", "Berlin", "Germany", "DE", 52.52, 3400000)
BERLIN_NH = place("Berlin", "New Hampshire", "United States", "US", 44.4, 10000)
PARIS_FR = place("Paris", "\u00cele-de-France", "France", "FR", 48.85, 2100000)
PARIS_TX = place("Paris", "Texas", "United States", "US", 33.66, 25000)
SPRINGFIELD_A = place("Springfield", "Illinois", "United States", "US", 39.8)
SPRINGFIELD_B = place("Springfield", "Missouri", "United States", "US", 37.2)

GEOCODE = {
    "kochi": [KOCHI_KERALA, KOCHI_JAPAN],
    "berlin": [BERLIN_DE, BERLIN_NH],
    "paris": [PARIS_FR, PARIS_TX],
    "springfield": [SPRINGFIELD_A, SPRINGFIELD_B],
    "tokyo": [place("Tokyo", "Tokyo", "Japan", "JP", 35.68, 9000000)],
}

OFFSETS = {9.93: 19800, 33.55: 32400, 52.52: 3600, 48.85: 3600, 35.68: 32400}

FORECAST = {
    "current": {
        "temperature_2m": 7.2, "apparent_temperature": 4.9,
        "weather_code": 61, "wind_speed_10m": 14.0,
    },
    "daily": {
        "weather_code": [61, 3],
        "temperature_2m_max": [9.0, 11.5],
        "temperature_2m_min": [4.0, 6.0],
        "precipitation_probability_max": [60, None],
    },
}


class DisambiguationTests(unittest.TestCase):

    def setUp(self):

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        self.now = datetime(2026, 11, 15, 8, 30, tzinfo=timezone.utc)
        self.requested = []
        self.router = self.make_router()

    def fake_fetch(self, url):

        self.requested.append(url)

        if "geocoding-api" in url:

            name = url.split("name=")[1].split("&")[0].lower()
            name = name.replace("+", " ").replace("%20", " ")
            results = GEOCODE.get(name)
            return json.dumps(
                {"results": results} if results else {}
            ).encode()

        lat = float(url.split("latitude=")[1].split("&")[0])

        if "daily=" in url:
            return json.dumps(FORECAST).encode()

        return json.dumps(
            {"utc_offset_seconds": OFFSETS[lat]}
        ).encode()

    def make_router(self, config=None):

        path = os.path.join(self.tmp.name, "web.json")

        if config is not None:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(config, f)

        return WebRouter(
            config_path=path,
            fetcher=self.fake_fetch,
            search=lambda q, n: [],
            clock=lambda: self.now,
        )

    def forecast_latitudes(self):

        return [
            float(u.split("latitude=")[1].split("&")[0])
            for u in self.requested if "daily=" in u
        ]

    # ---------- asking ----------

    def test_ambiguous_place_asks_which_one(self):

        reply = self.router.handle("what is the weather in kochi")

        self.assertIn("more than one Kochi", reply)
        self.assertIn("1. Kochi, Kerala, India", reply)
        self.assertIn("2. Kochi, K\u014dchi, Japan", reply)
        self.assertEqual(self.forecast_latitudes(), [])

    def test_no_guess_without_population_data(self):

        reply = self.router.handle("weather in springfield")
        self.assertIn("more than one Springfield", reply)

    # ---------- answering the question ----------

    def test_pick_by_number(self):

        self.router.handle("weather in kochi")
        reply = self.router.handle("1")

        self.assertIn("Weather in Kochi, Kerala, India", reply)
        self.assertEqual(self.forecast_latitudes(), [9.93])

    def test_pick_by_region_word(self):

        for answer, lat in (("kerala", 9.93), ("Japan", 33.55),
                            ("the second one", 33.55), ("2", 33.55),
                            ("first", 9.93), ("option 1", 9.93)):

            self.requested.clear()
            self.router.handle("weather in kochi")
            reply = self.router.handle(answer)

            self.assertIn("Weather in Kochi", reply, answer)
            self.assertEqual(self.forecast_latitudes(), [lat], answer)

    def test_unrelated_reply_cancels(self):

        self.router.handle("weather in kochi")

        self.assertIsNone(self.router.handle("hello there"))
        self.assertIsNone(self.router.handle("1"))

    def test_out_of_range_number_cancels(self):

        self.router.handle("weather in kochi")
        self.assertIsNone(self.router.handle("7"))
        self.assertIsNone(self.router.handle("1"))

    def test_ambiguous_answer_cancels(self):

        self.router.handle("weather in kochi")
        self.assertIsNone(self.router.handle("kochi"))

    def test_question_expires(self):

        self.router.handle("weather in kochi")
        self.now += timedelta(seconds=121)

        self.assertIsNone(self.router.handle("1"))

    def test_answer_is_used_once(self):

        self.router.handle("weather in kochi")
        self.router.handle("1")

        self.assertIsNone(self.router.handle("1"))

    # ---------- no question needed ----------

    def test_region_in_the_question_skips_asking(self):

        reply = self.router.handle("weather in kochi, kerala")

        self.assertIn("Weather in Kochi, Kerala, India", reply)
        self.assertEqual(self.forecast_latitudes(), [9.93])

    def test_unknown_region_is_reported(self):

        reply = self.router.handle("weather in kochi, narnia")
        self.assertIn("couldn't find Kochi in narnia", reply)

    def test_default_city_is_never_questioned(self):

        reply = self.router.handle("weather in berlin")
        self.assertIn("Weather in Berlin, Germany", reply)

    def test_dominant_city_is_not_questioned(self):

        reply = self.router.handle("weather in paris")
        self.assertIn("Weather in Paris,", reply)

    def test_always_ask_setting(self):

        router = self.make_router({"always_ask": True})

        self.assertIn("more than one Paris",
                      router.handle("weather in paris"))
        self.assertIn("Weather in Berlin, Germany",
                      router.handle("weather in berlin"))

    def test_single_result(self):

        self.assertIn("Weather in Tokyo, Japan",
                      self.router.handle("weather in tokyo"))

    def test_unknown_place(self):

        self.assertEqual(
            self.router.handle("weather in atlantis"),
            "I couldn't find a place called \"atlantis\", Sir."
        )

    # ---------- time in another place ----------

    def test_time_in_place(self):

        reply = self.router.handle("what time is it in tokyo")

        self.assertIn("The time in Tokyo, Japan is 17:30", reply)
        self.assertIn("UTC+09:00", reply)

    def test_time_phrase_variants(self):

        for text in ("what is the time in tokyo", "time in tokyo",
                     "what's the time in tokyo", "is it the time in tokyo?",
                     "current time in tokyo", "whats the time in Tokyo",
                     "what time is it in tokyo right now"):

            self.assertIn("17:30", self.router.handle(text) or "", text)

    def test_time_with_region(self):

        reply = self.router.handle("what time is it in kochi, kerala")

        self.assertIn("14:00", reply)
        self.assertIn("UTC+05:30", reply)

    def test_time_asks_then_answers(self):

        reply = self.router.handle("what time is it in kochi")
        self.assertIn("more than one Kochi", reply)

        reply = self.router.handle("2")
        self.assertIn("Kochi, K\u014dchi, Japan is 17:30", reply)

    def test_time_in_default_city(self):

        self.assertIn("09:30", self.router.handle("time in berlin"))

    def test_time_unknown_place(self):

        self.assertIn("couldn't find a place",
                      self.router.handle("what time is it in atlantis"))

    def test_local_time_is_left_to_the_command_router(self):

        for text in ("what time is it", "what is the time",
                     "i have time in the morning", "time flies"):
            self.assertIsNone(self.router.handle(text), text)

    def test_missing_offset_is_reported(self):

        router = WebRouter(
            config_path=None,
            fetcher=lambda url: (
                json.dumps({"results": GEOCODE["tokyo"]}).encode()
                if "geocoding" in url else b"{}"
            ),
            search=lambda q, n: [],
            clock=lambda: self.now,
        )

        self.assertIn("couldn't work out the time zone",
                      router.handle("time in tokyo"))


if __name__ == "__main__":
    unittest.main()