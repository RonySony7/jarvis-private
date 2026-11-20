import sqlite3
import json
import urllib.request
import math


DATABASE_PATH = "memory/test_vector_memory.db"
OLLAMA_URL = "http://localhost:11434/api/embed"
MODEL_NAME = "qwen3-embedding:0.6b"


def initialize_database():
    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS memory_embeddings (
            memory_id INTEGER PRIMARY KEY,
            embedding TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()


def create_embedding(text):
    data = json.dumps({
        "model": MODEL_NAME,
        "input": text
    }).encode()

    request = urllib.request.Request(
        OLLAMA_URL,
        data=data,
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request) as response:
        result = json.loads(response.read().decode())

    return result["embeddings"][0]


def store_embedding(memory_id, embedding):
    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO memory_embeddings
        (memory_id, embedding)
        VALUES (?, ?)
    """, (
        memory_id,
        json.dumps(embedding)
    ))

    connection.commit()
    connection.close()


def get_all_embeddings():
    connection = sqlite3.connect(DATABASE_PATH)

    cursor = connection.cursor()

    cursor.execute("""
        SELECT memory_id, embedding
        FROM memory_embeddings
    """)

    rows = cursor.fetchall()

    connection.close()

    return [
        (memory_id, json.loads(embedding))
        for memory_id, embedding in rows
    ]


def cosine_similarity(vector_a, vector_b):
    dot_product = sum(
        a * b
        for a, b in zip(vector_a, vector_b)
    )

    magnitude_a = math.sqrt(
        sum(a * a for a in vector_a)
    )

    magnitude_b = math.sqrt(
        sum(b * b for b in vector_b)
    )

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


def semantic_search(query, top_k=4, threshold=0.60):
    query_embedding = create_embedding(query)

    stored_embeddings = get_all_embeddings()

    results = []

    for memory_id, embedding in stored_embeddings:
        similarity = cosine_similarity(
            query_embedding,
            embedding
        )

        if similarity >= threshold:
            results.append(
                (memory_id, similarity)
            )

    results.sort(
        key=lambda item: item[1],
        reverse=True
    )

    return results[:top_k]


if __name__ == "__main__":
    initialize_database()

    test_memories = {
        1: "I really love playing football.",
        2: "My favorite color is blue.",
        3: "I study computing.",
        4: "I enjoy watching movies.",
        5: "I love eating pizza.",
        6: "I enjoy reading science fiction books.",
        7: "I prefer working at night."
    }

    print("Creating embeddings...")

    for memory_id, content in test_memories.items():
        embedding = create_embedding(content)

        store_embedding(
            memory_id,
            embedding
        )

        print(
            f"Memory {memory_id}: "
            f"{content}"
        )

    test_questions = [
        "What sport do I like?",
        "What is my favorite color?",
        "What do I study?",
        "What food do I enjoy?",
        "What kind of books do I like?",
        "When do I prefer working?"
    ]

    for question in test_questions:
        print("\n" + "=" * 60)
        print(f"Question: {question}")
        print("=" * 60)

        results = semantic_search(
            question,
            top_k=3,
            threshold=0.60
        )

        if not results:
            print("No relevant memories found.")
            continue

        for memory_id, similarity in results:
            print(
                f"{similarity:.4f} -> "
                f"{test_memories[memory_id]}"
            )