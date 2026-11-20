"""
Deterministic command router for JARVIS.

Handles a small, fixed set of everyday commands in plain Python,
BEFORE any memory lookup or language-model call:

  * time and date
  * quick arithmetic
  * timers and reminders
  * notes
  * opening approved apps and websites
  * a "what can you do" summary

Design rules (these are the permission model):

  1. Nothing the user types is ever executed. The router only launches
     targets that come from an allowlist: the built-in defaults below,
     optionally extended by config/commands.json.
  2. No shell, no subprocess with user text, no eval. Arithmetic is
     evaluated by walking a restricted syntax tree.
  3. Anything the router does not recognise returns None, so the normal
     assistant pipeline handles the message exactly as before.
  4. Every action that changes something is appended to command_log.txt
     (note contents are deliberately not logged).
"""

import ast
import json
import operator
import os
import re
import threading
import webbrowser
from datetime import datetime, timedelta


DEFAULT_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
}

DEFAULT_SITES = {
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "google": "https://www.google.com",
    "wikipedia": "https://www.wikipedia.org",
    "linkedin": "https://www.linkedin.com",
    "stepstone": "https://www.stepstone.de",
}

UNIT_SECONDS = {
    "second": 1,
    "sec": 1,
    "minute": 60,
    "min": 60,
    "hour": 3600,
    "hr": 3600,
}

MAX_TIMER_SECONDS = 24 * 3600

_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
}

_UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _default_launcher(target):

    if not hasattr(os, "startfile"):
        raise OSError(
            "Launching applications is only supported on Windows."
        )

    os.startfile(target)


def _default_notifier(message):

    print(
        f"\nJARVIS:\n{message}\nYou: ",
        end="",
        flush=True
    )


def _default_timer_factory(seconds, callback):

    timer = threading.Timer(seconds, callback)
    timer.daemon = True

    return timer


class CommandRouter:

    _NUMBER = r"(\d+(?:\.\d+)?)"
    _UNIT = r"(seconds?|secs?|minutes?|mins?|hours?|hrs?)"

    _HELP = re.compile(
        r"(?:help|what can you do|"
        r"what commands (?:do you (?:have|support|know)|are there)|"
        r"what are your commands|"
        r"(?:list|show)(?: me)?(?: your| the)? commands)",
        re.IGNORECASE
    )

    _TIME = re.compile(
        r"(?:what(?:'s| is) the time(?: now| right now)?|"
        r"what time is it(?: now| right now)?|"
        r"(?:tell me |give me )?the current time|"
        r"current time)",
        re.IGNORECASE
    )

    _DATE = re.compile(
        r"(?:what(?:'s| is) (?:the |today's )?date(?: today)?|"
        r"what day is it(?: today)?|"
        r"today's date)",
        re.IGNORECASE
    )

    _MATH_PREFIX = re.compile(
        r"(calculate|compute|evaluate|what(?:'s| is)|how much is)\s+(.+)",
        re.IGNORECASE
    )

    _MATH_WORDS = (
        (r"\bto the power of\b", "**"),
        (r"\bmultiplied by\b", "*"),
        (r"\bdivided by\b", "/"),
        (r"\bplus\b", "+"),
        (r"\bminus\b", "-"),
        (r"\btimes\b", "*"),
        (r"\bover\b", "/"),
        (r"\bmod(?:ulo)?\b", "%"),
        (r"\^", "**"),
    )

    _MATH_ALLOWED = re.compile(r"[\d\s\.\+\-\*/\(\)%]+")

    _TIMER_FOR = re.compile(
        rf"(?:set|start)\s+(?:a\s+|an\s+)?timer\s+for\s+"
        rf"{_NUMBER}\s*{_UNIT}",
        re.IGNORECASE
    )

    _TIMER_NOUN = re.compile(
        rf"(?:set|start)\s+(?:a\s+|an\s+)?{_NUMBER}[\s-]*{_UNIT}\s+timer",
        re.IGNORECASE
    )

    _REMIND = re.compile(
        rf"remind me in\s+{_NUMBER}\s*{_UNIT}\s+(?:to|that|about)\s+(.+)",
        re.IGNORECASE
    )

    _LIST_TIMERS = re.compile(
        r"(?:(?:list|show)(?: me)?(?: my| the)? (?:timers|reminders)|"
        r"what (?:timers|reminders) do i have|"
        r"(?:are there|do i have) any (?:timers|reminders)"
        r"(?: running| set)?)",
        re.IGNORECASE
    )

    _CANCEL_TIMERS = re.compile(
        r"(?:cancel|stop|clear)(?: all| my)?(?: the)? "
        r"(?:timers|reminders|timer|reminder)",
        re.IGNORECASE
    )

    _NOTE_ADD = re.compile(
        r"(?:take a note|make a note|add a note|note down|note that)"
        r"\s*[:,-]?\s*(.+)",
        re.IGNORECASE
    )

    _NOTE_READ = re.compile(
        r"(?:(?:read|show|list)(?: me)?(?: my| the)? notes|"
        r"what (?:are my notes|notes do i have))",
        re.IGNORECASE
    )

    _OPEN = re.compile(
        r"(open|launch|start|run|go to)\s+(?:the\s+|my\s+)?(.+?)"
        r"(?:\s+(?:app|application|program|website|site|page))?",
        re.IGNORECASE
    )

    # =========================================================
    # SETUP
    # =========================================================

    def __init__(
        self,
        config_path="config/commands.json",
        notes_path="notes.txt",
        log_path="command_log.txt",
        launcher=None,
        browser=None,
        clock=None,
        notifier=None,
        timer_factory=None
    ):

        self.notes_path = notes_path
        self.log_path = log_path

        self._launcher = launcher or _default_launcher
        self._browser = browser or webbrowser.open
        self._clock = clock or datetime.now
        self._notifier = notifier or _default_notifier
        self._timer_factory = timer_factory or _default_timer_factory

        self.apps = dict(DEFAULT_APPS)
        self.sites = dict(DEFAULT_SITES)
        self.config_warnings = []

        self._timers = []
        self._timer_counter = 0
        self._lock = threading.Lock()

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

        apps = config.get("apps")

        if isinstance(apps, dict):

            for name, target in apps.items():

                if (
                    isinstance(name, str)
                    and isinstance(target, str)
                    and name.strip()
                    and target.strip()
                ):

                    self.apps[name.strip().lower()] = target.strip()

                else:

                    self.config_warnings.append(
                        f"Ignored invalid app entry: {name!r}"
                    )

        sites = config.get("sites")

        if isinstance(sites, dict):

            for name, url in sites.items():

                if (
                    isinstance(name, str)
                    and name.strip()
                    and isinstance(url, str)
                    and re.match(
                        r"https?://", url.strip(), re.IGNORECASE
                    )
                ):

                    self.sites[name.strip().lower()] = url.strip()

                else:

                    self.config_warnings.append(
                        f"Ignored invalid site entry: {name!r}"
                    )

    # =========================================================
    # ENTRY POINT
    #
    # Returns a response string if the message was a command, or
    # None so the normal assistant pipeline handles it.
    # =========================================================

    def handle(self, text):

        if not isinstance(text, str):
            return None

        cleaned = self._clean(text)

        if not cleaned:
            return None

        handlers = (
            self._handle_help,
            self._handle_timers,
            self._handle_notes,
            self._handle_math,
            self._handle_time,
            self._handle_open,
        )

        try:

            for handler in handlers:

                response = handler(cleaned)

                if response is not None:
                    return response

        except Exception as error:

            # A command must never crash JARVIS.
            self._log("error", f"{type(error).__name__}: {error}")

            return "I ran into a problem carrying that out, Sir."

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

    # =========================================================
    # ACTION LOG
    #
    # Append-only record of what the router did. Note contents
    # are deliberately never written here. A logging failure must
    # never break a command.
    # =========================================================

    def _log(self, action, detail=""):

        try:

            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(
                    f"{self._clock():%Y-%m-%d %H:%M:%S} | "
                    f"{action} | {detail}\n"
                )

        except OSError:
            pass

    # =========================================================
    # HELP
    # =========================================================

    def _handle_help(self, text):

        if not self._HELP.fullmatch(text):
            return None

        apps = ", ".join(sorted(self.apps))
        sites = ", ".join(sorted(self.sites))

        return (
            "I can help with the following, Sir:\n"
            "- Time and date: \"what time is it\", \"what is the date\"\n"
            "- Quick maths: \"calculate 12 * 7\", \"what is 5 plus 7\"\n"
            "- Timers: \"set a timer for 10 minutes\", "
            "\"remind me in 5 minutes to call\"\n"
            "- Notes: \"note that ...\", \"read my notes\"\n"
            f"- Apps: \"open <name>\" ({apps})\n"
            f"- Websites: \"open <name>\" ({sites})\n"
            "Anything else I answer conversationally."
        )

    # =========================================================
    # TIME AND DATE
    # =========================================================

    def _handle_time(self, text):

        now = self._clock()

        if self._TIME.fullmatch(text):

            return f"It is {now:%H:%M}, Sir."

        if self._DATE.fullmatch(text):

            return (
                f"Today is {now:%A}, {now.day} {now:%B %Y}, Sir."
            )

        return None

    # =========================================================
    # ARITHMETIC
    # =========================================================

    def _handle_math(self, text):

        match = self._MATH_PREFIX.fullmatch(text)

        if not match:
            return None

        prefix = match.group(1).lower()
        explicit = prefix in ("calculate", "compute", "evaluate")

        expression = match.group(2)

        for pattern, replacement in self._MATH_WORDS:

            expression = re.sub(
                pattern,
                f" {replacement} ",
                expression,
                flags=re.IGNORECASE
            )

        expression = expression.strip()

        if not self._MATH_ALLOWED.fullmatch(expression):
            return None

        if (
            not re.search(r"\d", expression)
            or not re.search(r"[\+\-\*/%]", expression)
        ):
            return None

        try:

            value = self._safe_eval(expression)

            formatted = self._format_number(value)

        except ZeroDivisionError:

            return "That is undefined, Sir."

        except (ValueError, SyntaxError, OverflowError, TypeError):

            if explicit:
                return "I couldn't make sense of that calculation, Sir."

            return None

        return f"That comes to {formatted}, Sir."

    def _safe_eval(self, expression):

        if len(expression) > 100:
            raise ValueError("expression too long")

        tree = ast.parse(expression, mode="eval")

        return self._eval_node(tree.body)

    def _eval_node(self, node):

        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        ):

            return node.value

        if (
            isinstance(node, ast.BinOp)
            and type(node.op) in _BINARY_OPERATORS
        ):

            left = self._eval_node(node.left)
            right = self._eval_node(node.right)

            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("exponent too large")

            return _BINARY_OPERATORS[type(node.op)](left, right)

        if (
            isinstance(node, ast.UnaryOp)
            and type(node.op) in _UNARY_OPERATORS
        ):

            return _UNARY_OPERATORS[type(node.op)](
                self._eval_node(node.operand)
            )

        raise ValueError("unsupported expression")

    @staticmethod
    def _format_number(value):

        if isinstance(value, float):

            if value != value or value in (float("inf"), float("-inf")):
                raise ValueError("not finite")

            if value.is_integer() and abs(value) < 1e15:
                return str(int(value))

            return f"{value:.10g}"

        if abs(value) > 10 ** 30:
            raise ValueError("too large to display")

        return str(value)

    # =========================================================
    # TIMERS AND REMINDERS
    # =========================================================

    @staticmethod
    def _format_duration(seconds):

        seconds = int(round(seconds))

        if seconds > 0 and seconds % 3600 == 0:
            amount, unit = seconds // 3600, "hour"
        elif seconds > 0 and seconds % 60 == 0:
            amount, unit = seconds // 60, "minute"
        else:
            amount, unit = seconds, "second"

        return f"{amount} {unit}{'' if amount == 1 else 's'}"

    @staticmethod
    def _to_seconds(number, unit):

        return float(number) * UNIT_SECONDS[unit.lower().rstrip("s")]

    def _handle_timers(self, text):

        match = (
            self._TIMER_FOR.fullmatch(text)
            or self._TIMER_NOUN.fullmatch(text)
        )

        if match:

            seconds = self._to_seconds(match.group(1), match.group(2))

            return self._start_timer(seconds, reminder=None)

        match = self._REMIND.fullmatch(text)

        if match:

            seconds = self._to_seconds(match.group(1), match.group(2))

            return self._start_timer(
                seconds,
                reminder=match.group(3).strip()
            )

        if self._LIST_TIMERS.fullmatch(text):
            return self._list_timers()

        if self._CANCEL_TIMERS.fullmatch(text):
            return self._cancel_timers()

        return None

    def _start_timer(self, seconds, reminder):

        if seconds < 1:
            return "A timer needs to be at least one second, Sir."

        if seconds > MAX_TIMER_SECONDS:
            return "I can set timers of up to 24 hours, Sir."

        duration = self._format_duration(seconds)

        with self._lock:

            self._timer_counter += 1
            timer_id = self._timer_counter

            due = self._clock() + timedelta(seconds=seconds)

        if reminder:
            description = f"reminder: {reminder}"
            fired_message = f"Sir, a reminder: {reminder}."
        else:
            description = f"timer for {duration}"
            fired_message = f"Sir, your timer for {duration} is complete."

        def fire():
            self._finish_timer(timer_id, fired_message)

        timer = self._timer_factory(seconds, fire)

        with self._lock:

            self._timers.append(
                {
                    "id": timer_id,
                    "timer": timer,
                    "due": due,
                    "description": description,
                }
            )

        timer.start()

        self._log("timer", f"{duration}")

        if reminder:
            return f"Very good, Sir. I will remind you in {duration}."

        return f"Very good, Sir. Timer set for {duration}."

    def _finish_timer(self, timer_id, message):

        with self._lock:

            self._timers = [
                record for record in self._timers
                if record["id"] != timer_id
            ]

        try:
            self._notifier(message)
        except Exception:
            pass

    def _list_timers(self):

        with self._lock:
            records = list(self._timers)

        if not records:
            return "You have no timers or reminders running, Sir."

        now = self._clock()

        lines = ["Your timers and reminders, Sir:"]

        for record in records:

            remaining = max(
                0, (record["due"] - now).total_seconds()
            )

            lines.append(
                f"- {record['description']} "
                f"(about {self._format_duration(remaining)} left)"
            )

        return "\n".join(lines)

    def _cancel_timers(self):

        with self._lock:
            records = list(self._timers)
            self._timers = []

        if not records:
            return "There is nothing to cancel, Sir."

        for record in records:
            record["timer"].cancel()

        self._log("timer-cancel", f"{len(records)}")

        count = len(records)

        return (
            f"Cancelled {count} "
            f"{'timer' if count == 1 else 'timers'}, Sir."
        )

    # =========================================================
    # NOTES
    # =========================================================

    def _handle_notes(self, text):

        match = self._NOTE_ADD.fullmatch(text)

        if match:

            note = match.group(1).strip()

            stamp = f"{self._clock():%Y-%m-%d %H:%M}"

            with open(self.notes_path, "a", encoding="utf-8") as f:
                f.write(f"[{stamp}] {note}\n")

            self._log("note", "added")

            return "Noted, Sir."

        if self._NOTE_READ.fullmatch(text):

            try:

                with open(
                    self.notes_path, "r", encoding="utf-8"
                ) as f:
                    lines = [
                        line.rstrip("\n") for line in f if line.strip()
                    ]

            except OSError:

                lines = []

            if not lines:
                return "You have no notes yet, Sir."

            recent = "\n".join(f"- {line}" for line in lines[-5:])

            return f"Your most recent notes, Sir:\n{recent}"

        return None

    # =========================================================
    # OPENING APPS AND WEBSITES (ALLOWLIST ONLY)
    # =========================================================

    def _handle_open(self, text):

        match = self._OPEN.fullmatch(text)

        if not match:
            return None

        verb = match.group(1).lower()
        target = match.group(2).strip().lower()

        display = target.title()

        if target in self.apps:

            try:
                self._launcher(self.apps[target])
            except Exception as error:
                self._log("open-failed", f"{target}: {error}")
                return f"I wasn't able to open {display}, Sir."

            self._log("open-app", target)

            return f"Right away, Sir. Opening {display}."

        if target in self.sites:

            try:
                opened = self._browser(self.sites[target])
            except Exception:
                opened = False

            if opened is False:
                self._log("open-failed", target)
                return f"I wasn't able to open {display}, Sir."

            self._log("open-site", target)

            return f"Right away, Sir. Opening {display}."

        # Unknown target. Only refuse explicitly for a plain
        # "open <one word>" so ordinary sentences that happen to
        # start with these verbs still reach the assistant.

        if verb in ("open", "launch") and " " not in target:

            self._log("refused", target)

            return (
                f"I'm not authorised to open \"{target}\", Sir. "
                "If you would like me to, add it to "
                "config/commands.json."
            )

        return None
