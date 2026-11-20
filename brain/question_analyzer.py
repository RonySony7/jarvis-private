import re


class QuestionAnalyzer:

    # =========================================================
    # INITIALIZATION
    # =========================================================

    def __init__(self):
        pass

    # =========================================================
    # NORMALIZE TEXT
    # =========================================================

    def _normalize_text(self, text):

        if not isinstance(text, str):
            return ""

        text = text.lower().strip()

        text = re.sub(
            r"[^\w\s]",
            " ",
            text
        )

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        return text.strip()

    # =========================================================
    # DETECT MEMORY QUESTION
    # =========================================================

    def _is_memory_question(self, text):

        memory_patterns = (

            # -------------------------------------------------
            # What / which questions
            # -------------------------------------------------

            r"\bwhat\s+.*\bmy\b",

            r"\bwhat\s+.*\bi\b",

            r"\bwhich\s+.*\bmy\b",

            r"\bwhich\s+.*\bi\b",

            # -------------------------------------------------
            # How old am I?
            # -------------------------------------------------

            r"\bhow\s+old\s+am\s+i\b",

            # -------------------------------------------------
            # Birth / date of birth questions
            # -------------------------------------------------

            r"\bwhen\s+was\s+i\s+born\b",

            r"\bwhen\s+were\s+i\s+born\b",

            r"\bwhat\s+is\s+my\s+date\s+of\s+birth\b",

            r"\bwhat\s+was\s+my\s+date\s+of\s+birth\b",

            r"\bwhat\s+is\s+my\s+birth\s+date\b",

            r"\bwhat\s+was\s+my\s+birth\s+date\b",

            r"\bwhat\s+is\s+my\s+birthday\b",

            r"\bwhat\s+was\s+my\s+birthday\b",

            r"\bwhen\s+is\s+my\s+birthday\b",

            r"\bwhen\s+was\s+my\s+birthday\b",

            # -------------------------------------------------
            # Where do I live?
            # -------------------------------------------------

            r"\bwhere\s+do\s+i\b",

            r"\bwhere\s+did\s+i\b",

            r"\bwhere\s+am\s+i\b",

            # -------------------------------------------------
            # Do I / did I / am I questions
            # -------------------------------------------------

            r"\bdo\s+i\b",

            r"\bdid\s+i\b",

            r"\bam\s+i\b",

            r"\bhave\s+i\b",

            r"\bcan\s+i\b",

            # -------------------------------------------------
            # Tell me questions about the user
            # -------------------------------------------------

            r"\btell\s+me\s+.*\bmy\b",

            r"\btell\s+me\s+.*\bi\b",

            r"\bwhat\s+do\s+you\s+know\s+about\s+me\b",

            r"\bwhat\s+do\s+you\s+remember\s+about\s+me\b"
        )

        for pattern in memory_patterns:

            if re.search(
                pattern,
                text
            ):

                return True

        return False

    # =========================================================
    # DETECT NEGATIVE POLARITY
    # =========================================================

    def _is_negative(self, text):

        negative_patterns = (

            # -------------------------------------------------
            # Direct negative preference
            # -------------------------------------------------

            r"\bdislike\b",
            r"\bdislikes\b",
            r"\bdisliked\b",

            r"\bhate\b",
            r"\bhates\b",
            r"\bhated\b",

            # -------------------------------------------------
            # Do not like
            # -------------------------------------------------

            r"\bdo\s+not\s+like\b",
            r"\bdon't\s+like\b",
            r"\bdont\s+like\b",

            r"\bdoes\s+not\s+like\b",
            r"\bdoesn't\s+like\b",

            r"\bdid\s+not\s+like\b",
            r"\bdidn't\s+like\b",

            # -------------------------------------------------
            # No longer like
            # -------------------------------------------------

            r"\bno\s+longer\s+like\b",
            r"\bno\s+longer\s+love\b",
            r"\bno\s+longer\s+enjoy\b",

            # -------------------------------------------------
            # Not like
            # -------------------------------------------------

            r"\bnot\s+like\b",
            r"\bnot\s+enjoy\b",

            # -------------------------------------------------
            # Never
            # -------------------------------------------------

            r"\bnever\s+like\b",
            r"\bnever\s+enjoy\b"
        )

        for pattern in negative_patterns:

            if re.search(
                pattern,
                text
            ):

                return True

        return False

    # =========================================================
    # DETECT FAVORITE
    # =========================================================

    def _is_favorite_question(self, text):

        favorite_patterns = (

            r"\bfavorite\b",
            r"\bfavourite\b"
        )

        for pattern in favorite_patterns:

            if re.search(
                pattern,
                text
            ):

                return True

        return False

    # =========================================================
    # DETECT POSITIVE POLARITY
    # =========================================================

    def _is_positive(self, text):

        positive_patterns = (

            r"\blike\b",
            r"\blikes\b",
            r"\bliked\b",

            r"\blove\b",
            r"\bloves\b",
            r"\bloved\b",

            r"\benjoy\b",
            r"\benjoys\b",
            r"\benjoyed\b",

            r"\bprefer\b",
            r"\bprefers\b",
            r"\bpreferred\b",

            r"\bfavorite\b",
            r"\bfavourite\b"
        )

        for pattern in positive_patterns:

            if re.search(
                pattern,
                text
            ):

                return True

        return False

    # =========================================================
    # EXTRACT SUBJECT
    # =========================================================

    def _extract_subject(self, text):

        # =====================================================
        # PERSONAL INFORMATION
        # =====================================================

        personal_information_patterns = (

            # -------------------------------------------------
            # AGE
            # -------------------------------------------------

            (
                r"\bwhat\s+is\s+my\s+age\b",
                "age"
            ),

            (
                r"\bwhat's\s+my\s+age\b",
                "age"
            ),

            (
                r"\bhow\s+old\s+am\s+i\b",
                "age"
            ),

            (
                r"\bwhat\s+is\s+my\s+age\b",
                "age"
            ),

            # -------------------------------------------------
            # NAME
            # -------------------------------------------------

            (
                r"\bwhat\s+is\s+my\s+name\b",
                "name"
            ),

            (
                r"\bwhat's\s+my\s+name\b",
                "name"
            ),

            (
                r"\bwho\s+am\s+i\b",
                "name"
            ),

            # -------------------------------------------------
            # FIRST NAME
            # -------------------------------------------------

            (
                r"\bwhat\s+is\s+my\s+first\s+name\b",
                "first_name"
            ),

            (
                r"\bwhat's\s+my\s+first\s+name\b",
                "first_name"
            ),

            # -------------------------------------------------
            # LAST NAME
            # -------------------------------------------------

            (
                r"\bwhat\s+is\s+my\s+last\s+name\b",
                "last_name"
            ),

            (
                r"\bwhat's\s+my\s+last\s+name\b",
                "last_name"
            ),

            # -------------------------------------------------
            # FAMILY NAME
            # -------------------------------------------------

            (
                r"\bwhat\s+is\s+my\s+family\s+name\b",
                "family_name"
            ),

            (
                r"\bwhat's\s+my\s+family\s+name\b",
                "family_name"
            ),

            # -------------------------------------------------
            # SURNAME
            # -------------------------------------------------

            (
                r"\bwhat\s+is\s+my\s+surname\b",
                "surname"
            ),

            (
                r"\bwhat's\s+my\s+surname\b",
                "surname"
            ),

            # -------------------------------------------------
            # LOCATION
            # -------------------------------------------------

            (
                r"\bwhere\s+do\s+i\s+live\b",
                "location"
            ),

            (
                r"\bwhere\s+did\s+i\s+live\b",
                "location"
            ),

            (
                r"\bwhere\s+am\s+i\s+living\b",
                "location"
            ),

            (
                r"\bwhat\s+is\s+my\s+location\b",
                "location"
            ),

            (
                r"\bwhat's\s+my\s+location\b",
                "location"
            ),

            # -------------------------------------------------
            # STUDY
            # -------------------------------------------------

            (
                r"\bwhat\s+do\s+i\s+study\b",
                "study"
            ),

            (
                r"\bwhat\s+am\s+i\s+studying\b",
                "study"
            ),

            (
                r"\bwhat\s+did\s+i\s+study\b",
                "study"
            ),

            (
                r"\bwhat\s+is\s+my\s+course\b",
                "study"
            ),

            (
                r"\bwhat\s+is\s+my\s+degree\b",
                "study"
            ),

            # -------------------------------------------------
            # WORK
            # -------------------------------------------------

            (
                r"\bwhere\s+do\s+i\s+work\b",
                "work"
            ),

            (
                r"\bwhere\s+did\s+i\s+work\b",
                "work"
            ),

            (
                r"\bwhat\s+do\s+i\s+do\s+for\s+work\b",
                "work"
            ),

            (
                r"\bwhat\s+is\s+my\s+job\b",
                "work"
            ),

            (
                r"\bwhat's\s+my\s+job\b",
                "work"
            ),

            # -------------------------------------------------
            # DATE OF BIRTH / BIRTHDAY
            # -------------------------------------------------

            (
                r"\bwhen\s+was\s+i\s+born\b",
                "date_of_birth"
            ),

            (
                r"\bwhen\s+were\s+i\s+born\b",
                "date_of_birth"
            ),

            (
                r"\bwhat\s+is\s+my\s+date\s+of\s+birth\b",
                "date_of_birth"
            ),

            (
                r"\bwhat\s+was\s+my\s+date\s+of\s+birth\b",
                "date_of_birth"
            ),

            (
                r"\bwhat\s+is\s+my\s+birth\s+date\b",
                "date_of_birth"
            ),

            (
                r"\bwhat\s+was\s+my\s+birth\s+date\b",
                "date_of_birth"
            ),

            (
                r"\bwhat\s+is\s+my\s+birthday\b",
                "date_of_birth"
            ),

            (
                r"\bwhat\s+was\s+my\s+birthday\b",
                "date_of_birth"
            ),

            (
                r"\bwhen\s+is\s+my\s+birthday\b",
                "date_of_birth"
            ),

            (
                r"\bwhen\s+was\s+my\s+birthday\b",
                "date_of_birth"
            )
        )

        for pattern, subject in personal_information_patterns:

            if re.search(
                pattern,
                text
            ):

                return subject

        # =====================================================
        # FAVORITE QUESTIONS
        # =====================================================

        favorite_patterns = (

            # "what is my favorite food?"
            r"\bwhat\s+is\s+my\s+favorite\s+(.+)",

            # "what is my favourite food?"
            r"\bwhat\s+is\s+my\s+favourite\s+(.+)",

            # "what's my favorite food?"
            r"\bwhat's\s+my\s+favorite\s+(.+)",

            # "what's my favourite food?"
            r"\bwhat's\s+my\s+favourite\s+(.+)",

            # "which is my favorite food?"
            r"\bwhich\s+is\s+my\s+favorite\s+(.+)",

            # "which is my favourite food?"
            r"\bwhich\s+is\s+my\s+favourite\s+(.+)"
        )

        for pattern in favorite_patterns:

            match = re.search(
                pattern,
                text
            )

            if match:

                subject = match.group(1).strip()

                return self._clean_subject(
                    subject
                )

        # =====================================================
        # WHAT ... LIKE / DISLIKE
        # =====================================================

        patterns = (

            # "what food do i like?"
            r"\bwhat\s+(.+?)\s+do\s+i\s+(?:like|love|enjoy|prefer|dislike|hate)\b",

            # "what food do i not like?"
            r"\bwhat\s+(.+?)\s+do\s+i\s+(?:not|n't)\s+like\b",

            # "which car do i dislike?"
            r"\bwhich\s+(.+?)\s+do\s+i\s+(?:like|love|enjoy|prefer|dislike|hate)\b",

            # "which sport do i like?"
            r"\bwhich\s+(.+?)\s+do\s+i\s+(?:like|love|enjoy|prefer|dislike|hate)\b",

            # "what car do i like?"
            r"\bwhat\s+(.+?)\s+do\s+i\s+(?:not\s+)?like\b",

            # "what car do i dislike?"
            r"\bwhat\s+(.+?)\s+do\s+i\s+(?:dislike|hate)\b"
        )

        for pattern in patterns:

            match = re.search(
                pattern,
                text
            )

            if match:

                subject = match.group(1).strip()

                return self._clean_subject(
                    subject
                )

        # =====================================================
        # DO I LIKE X?
        # =====================================================

        patterns = (

            r"\bdo\s+i\s+(?:like|love|enjoy|prefer|dislike|hate)\s+(.+)",

            r"\bdo\s+i\s+(?:not|n't)\s+like\s+(.+)",

            r"\bdid\s+i\s+(?:like|love|enjoy|prefer|dislike|hate)\s+(.+)",

            r"\bdid\s+i\s+(?:not|n't)\s+like\s+(.+)"
        )

        for pattern in patterns:

            match = re.search(
                pattern,
                text
            )

            if match:

                subject = match.group(1).strip()

                return self._clean_subject(
                    subject
                )

        # =====================================================
        # TELL ME WHAT ... I LIKE
        # =====================================================

        patterns = (

            r"\btell\s+me\s+what\s+(.+?)\s+i\s+(?:like|love|enjoy|prefer|dislike|hate)\b",

            r"\btell\s+me\s+what\s+(.+?)\s+i\s+(?:do\s+not|don't|dont)\s+like\b"
        )

        for pattern in patterns:

            match = re.search(
                pattern,
                text
            )

            if match:

                subject = match.group(1).strip()

                return self._clean_subject(
                    subject
                )

        return None

    # =========================================================
    # CLEAN SUBJECT
    # =========================================================

    def _clean_subject(self, subject):

        if not subject:
            return None

        subject = subject.strip()

        # Remove trailing question words/punctuation.
        subject = re.sub(
            r"[?.!,]+$",
            "",
            subject
        )

        # Remove common unnecessary words.
        subject = re.sub(
            r"^\bmy\b\s+",
            "",
            subject
        )

        subject = re.sub(
            r"^\bthe\b\s+",
            "",
            subject
        )

        subject = subject.strip()

        if not subject:
            return None

        # -----------------------------------------------------
        # Normalize common singular/plural forms.
        # -----------------------------------------------------

        aliases = {

            "sports": "sport",

            "cars": "car",

            "books": "book",

            "movies": "movie",

            "actors": "actor",

            "actresses": "actress",

            "colours": "color"
        }

        subject = aliases.get(
            subject,
            subject
        )

        return subject

    # =========================================================
    # ANALYZE QUESTION
    # =========================================================

    def analyze(self, user_message):

        if not isinstance(
            user_message,
            str
        ):

            return {
                "is_memory_question": False,
                "polarity": "neutral",
                "subject": None,
                "favorite": False
            }

        text = self._normalize_text(
            user_message
        )

        if not text:

            return {
                "is_memory_question": False,
                "polarity": "neutral",
                "subject": None,
                "favorite": False
            }

        # =====================================================
        # MEMORY QUESTION
        # =====================================================

        is_memory_question = (
            self._is_memory_question(
                text
            )
        )

        if not is_memory_question:

            return {
                "is_memory_question": False,
                "polarity": "neutral",
                "subject": None,
                "favorite": False
            }

        # =====================================================
        # FAVORITE
        # =====================================================

        is_favorite = (
            self._is_favorite_question(
                text
            )
        )

        # =====================================================
        # POLARITY
        # =====================================================

        if self._is_negative(text):

            polarity = "negative"

        elif self._is_positive(text):

            polarity = "positive"

        else:

            polarity = "neutral"

        # =====================================================
        # SUBJECT
        # =====================================================

        subject = self._extract_subject(
            text
        )

        # =====================================================
        # SPECIAL FAVORITE HANDLING
        #
        # Favorite is always a positive preference question.
        # =====================================================

        if is_favorite:

            polarity = "positive"

        # =====================================================
        # RESULT
        # =====================================================

        return {
            "is_memory_question": True,
            "polarity": polarity,
            "subject": subject,
            "favorite": is_favorite
        }