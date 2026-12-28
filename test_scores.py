import unittest
from datetime import date

from brain import scores
from brain.ollama_brain import OllamaBrain
from brain import demo_mode

TODAY = date(2026, 12, 28)


def team(name, short, tla):
    return {"name": name, "shortName": short, "tla": tla}


ARSENAL = team("Arsenal FC", "Arsenal", "ARS")
CHELSEA = team("Chelsea FC", "Chelsea", "CHE")
CITY = team("Manchester City FC", "Man City", "MCI")
UNITED = team("Manchester United FC", "Man United", "MUN")


def match(home, away, goals, day="2026-12-27", status="FINISHED"):
    return {
        "utcDate": f"{day}T12:00:00Z",
        "status": status,
        "competition": {"name": "Premier League", "code": "PL"},
        "homeTeam": home,
        "awayTeam": away,
        "score": {"fullTime": {"home": goals[0], "away": goals[1]}},
    }


MATCHES = [match(ARSENAL, CHELSEA, (2, 1)), match(CITY, UNITED, (0, 0))]


def ask(message, matches=MATCHES):
    return scores.answer(
        message, fetch=lambda *a: matches, today=TODAY, key="test"
    )


class ScoreTests(unittest.TestCase):

    def test_score_questions_are_recognised(self):
        for message in (
            "arsenal score",
            "what is the arsenal score?",
            "can you tell me the arsenal match score",
            "score of the arsenal game",
            "arsenal match result",
        ):
            with self.subTest(message=message):
                self.assertIn("Arsenal 2-1 Chelsea", ask(message))

    def test_other_messages_are_left_alone(self):
        for message in (
            "credit score",
            "what is my test score",
            "search the web for arsenal score",
            "net promoter score",
            "football news",
            "election results",
        ):
            with self.subTest(message=message):
                self.assertIsNone(ask(message))

    def test_more_than_one_team_asks_which(self):
        self.assertIn("Which one do you mean", ask("manchester score"))

    def test_competition_lists_the_latest_day(self):
        reply = ask("premier league scores")
        self.assertIn("latest were on 27 Dec", reply)
        self.assertIn("Man City 0-0 Man United", reply)

    def test_no_match_means_no_score(self):
        reply = ask("liverpool score")
        self.assertIn("found no Liverpool score", reply)

    def test_a_match_not_started_shows_no_score(self):
        later = [match(ARSENAL, CHELSEA, (None, None), status="TIMED")]
        self.assertIn("found no Arsenal score", ask("arsenal score", later))

    def test_unreachable_service_is_reported(self):
        def fail(*a):
            raise OSError("offline")
        reply = scores.answer(
            "arsenal score", fetch=fail, today=TODAY, key="test"
        )
        self.assertEqual(reply, "I couldn't reach the score service, Sir.")

    def test_the_brain_answers_from_the_lookup(self):
        brain = OllamaBrain(demo=demo_mode.create_demo_environment())
        original = scores.answer
        scores.answer = lambda message: original(
            message, fetch=lambda *a: MATCHES, today=TODAY, key="test"
        )
        self.addCleanup(setattr, scores, "answer", original)
        scores.install(brain.web_router)
        self.assertIn("Arsenal 2-1 Chelsea", brain.ask("arsenal score"))


if __name__ == "__main__":
    unittest.main()
