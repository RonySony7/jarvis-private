"""
Route trace: shows which part of JARVIS answered and how long it took.

Switched on with:  python .\\main.py --trace

It only watches. Each router is wrapped on this one brain object, the
original is called with the same arguments and its result is returned
unchanged. The trace line holds route names and a time, never any part
of the message or the reply.

"memory/model" means none of the routers answered, so the reply came
from the memory system or the language model.
"""

import sys
import time


class RouteTrace:

    def __init__(self, brain):

        # One list of routes per ask() call that is still running.
        # A compound message calls ask() again for each part.
        self._stack = []
        self.last_line = ""

        module = sys.modules[type(brain).__module__]

        self._watch(module, "answer_identity", "identity")
        self._watch(brain.command_router, "handle", "command")
        self._watch(brain.file_router, "prepare_summary", "file summary")
        self._watch(brain.file_router, "handle", "files")
        self._watch(brain.web_router, "handle", "web")
        self._watch(brain.assignment_engine, "handle", "assignments")

        self._wrap_ask(brain)

    def _watch(self, owner, name, route):
        """A router has answered when it returns something but None."""

        original = getattr(owner, name)

        def watched(*args, **kwargs):

            result = original(*args, **kwargs)

            if result is not None and self._stack:
                self._stack[-1].append(route)

            return result

        setattr(owner, name, watched)

    def _wrap_ask(self, brain):

        original = brain.ask

        def traced_ask(prompt):

            routes = []
            self._stack.append(routes)
            started = time.perf_counter()

            try:
                return original(prompt)

            finally:
                seconds = time.perf_counter() - started
                self._stack.pop()
                label = " + ".join(routes) or "memory/model"

                if self._stack:
                    # One part of a compound message.
                    self._stack[-1].append(label)

                else:
                    # Only a compound message collects several labels.
                    if len(routes) > 1:
                        label = f"compound: {label}"

                    self.last_line = f"[route: {label} | {seconds:.1f} s]"

        brain.ask = traced_ask
