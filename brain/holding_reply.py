"""
Says "One moment, Sir." when a reply is slow. It promises nothing
about what is happening, and quick replies show nothing extra.
"""

import threading

HOLDING_LINE = "JARVIS:\nOne moment, Sir."
DELAY_SECONDS = 1.5


def ask_with_holding(brain, prompt, delay=DELAY_SECONDS, show=print):

    timer = threading.Timer(delay, show, args=(HOLDING_LINE,))
    timer.daemon = True
    timer.start()

    try:
        return brain.ask(prompt)

    finally:
        timer.cancel()
        # If the line is being printed right now, let it finish first.
        timer.join()
