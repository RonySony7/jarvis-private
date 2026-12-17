import sys
import threading

from brain import demo_mode
from brain.ollama_brain import OllamaBrain
from memory.memory_manager import MemoryCategory


def detect_memory_category(brain, content):
    """
    Determine the appropriate memory category from the
    memory content.

    Preference examples:
        I like football.
        I dislike mushrooms.
        I love Audi.
        My favorite color is blue.

    Personal-information examples:
        My name is Rony.
        I live in Berlin.
        I study computing.

    Everything else falls back to GENERAL.
    """

    normalized = brain._normalize_text(content)

    # =========================================================
    # PREFERENCE
    # =========================================================

    preference_polarity, preference_subject = (
        brain._preference_statement(content)
    )

    if (
        preference_polarity is not None
        and preference_subject
    ):
        return MemoryCategory.PREFERENCE

    # =========================================================
    # FAVORITE
    # =========================================================

    favorite_subject = (
        brain._extract_favorite_subject(content)
    )

    if favorite_subject:
        return MemoryCategory.PREFERENCE

    # =========================================================
    # PERSONAL INFORMATION
    # =========================================================

    personal_information_patterns = (
        "my name is ",
        "i am ",
        "i'm ",
        "i live ",
        "i work ",
        "i study ",
        "my job is ",
        "my occupation is ",
    )

    if any(
        normalized.startswith(pattern)
        for pattern in personal_information_patterns
    ):
        return MemoryCategory.PERSONAL_INFORMATION

    # =========================================================
    # GENERAL
    # =========================================================

    return MemoryCategory.GENERAL


def warm_up_models(brain):
    """
    Runs in a background thread at startup: loads the chat and
    embedding models, then reports how long that took. If a question
    arrives first it simply waits for the load, as it did before.
    """

    report = brain.warm_up()

    print(
        f"\nJARVIS:\n{report}\nYou: ",
        end="",
        flush=True
    )


def main():
    print("JARVIS is ready. Type /exit to quit.")

    # python .\main.py --demo : fake profile, temporary data, masked
    # output. The real database and folders are never touched.
    mask = lambda text: text

    if "--demo" in sys.argv:

        demo = demo_mode.create_demo_environment()
        mask = demo.mask
        brain = OllamaBrain(demo=demo)

        loaded = demo_mode.seed_demo_memories(brain)

        print(
            "DEMO MODE: made-up profile, temporary data, nothing real is "
            f"read or saved ({loaded} demo memories loaded)."
        )

    else:

        brain = OllamaBrain()

    threading.Thread(
        target=warm_up_models,
        args=(brain,),
        name="model-warm-up",
        daemon=True
    ).start()

    while True:
        prompt = input("You: ")

        command = prompt.strip()
        command_lower = command.lower()

        # =========================================================
        # EXIT
        # =========================================================

        if command_lower == "/exit":
            print("JARVIS: Goodbye.")
            break

        # =========================================================
        # REMEMBER
        # =========================================================

        if command_lower.startswith("/remember "):
            memory_content = command[10:].strip()

            if not memory_content:
                print("JARVIS:")
                print(
                    "Usage: /remember <memory text>"
                )
                continue

            try:
                category = detect_memory_category(
                    brain,
                    memory_content
                )

                memory_id = brain.memory.save_memory(
                    memory_content,
                    category
                )

                print("JARVIS:")
                print(
                    f"Memory saved with ID {memory_id}."
                )
                print(
                    f"Category detected: {category}"
                )

            except ValueError as error:
                print("JARVIS:")
                print(
                    f"Could not save memory: {error}"
                )

            continue

        # =========================================================
        # MEMORIES
        #
        # /memories
        #     Shows active memories only.
        #
        # /memories all
        #     Shows active and inactive memories.
        # =========================================================

        if command_lower == "/memories":

            memories = brain.memory.get_memories()

            print("JARVIS:")

            if not memories:
                print(
                    "I don't have any stored memories."
                )

            else:
                print(
                    "Stored active memories:"
                )

                for (
                    memory_id,
                    content,
                    category,
                    created_at
                ) in memories:

                    print(
                        f"{memory_id}: {content} | "
                        f"Category: {category} | "
                        f"Status: ACTIVE | "
                        f"Created: {created_at}"
                    )

            continue

        # =========================================================
        # MEMORIES ALL
        # =========================================================

        if command_lower == "/memories all":

            memories = (
                brain.memory.get_all_memories()
            )

            print("JARVIS:")

            if not memories:
                print(
                    "I don't have any stored memories."
                )

            else:
                print(
                    "All stored memories:"
                )

                for (
                    memory_id,
                    content,
                    category,
                    created_at,
                    active
                ) in memories:

                    status = (
                        "ACTIVE"
                        if active == 1
                        else "INACTIVE"
                    )

                    print(
                        f"{memory_id}: {content} | "
                        f"Category: {category} | "
                        f"Status: {status} | "
                        f"Created: {created_at}"
                    )

            continue

        # =========================================================
        # FORGET
        #
        # /forget <memory_id>
        #
        # Forgetting a memory deactivates it instead of
        # permanently deleting it.
        # =========================================================

        if command_lower.startswith("/forget "):

            memory_id_text = command[8:].strip()

            try:
                memory_id = int(
                    memory_id_text
                )

                # Only active memories can be forgotten.
                current_memories = (
                    brain.memory.get_memories()
                )

                memory_exists = any(
                    memory[0] == memory_id
                    for memory in current_memories
                )

                if not memory_exists:
                    print("JARVIS:")
                    print(
                        f"Active memory {memory_id} "
                        "was not found."
                    )
                    continue

                forgotten = (
                    brain.memory.deactivate_memory(
                        memory_id
                    )
                )

                print("JARVIS:")

                if forgotten:
                    print(
                        f"Memory {memory_id} "
                        "was forgotten."
                    )

                else:
                    print(
                        f"Memory {memory_id} "
                        "was not found."
                    )

            except ValueError:
                print("JARVIS:")
                print(
                    "Please provide a valid memory ID."
                )

            continue

        # =========================================================
        # UPDATE
        # =========================================================

        if command_lower.startswith("/update "):

            update_text = command[8:].strip()

            parts = update_text.split(
                maxsplit=1
            )

            if len(parts) < 2:
                print("JARVIS:")
                print(
                    "Usage: /update "
                    "<memory_id> <new memory text>"
                )
                continue

            memory_id_text, new_content = parts

            new_content = new_content.strip()

            if not new_content:
                print("JARVIS:")
                print(
                    "Please provide new memory text."
                )
                continue

            try:
                memory_id = int(
                    memory_id_text
                )

                current_memories = (
                    brain.memory.get_memories()
                )

                memory_exists = any(
                    memory[0] == memory_id
                    for memory in current_memories
                )

                if not memory_exists:
                    print("JARVIS:")
                    print(
                        f"Active memory {memory_id} "
                        "was not found."
                    )
                    continue

                existing_memory = next(
                    memory
                    for memory in current_memories
                    if memory[0] == memory_id
                )

                old_category = existing_memory[2]

                # Re-detect the category from the NEW
                # memory content.
                new_category = (
                    detect_memory_category(
                        brain,
                        new_content
                    )
                )

                updated = (
                    brain.memory.update_memory(
                        memory_id,
                        new_content,
                        new_category
                    )
                )

                print("JARVIS:")

                if updated:
                    print(
                        f"Memory {memory_id} "
                        "updated successfully."
                    )
                    print(
                        f"Category: "
                        f"{old_category} -> "
                        f"{new_category}"
                    )

                else:
                    print(
                        f"Memory {memory_id} "
                        "was not found."
                    )

            except ValueError:
                print("JARVIS:")
                print(
                    "Please provide a valid memory ID."
                )

            continue

        # =========================================================
        # NORMAL AI REQUEST
        # =========================================================

        response = brain.ask(prompt)

        print("JARVIS:")
        print(mask(response))


if __name__ == "__main__":
    main()