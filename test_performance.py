"""
JARVIS PERFORMANCE MEASUREMENT HARNESS
=======================================

Purpose:
Measure real wall-clock latency of the OllamaBrain.ask() pipeline,
broken down by stage, WITHOUT modifying ollama_brain.py or any other
project file.

How it works:
- Wraps key OllamaBrain / QuestionAnalyzer / VectorMemory methods with
  timers (monkey-patched on the instance, not the class/source file).
- Wraps urllib.request.urlopen globally so every actual HTTP call to
  Ollama (both /api/generate for the chat model and /api/embed for the
  embedding model) is caught and timed individually, tagged by URL.
  This tells us directly how many real network calls happen per
  message and how long each one takes.

This script makes NO changes to brain/ or config/ files. It is safe
to run repeatedly. Run it from the project root with the venv active.

Usage (PowerShell, from E:\\JARVIS with venv active):

    python test_performance.py | Tee-Object -FilePath performance_log.txt

The full output will also be saved to performance_log.txt for review.
"""

import time
import json
import functools
import urllib.request

from brain.ollama_brain import OllamaBrain
from config.settings import SYSTEM_PROMPT

# =============================================================
# TIMING INFRASTRUCTURE
# =============================================================

timings = []


def timed(label):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            t0 = time.perf_counter()
            result = fn(*args, **kwargs)
            t1 = time.perf_counter()
            timings.append((label, t1 - t0))
            return result
        return wrapper
    return deco


class _CapturedResponse:
    """
    Lightweight stand-in for the real urllib response object.
    Lets us read the body once (to log Ollama's own timing
    fields) while still letting the ORIGINAL calling code in
    ollama_brain.py / vector_memory.py call .read() and use the
    object as a context manager exactly as before.
    """

    def __init__(self, data, original):
        self._data = data
        self._original = original

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            self._original.close()
        except Exception:
            pass
        return False

    def __getattr__(self, name):
        return getattr(self._original, name)


NS_PER_SEC = 1_000_000_000

# Wrap urlopen globally so EVERY real Ollama HTTP call is caught,
# whether it comes from ollama_brain.py's final generation call or
# from vector_memory.py's embedding calls.
_original_urlopen = urllib.request.urlopen


def traced_urlopen(request, *args, **kwargs):
    try:
        url = request.full_url
    except AttributeError:
        url = str(request)

    t0 = time.perf_counter()
    result = _original_urlopen(request, *args, **kwargs)
    body = result.read()
    t1 = time.perf_counter()
    wall_seconds = t1 - t0

    detail_lines = [f"    wall clock: {wall_seconds:.3f}s"]

    try:
        parsed = json.loads(body.decode("utf-8"))

        if "total_duration" in parsed:
            detail_lines.append(
                f"    ollama total_duration:      "
                f"{parsed['total_duration'] / NS_PER_SEC:.3f}s"
            )
        if "load_duration" in parsed:
            detail_lines.append(
                f"    ollama load_duration:       "
                f"{parsed['load_duration'] / NS_PER_SEC:.3f}s  "
                f"(model load/swap into memory)"
            )
        if "prompt_eval_count" in parsed and "prompt_eval_duration" in parsed:
            pe_count = parsed["prompt_eval_count"]
            pe_dur = parsed["prompt_eval_duration"] / NS_PER_SEC
            rate = (pe_count / pe_dur) if pe_dur > 0 else 0
            detail_lines.append(
                f"    ollama prompt_eval_duration: {pe_dur:.3f}s  "
                f"({pe_count} prompt tokens, {rate:.1f} tok/s)"
            )
        if "eval_count" in parsed and "eval_duration" in parsed:
            e_count = parsed["eval_count"]
            e_dur = parsed["eval_duration"] / NS_PER_SEC
            rate = (e_count / e_dur) if e_dur > 0 else 0
            detail_lines.append(
                f"    ollama eval_duration:        {e_dur:.3f}s  "
                f"({e_count} generated tokens, {rate:.1f} tok/s)"
            )
    except (ValueError, UnicodeDecodeError, AttributeError):
        detail_lines.append("    (could not parse response body as JSON)")

    timings.append(
        (f"HTTP CALL -> {url}", wall_seconds, detail_lines)
    )

    return _CapturedResponse(body, result)


urllib.request.urlopen = traced_urlopen

# =============================================================
# BUILD BRAIN + INSTRUMENT INSTANCE METHODS
# =============================================================

brain = OllamaBrain()

brain.should_check_memory = timed("should_check_memory (memory_gate)")(
    brain.should_check_memory
)
brain.create_automatic_memory = timed("create_automatic_memory (extractor + save)")(
    brain.create_automatic_memory
)
brain.question_analyzer.analyze = timed("question_analyzer.analyze")(
    brain.question_analyzer.analyze
)
brain._override_personal_question_subject = timed("override_personal_question_subject")(
    brain._override_personal_question_subject
)
brain.get_memory_context = timed("get_memory_context (incl. vector search)")(
    brain.get_memory_context
)
brain.vector_memory.create_embedding = timed("vector_memory.create_embedding")(
    brain.vector_memory.create_embedding
)
brain.vector_memory.search_memories = timed("vector_memory.search_memories")(
    brain.vector_memory.search_memories
)

# =============================================================
# REFERENCE INFO
# =============================================================

print("=" * 70)
print("REFERENCE INFO")
print("=" * 70)
print(f"SYSTEM_PROMPT length: {len(SYSTEM_PROMPT)} characters, "
      f"~{len(SYSTEM_PROMPT.split())} words")
print(f"max_history_messages: {brain.max_history_messages}")
print()

# =============================================================
# TEST MESSAGES (from handoff doc section 45, extended slightly
# to also exercise the deterministic short-circuit paths)
# =============================================================

test_messages = [
    "Hello JARVIS.",
    "What is 2 + 2?",
    "My favorite color is blue.",
    "What is my favorite color?",
    "I like football.",
    "Do I like football?",
    "What is my name?",
    "Tell me more about that.",
]


def run_pass(pass_label):
    print("=" * 70)
    print(f"PASS: {pass_label}")
    print("=" * 70)

    for msg in test_messages:
        timings.clear()

        t0 = time.perf_counter()
        answer = brain.ask(msg)
        t1 = time.perf_counter()

        print("-" * 70)
        print(f"MESSAGE: {msg}")
        print(f"TOTAL LATENCY: {t1 - t0:.3f}s")
        print(f"ANSWER: {answer}")

        if timings:
            print("STAGE BREAKDOWN:")
            for entry in timings:
                if len(entry) == 3:
                    label, duration, detail_lines = entry
                    print(f"    {duration:6.3f}s  {label}")
                    for line in detail_lines:
                        print(line)
                else:
                    label, duration = entry
                    print(f"    {duration:6.3f}s  {label}")
        else:
            print("STAGE BREAKDOWN: (no instrumented calls triggered — "
                  "deterministic short-circuit path, no Ollama call)")
        print()


# =============================================================
# RUN TWICE
#
# First pass: includes any cold-start / model-load cost.
# Second pass: steady-state, models already resident (if they
# stayed loaded — if gemma3:4b and qwen3-embedding:0.6b are being
# swapped in/out of VRAM between calls, this will show up as
# similarly slow HTTP timings on BOTH passes rather than the
# second pass getting faster).
# =============================================================

run_pass("1st run (may include cold start)")
run_pass("2nd run (steady state)")

print("=" * 70)
print("DONE. Review performance_log.txt for full output.")
print("=" * 70)