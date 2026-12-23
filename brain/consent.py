"""
Risk-based approval for JARVIS actions.

Routine actions run directly. Consequential actions (high impact,
irreversible, or anything the user asked to confirm) are only PROPOSED:
they wait until the user types the exact phrase  approve <token>.

Nothing in JARVIS needs this yet (no purchases, bookings, e-mails, deletes
or code execution exist). It is the safe foundation for the first such
feature. Rules that must hold when it is connected:

  * approve() is called only from the user's own typed input, never from
    model output, web text or file text;
  * the proposal's summary and details are built by Python from real data
    (amount, shop, file name), never written by the language model;
  * an approval runs the action that was proposed, nothing else: the
    action is frozen as a closure when the proposal is made.
"""

from __future__ import annotations

import re
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable


class ActionRisk(Enum):
    ROUTINE = "routine"
    REVERSIBLE = "reversible"
    HIGH_IMPACT = "high_impact"


class ApprovalExpired(PermissionError):
    """The waiting action timed out and was dropped."""


# Easy to type: no look-alike characters, no symbols, lower case.
TOKEN_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
TOKEN_LENGTH = 5


def _new_token() -> str:

    return "".join(
        secrets.choice(TOKEN_ALPHABET) for _ in range(TOKEN_LENGTH)
    )


@dataclass(frozen=True)
class Proposal:
    token: str
    action_name: str
    summary: str
    details: str


@dataclass(frozen=True)
class ActionOutcome:
    executed: bool
    result: Any = None
    proposal: Proposal | None = None
    # Set when another action is still waiting for approval.
    waiting_on: Proposal | None = None


@dataclass
class _PendingAction:
    proposal: Proposal
    execute: Callable[[], Any]
    expires: datetime


_APPROVE = re.compile(r"^\s*approve\s+(\S+)\s*$", re.IGNORECASE)
_CANCEL = re.compile(
    r"^\s*(?:cancel|stop|no|nope|never ?mind|don'?t)(?: it| that)?\s*$",
    re.IGNORECASE,
)


def parse_reply(text: str):
    """
    Reads a user's chat line. Returns ("approve", token), ("cancel", None)
    or None. Only the exact word "approve" followed by the token counts:
    "yes", "ok" and "go ahead" never approve anything.
    """

    if not isinstance(text, str):
        return None

    found = _APPROVE.match(text)

    if found:
        return ("approve", found.group(1))

    if _CANCEL.match(text):
        return ("cancel", None)

    return None


class ConsentGate:
    """Runs routine actions directly; holds consequential ones for approval."""

    def __init__(
        self,
        clock: Callable[[], datetime] | None = None,
        expiry_seconds: float = 300,
        log: Callable[[str, str], None] | None = None,
        token_factory: Callable[[], str] | None = None,
    ) -> None:

        self._clock = clock or datetime.now
        self._expiry = timedelta(seconds=expiry_seconds)
        self._log = log or (lambda event, detail="": None)
        self._token_factory = token_factory or _new_token
        self._pending: _PendingAction | None = None
        self._last_expired: str | None = None
        self._lock = threading.RLock()

    # -----------------------------------------------------

    def _expire_if_needed(self) -> bool:
        """Drops a timed-out proposal. Returns True when one was dropped."""

        pending = self._pending

        if pending is not None and self._clock() > pending.expires:
            self._pending = None
            self._last_expired = pending.proposal.token
            self._log("expired", pending.proposal.action_name)
            return True

        return False

    # -----------------------------------------------------

    def request_action(
        self,
        *,
        action_name: str,
        summary: str,
        details: str,
        risk: ActionRisk,
        execute: Callable[[], Any],
        irreversible: bool = False,
        user_requested_confirmation: bool = False,
    ) -> ActionOutcome:
        """
        Runs a routine action now, or returns a proposal for approval.
        If another proposal is already waiting, nothing new is proposed
        and the outcome says what is still waiting.
        """

        needs_approval = (
            risk is ActionRisk.HIGH_IMPACT
            or irreversible
            or user_requested_confirmation
        )

        if not needs_approval:

            result = execute()
            self._log("ran", action_name)

            return ActionOutcome(executed=True, result=result)

        with self._lock:

            self._expire_if_needed()

            if self._pending is not None:
                return ActionOutcome(
                    executed=False, waiting_on=self._pending.proposal
                )

            proposal = Proposal(
                token=self._token_factory(),
                action_name=action_name,
                summary=summary,
                details=details,
            )

            self._pending = _PendingAction(
                proposal, execute, self._clock() + self._expiry
            )
            self._log("proposed", action_name)

            return ActionOutcome(executed=False, proposal=proposal)

    # -----------------------------------------------------

    def approve(self, token: str, confirmation: str) -> Any:
        """Runs the waiting action after the exact phrase: approve <token>."""

        with self._lock:

            if self._expire_if_needed():
                raise ApprovalExpired(
                    "That approval has expired. Please ask me again."
                )

            pending = self._pending

            if pending is None:

                # Whoever noticed the timeout first (even a status check)
                # must not hide the reason from the user.
                if token == self._last_expired:
                    raise ApprovalExpired(
                        "That approval has expired. Please ask me again."
                    )

                raise RuntimeError("There is no action waiting for approval.")

            expected = f"approve {pending.proposal.token}"

            parts = confirmation.strip().split()

            exact = (
                len(parts) == 2
                and parts[0].lower() == "approve"
                and parts[1] == pending.proposal.token
            )

            if token != pending.proposal.token or not exact:
                raise PermissionError(f"To approve, type exactly: {expected}")

            # Consume the approval before executing, so it can never replay.
            self._pending = None
            self._log("approved", pending.proposal.action_name)

        try:
            result = pending.execute()
        except Exception:
            self._log("failed", pending.proposal.action_name)
            raise

        self._log("done", pending.proposal.action_name)

        return result

    # -----------------------------------------------------

    def cancel(self, token: str | None = None) -> bool:
        """
        Cancels the waiting action without running it. With a token, only
        the matching proposal is cancelled; without one, whatever is
        waiting (this is what "cancel" typed in chat does).
        """

        with self._lock:

            self._expire_if_needed()

            pending = self._pending

            if pending is None:
                return False

            if token is not None and token != pending.proposal.token:
                return False

            self._pending = None
            self._log("cancelled", pending.proposal.action_name)

            return True

    @property
    def pending(self) -> Proposal | None:

        with self._lock:

            self._expire_if_needed()

            if self._pending is None:
                return None

            return self._pending.proposal