import json
import urllib.request

from config.settings import OLLAMA_URL, MODEL_NAME, OLLAMA_NUM_GPU


class MemoryExtractor:

    def extract(self, user_message):

        extraction_prompt = f"""
You are JARVIS's memory extraction system.

Analyze the user's message and determine whether it contains stable,
useful information about the user that should be remembered.

You must classify the memory as exactly one of:

- "new" = a new piece of information or preference that should be stored.
- "update" = the user explicitly changes, corrects, replaces, or withdraws
  a previously stored personal fact or preference.
- "none" = information that should not be remembered.

=========================================================
IMPORTANT CLASSIFICATION RULE
=========================================================

A normal preference statement is ALWAYS "new".

This includes both positive and negative preferences.

Examples:

"I like football."                 -> new
"I love football."                 -> new
"I enjoy football."                -> new
"I prefer football."              -> new

"I dislike football."             -> new
"I hate football."                -> new
"I don't like football."          -> new
"I do not enjoy football."        -> new

IMPORTANT:

A negative preference such as "I dislike football" is NOT an update
just because it may contradict an existing positive preference.

JARVIS has a separate contradiction-detection system that handles
conflicting memories.

Therefore:

"I love volleyball."              -> new
"I dislike volleyball."            -> new

The contradiction system will determine that these two memories conflict.

=========================================================
WHEN TO USE "update"
=========================================================

Use "update" ONLY when the user's wording explicitly indicates that
they are changing, correcting, replacing, or withdrawing an existing
fact or preference.

Examples:

"Actually, my favorite food is pasta."
-> update

"I changed my favorite color to green."
-> update

"My new favorite sport is basketball."
-> update

"I no longer like football."
-> update

"I don't like football anymore."
-> update

"I used to like football, but now I prefer basketball."
-> update

"My favorite color changed from blue to green."
-> update

The important distinction is:

"I dislike football."
-> new

"I no longer like football."
-> update

"I hate football."
-> new

"I don't like football anymore."
-> update

Do NOT infer "update" merely because the statement could contradict
something that might already be stored.

=========================================================
EXAMPLES OF NEW MEMORIES
=========================================================

User: "I play football."

Output:
{{
    "should_remember": true,
    "memory_type": "new",
    "content": "I play football.",
    "category": "general"
}}

User: "I love eating pizza."

Output:
{{
    "should_remember": true,
    "memory_type": "new",
    "content": "I love eating pizza.",
    "category": "preference"
}}

User: "I like basketball."

Output:
{{
    "should_remember": true,
    "memory_type": "new",
    "content": "I like basketball.",
    "category": "preference"
}}

User: "I dislike basketball."

Output:
{{
    "should_remember": true,
    "memory_type": "new",
    "content": "I dislike basketball.",
    "category": "preference"
}}

User: "I hate mushrooms."

Output:
{{
    "should_remember": true,
    "memory_type": "new",
    "content": "I hate mushrooms.",
    "category": "preference"
}}

User: "I enjoy science fiction books."

Output:
{{
    "should_remember": true,
    "memory_type": "new",
    "content": "I enjoy science fiction books.",
    "category": "preference"
}}

=========================================================
EXAMPLES OF UPDATES
=========================================================

User: "Actually, my favorite food is pasta."

Output:
{{
    "should_remember": true,
    "memory_type": "update",
    "content": "My favorite food is pasta.",
    "category": "preference"
}}

User: "I changed my favorite color to green."

Output:
{{
    "should_remember": true,
    "memory_type": "update",
    "content": "My favorite color is green.",
    "category": "preference"
}}

User: "My new favorite sport is basketball."

Output:
{{
    "should_remember": true,
    "memory_type": "update",
    "content": "My favorite sport is basketball.",
    "category": "preference"
}}

User: "I no longer like football."

Output:
{{
    "should_remember": true,
    "memory_type": "update",
    "content": "I no longer like football.",
    "category": "preference"
}}

User: "I don't like football anymore."

Output:
{{
    "should_remember": true,
    "memory_type": "update",
    "content": "I don't like football anymore.",
    "category": "preference"
}}

=========================================================
EXAMPLES OF INFORMATION THAT SHOULD NOT BE REMEMBERED
=========================================================

Questions:

"What is my favorite food?"

Greetings:

"Hello JARVIS."

Temporary requests:

"Help me write an email."

Jokes:

"Tell me a joke."

General facts that are not about the user:

"Football is popular in Germany."

=========================================================
MEMORY CATEGORIES
=========================================================

Use exactly one of:

- "general"
- "preference"
- "personal_information"

Use "preference" for statements about:

- likes
- dislikes
- loves
- hates
- enjoys
- preferences
- favorites

Use "personal_information" for stable personal facts such as:

- name
- where the user lives
- what the user studies
- occupation

Use "general" for other stable information about the user that does
not fit the above categories.

=========================================================
CONTENT RULES
=========================================================

Convert first-person statements into clear memory statements.

Keep the meaning of the user's statement.

Do not invent information.

Do not add explanations.

Do not add extra text.

=========================================================
OUTPUT FORMAT
=========================================================

Return ONLY valid JSON.

The JSON must contain exactly these fields:

{{
    "should_remember": true or false,
    "memory_type": "new, update, or none",
    "content": "memory content",
    "category": "general, preference, or personal_information"
}}

If the information should not be remembered, return:

{{
    "should_remember": false,
    "memory_type": "none",
    "content": "",
    "category": "general"
}}

=========================================================
FINAL IMPORTANT RULE
=========================================================

Do not decide whether a preference is an update based on whether it
contradicts another possible memory.

Normal positive and negative preferences are "new".

Only explicit changes, corrections, replacements, or withdrawals
are "update".

User message:
{user_message}
"""

        # num_gpu must match ask() in ollama_brain.py exactly (see
        # OLLAMA_NUM_GPU in config/settings.py), otherwise Ollama
        # reloads the model each time the two alternate.

        data = {
            "model": MODEL_NAME,
            "system": "/no_think",
            "prompt": extraction_prompt,
            "stream": False,
            "keep_alive": "30m",
            "options": {
                "num_predict": 100,
                "num_gpu": OLLAMA_NUM_GPU
            }
        }

        request = urllib.request.Request(
            OLLAMA_URL,
            data=json.dumps(data).encode("utf-8"),
            headers={
                "Content-Type": "application/json"
            }
        )

        with urllib.request.urlopen(request) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        raw_response = result["response"].strip()

        if (
            raw_response.startswith("```json")
            and
            raw_response.endswith("```")
        ):

            raw_response = raw_response[7:-3].strip()

        elif (
            raw_response.startswith("```")
            and
            raw_response.endswith("```")
        ):

            raw_response = raw_response[3:-3].strip()

        return raw_response