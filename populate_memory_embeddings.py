import sqlite3

from brain.vector_memory import VectorMemory


DATABASE_PATH = "memory/jarvis_memory.db"


def get_memories_without_embeddings():
    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    cursor.execute("""
        SELECT memories.id, memories.content
        FROM memories
        LEFT JOIN memory_embeddings
            ON memories.id = memory_embeddings.memory_id
        WHERE memory_embeddings.memory_id IS NULL
        ORDER BY memories.id
    """)

    rows = cursor.fetchall()

    connection.close()

    return rows


def main():
    vector_memory = VectorMemory(
        database_path=DATABASE_PATH
    )

    memories = get_memories_without_embeddings()

    if not memories:
        print("All memories already have embeddings.")
        return

    print(
        f"Found {len(memories)} memories "
        "without embeddings."
    )

    for memory_id, content in memories:
        print(
            f"Embedding memory {memory_id}: "
            f"{content}"
        )

        embedding = vector_memory.create_embedding(
            content
        )

        vector_memory.store_embedding(
            memory_id,
            embedding
        )

    print("\nEmbedding generation complete.")


if __name__ == "__main__":
    main()