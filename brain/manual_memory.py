"""
/remember and /update, using the same rules as automatic memory:
contradictions and replaced facts are deactivated and the embedding
is created or refreshed. No language model decides anything here.
"""

from memory.memory_manager import MemoryCategory


def _active_ids(brain):
    return {memory[0] for memory in brain.memory.get_memories()}


def _replaced_line(ids):
    if not ids:
        return ""
    listed = ", ".join(str(i) for i in sorted(ids))
    return f"\nNo longer active, replaced by this: {listed}"


_NOT_INDEXED = (
    "\nThe search index could not be updated because Ollama did not "
    "answer. Run /update with the same text once it is running."
)


def remember(brain, content, category):

    before = _active_ids(brain)
    note = ""

    try:
        memory_id = brain.store_memory(content.strip(), category)

    except OSError:
        # The memory is written before the embedding is requested.
        new_ids = _active_ids(brain) - before
        memory_id = max(new_ids) if new_ids else None
        note = _NOT_INDEXED

    replaced = before - _active_ids(brain)

    if memory_id is None:
        return "That is already stored." + _replaced_line(replaced)

    return (
        f"Memory saved with ID {memory_id}.\n"
        f"Category detected: {category}"
        + _replaced_line(replaced)
        + note
    )


def _deactivate_replaced(brain, memory_id, content, category):
    """Other memories that the new text of memory_id takes over from."""

    if category == MemoryCategory.PREFERENCE:

        for other in brain.memory.get_memories_by_category(category):

            if (
                other[0] != memory_id
                and brain.is_contradictory_preference(other[1], content)
            ):
                brain.memory.deactivate_memory(other[0])

    elif category == MemoryCategory.PERSONAL_INFORMATION:

        subject, _ = brain._extract_personal_information_subject(content)

        if not subject:
            return

        for other in brain.memory.get_memories_by_category(category):

            other_subject, _ = (
                brain._extract_personal_information_subject(other[1])
            )

            if other[0] != memory_id and other_subject == subject:
                brain.memory.deactivate_memory(other[0])


def update(brain, memory_id, content, category):

    old = next(
        (m for m in brain.memory.get_memories() if m[0] == memory_id),
        None
    )

    if old is None:
        return f"Active memory {memory_id} was not found."

    before = _active_ids(brain)
    content = content.strip()

    _deactivate_replaced(brain, memory_id, content, category)
    brain.memory.update_memory(memory_id, content, category)

    note = ""

    try:
        brain.vector_memory.store_embedding(
            memory_id,
            brain.vector_memory.create_embedding(content)
        )

    except OSError:
        note = _NOT_INDEXED

    return (
        f"Memory {memory_id} updated successfully.\n"
        f"Category: {old[2]} -> {category}"
        + _replaced_line(before - _active_ids(brain))
        + note
    )
