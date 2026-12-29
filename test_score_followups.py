import unittest
from datetime import date

from brain import scores


def match(home, away, when="2026-12-27T12:00:00Z"):
    return {
        "utcDate": when,
        "status": "FINISHED",
        "competition": {"name": "Premier League", "code": "PL"},
        "homeTeam": {"name": home + " FC", "shortName": home},
        "awayTeam": {"name": away + " FC", "shortName": away},
        "score": {"fullTime": {"home": 2, "away": 0}},
    }


MATCHES = [
    match("Manchester United", "Nottingham"),
    match("Manchester City", "Everton"),
    match("Coventry", "Chelsea"),
]


class FollowUpTests(unittest.TestCase):

    def setUp(self):
        self.now = 0.0
        self.talk = scores.Conversation(clock=lambda: self.now)

    def say(self, message):
        return self.talk.reply(
            message,
            fetch=lambda *args: MATCHES,
            today=date(2026, 12, 29),
            key="test",
        )

    def test_short_answers_to_which_one(self):
        for short in ("united", "manchester united", "man united", "i meant united"):
            self.assertIn("Which one", self.say("manchester score"))
            self.assertIn("Manchester United 2-0 Nottingham", self.say(short))

    def test_what_about_another_team(self):
        self.say("premier league scores")
        self.assertIn("Coventry 2-0 Chelsea", self.say("what about chelsea"))
        self.assertIn("no Real Madrid score", self.say("what about real madrid"))

    def test_last_game(self):
        self.assertIn("no Real Madrid score", self.say("when was real madrids last game"))
        self.assertIn("Chelsea", self.say("what was chelsea's last match"))

    def test_their_last_game_survives_a_next_game_question(self):
        self.say("chelsea score")
        self.assertIsNone(self.say("when is their next game"))
        self.assertIn("Chelsea", self.say("when was their last game"))

    def test_no_context_means_no_guessing(self):
        for message in ("united", "what about chelsea", "when was their last game"):
            self.assertIsNone(self.say(message))

    def test_other_subjects_end_the_follow_up(self):
        self.say("manchester score")
        self.assertIsNone(self.say("give me a study tip"))
        self.assertIsNone(self.say("united"))

    def test_follow_up_expires(self):
        self.say("chelsea score")
        self.now = scores.FOLLOW_UP_SECONDS + 1
        self.assertIsNone(self.say("what about everton"))

    def test_non_football_is_left_alone(self):
        self.say("chelsea score")
        self.assertIsNone(self.say("what about my exam"))
        self.assertIsNone(self.say("when was my last game"))


if __name__ == "__main__":
    unittest.main()
