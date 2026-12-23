"""
Tests for brain/consent.py (the approval gate).

Run from the project root:
    python .\\test_consent.py
"""

import threading
import unittest
from datetime import datetime, timedelta

from brain.consent import (
    TOKEN_ALPHABET, TOKEN_LENGTH, ActionRisk, ApprovalExpired, ConsentGate,
    parse_reply,
)


class GateTests(unittest.TestCase):

    def setUp(self):

        self.now = datetime(2026, 12, 20, 12, 0, 0)
        self.events = []
        self.ran = []

        self.gate = ConsentGate(
            clock=lambda: self.now,
            expiry_seconds=300,
            log=lambda event, detail="": self.events.append((event, detail)),
        )

    def propose(self, name="purchase", **options):

        return self.gate.request_action(
            action_name=name,
            summary="Buy the item.",
            details="Total 49.90 EUR, secret-detail",
            risk=options.pop("risk", ActionRisk.HIGH_IMPACT),
            execute=lambda: self.ran.append(name) or name,
            **options,
        )

    # ---------- the original scenario ----------

    def test_routine_runs_and_high_impact_waits(self):

        outcome = self.propose("routine", risk=ActionRisk.ROUTINE)
        self.assertTrue(outcome.executed)
        self.assertEqual(self.ran, ["routine"])

        outcome = self.propose("purchase")
        self.assertFalse(outcome.executed)
        self.assertIsNotNone(outcome.proposal)
        self.assertEqual(self.ran, ["routine"])

        token = outcome.proposal.token

        with self.assertRaises(PermissionError):
            self.gate.approve(token, "yes")

        self.assertEqual(self.ran, ["routine"])
        self.assertIsNotNone(self.gate.pending)

        self.assertEqual(self.gate.approve(token, f"approve {token}"),
                         "purchase")
        self.assertEqual(self.ran, ["routine", "purchase"])
        self.assertIsNone(self.gate.pending)

    def test_user_requested_and_irreversible_need_approval(self):

        first = self.propose("ask_first", risk=ActionRisk.ROUTINE,
                             user_requested_confirmation=True)
        self.assertFalse(first.executed)
        self.assertTrue(self.gate.cancel(first.proposal.token))
        self.assertEqual(self.ran, [])

        second = self.propose("irreversible", risk=ActionRisk.ROUTINE,
                              irreversible=True)
        self.assertFalse(second.executed)
        self.assertEqual(self.ran, [])

    # ---------- the new behaviour ----------

    def test_a_second_request_does_not_crash_or_replace_the_first(self):

        first = self.propose("one")
        second = self.propose("two")

        self.assertFalse(second.executed)
        self.assertIsNone(second.proposal)
        self.assertEqual(second.waiting_on, first.proposal)
        self.assertEqual(self.gate.pending, first.proposal)

    def test_routine_actions_still_run_while_something_waits(self):

        self.propose("one")
        outcome = self.propose("routine", risk=ActionRisk.ROUTINE)

        self.assertTrue(outcome.executed)
        self.assertIsNotNone(self.gate.pending)

    def test_approvals_expire(self):

        outcome = self.propose("one")
        token = outcome.proposal.token

        self.now += timedelta(seconds=301)

        self.assertIsNone(self.gate.pending)

        with self.assertRaises(ApprovalExpired):
            self.gate.approve(token, f"approve {token}")

        self.assertEqual(self.ran, [])
        self.assertIn(("expired", "one"), self.events)

    def test_a_proposal_just_inside_the_limit_still_works(self):

        outcome = self.propose("one")
        token = outcome.proposal.token

        self.now += timedelta(seconds=299)

        self.gate.approve(token, f"approve {token}")
        self.assertEqual(self.ran, ["one"])

    def test_the_word_approve_is_not_case_sensitive_but_the_token_is(self):

        token = self.propose("one").proposal.token

        with self.assertRaises(PermissionError):
            self.gate.approve(token, f"approve {token.upper()}x")

        self.gate.approve(token, f"  Approve   {token}  ")
        self.assertEqual(self.ran, ["one"])

    def test_wrong_token_never_runs_anything(self):

        token = self.propose("one").proposal.token

        for attempt in ("approve zzzzz", "approve", "approve " + token + " x",
                        "ok", "yes please", ""):

            with self.assertRaises(PermissionError):
                self.gate.approve(token, attempt)

        with self.assertRaises(PermissionError):
            self.gate.approve("wrong", f"approve {token}")

        self.assertEqual(self.ran, [])
        self.assertIsNotNone(self.gate.pending)

    def test_an_approval_cannot_be_replayed(self):

        token = self.propose("one").proposal.token

        self.gate.approve(token, f"approve {token}")

        with self.assertRaises(RuntimeError):
            self.gate.approve(token, f"approve {token}")

        self.assertEqual(self.ran, ["one"])

    def test_a_failing_action_is_consumed_and_reported(self):

        def boom():
            raise ValueError("shop was unreachable")

        outcome = self.gate.request_action(
            action_name="buy", summary="s", details="d",
            risk=ActionRisk.HIGH_IMPACT, execute=boom,
        )
        token = outcome.proposal.token

        with self.assertRaises(ValueError):
            self.gate.approve(token, f"approve {token}")

        self.assertIsNone(self.gate.pending)
        self.assertIn(("failed", "buy"), self.events)

    def test_cancel_without_a_token_cancels_what_is_waiting(self):

        self.assertFalse(self.gate.cancel())

        outcome = self.propose("one")

        self.assertFalse(self.gate.cancel("wrong"))
        self.assertIsNotNone(self.gate.pending)

        self.assertTrue(self.gate.cancel())
        self.assertIsNone(self.gate.pending)
        self.assertEqual(self.ran, [])

        with self.assertRaises(RuntimeError):
            self.gate.approve(outcome.proposal.token,
                              f"approve {outcome.proposal.token}")

    def test_the_log_has_names_but_never_details(self):

        token = self.propose("purchase").proposal.token
        self.gate.approve(token, f"approve {token}")

        self.assertEqual(
            self.events,
            [("proposed", "purchase"), ("approved", "purchase"),
             ("done", "purchase")])

        for event, detail in self.events:
            self.assertNotIn("secret-detail", detail)
            self.assertNotIn("49.90", detail)

    def test_tokens_are_short_and_easy_to_type(self):

        seen = set()

        for _ in range(200):

            gate = ConsentGate()
            token = gate.request_action(
                action_name="a", summary="s", details="d",
                risk=ActionRisk.HIGH_IMPACT, execute=lambda: None,
            ).proposal.token

            self.assertEqual(len(token), TOKEN_LENGTH)
            self.assertTrue(set(token) <= set(TOKEN_ALPHABET))
            seen.add(token)

        self.assertGreater(len(seen), 150)

    def test_two_simultaneous_approvals_run_the_action_once(self):

        token = self.propose("one").proposal.token
        results = []

        def attempt():
            try:
                self.gate.approve(token, f"approve {token}")
                results.append("ok")
            except (RuntimeError, PermissionError):
                results.append("refused")

        threads = [threading.Thread(target=attempt) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]

        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(self.ran, ["one"])


class ParseReplyTests(unittest.TestCase):

    def test_only_the_exact_word_approves(self):

        self.assertEqual(parse_reply("approve ab3dk"), ("approve", "ab3dk"))
        self.assertEqual(parse_reply("  Approve  AB3DK "),
                         ("approve", "AB3DK"))

        for text in ("yes", "ok", "go ahead", "sure", "confirm", "approve",
                     "i approve this", "approve x y", "", None, 5):
            self.assertIsNone(parse_reply(text), text)

        # "approve it" is read as the token "it". The gate then refuses
        # it, because no real token looks like that.
        self.assertEqual(parse_reply("approve it"), ("approve", "it"))

    def test_cancel_words(self):

        for text in ("cancel", "Stop", "no", "never mind", "nevermind",
                     "cancel it", "don't"):
            self.assertEqual(parse_reply(text), ("cancel", None), text)

        for text in ("cancel my order tomorrow", "no thanks, but", "stopwatch"):
            self.assertIsNone(parse_reply(text), text)


if __name__ == "__main__":
    unittest.main()