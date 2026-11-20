import re


class MemoryGate:
    """
    Determines whether a user message should be checked
    for automatic memory extraction.

    This module is intentionally deterministic.
    The LLM is responsible for extracting/classifying the
    memory after the gate decides that memory checking is needed.
    """

    MEMORY_PATTERNS = {

        # -----------------------------------------------------
        # POSITIVE PREFERENCES
        # -----------------------------------------------------

        "positive": [
            "my favorite ",
            "my favourite ",
            "i like ",
            "i really like ",
            "i love ",
            "i really love ",
            "i enjoy ",
            "i prefer ",
        ],

        # -----------------------------------------------------
        # NEGATIVE PREFERENCES
        # -----------------------------------------------------

        "negative": [
            "i don't like ",
            "i dont like ",
            "i do not like ",
            "i dislike ",
            "i hate ",
            "i no longer like ",
        ],

        # -----------------------------------------------------
        # PERSONAL INFORMATION
        # -----------------------------------------------------

        "personal_information": [
            "my name is ",
            "my first name is ",
            "my family name is ",
            "my last name is ",
            "my surname is ",
            "i am ",
            "i'm ",
            "i live ",
            "i study ",
            "i work ",
            "i was born ",
            "my date of birth is ",
            "my birthday is ",
            "my birth date is ",
        ],
    }

    def __init__(self):
        pass

    # =========================================================
    # NORMALIZATION
    # =========================================================

    def _normalize(self, text):
        """
        Normalize text for deterministic pattern matching.
        """
        if not isinstance(text, str):
            return ""

        return " ".join(
            text.strip().lower().split()
        )

    # =========================================================
    # MEMORY CHECK
    # =========================================================

    def should_check_memory(self, user_message):
        """
        Return True when the message looks like a statement
        containing information that may be worth remembering.

        Matching is deterministic and based on the beginning
        of the normalized message.
        """

        message = self._normalize(user_message)

        if not message:
            return False

        # -----------------------------------------------------
        # Check all memory patterns
        # -----------------------------------------------------

        for patterns in self.MEMORY_PATTERNS.values():

            for pattern in patterns:

                if message.startswith(pattern):
                    return True

        return False