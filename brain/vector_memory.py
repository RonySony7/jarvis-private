import json
import math
import sqlite3
import urllib.request


class VectorMemory:

    def __init__(
        self,
        database_path="memory/jarvis_memory.db",
        ollama_url="http://127.0.0.1:11434/api/embed",
        model_name="qwen3-embedding:0.6b"
    ):
        self.database_path = database_path
        self.ollama_url = ollama_url
        self.model_name = model_name

        self._initialize_database()

    # =========================================================
    # DATABASE INITIALIZATION
    # =========================================================

    def _initialize_database(self):

        connection = sqlite3.connect(
            self.database_path
        )

        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memory_embeddings (
                memory_id INTEGER PRIMARY KEY,
                embedding TEXT NOT NULL
            )
        """)

        connection.commit()
        connection.close()

    # =========================================================
    # CREATE EMBEDDING
    # =========================================================

    def create_embedding(self, text):

        if not isinstance(text, str):
            return None

        text = text.strip()

        if not text:
            return None

        # -----------------------------------------------------
        # CHANGED (Session 5).
        #
        # The embedding model deliberately runs on the CPU
        # (num_gpu 0). Measured on this machine (RTX 2050, 4 GB):
        # a warm CPU embedding takes about 30 ms (about 1.1 s for
        # the first load), while keeping the embedding model off
        # the GPU leaves its ~2.4 GB free so the chat model can sit
        # fully on the GPU at roughly double the generation speed.
        # With both on the GPU they evicted each other, costing a
        # 3-5 s model reload on every swap.
        # -----------------------------------------------------

        data = json.dumps({
            "model": self.model_name,
            "input": text,
            "keep_alive": "30m",
            "options": {
                "num_gpu": 0
            }
        }).encode("utf-8")

        request = urllib.request.Request(
            self.ollama_url,
            data=data,
            headers={
                "Content-Type": "application/json"
            }
        )

        with urllib.request.urlopen(request) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        embeddings = result.get("embeddings")

        if not embeddings:
            return None

        return embeddings[0]

    # =========================================================
    # STORE EMBEDDING
    # =========================================================

    def store_embedding(
        self,
        memory_id,
        embedding
    ):

        if embedding is None:
            return False

        connection = sqlite3.connect(
            self.database_path
        )

        cursor = connection.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO memory_embeddings
            (
                memory_id,
                embedding
            )
            VALUES (?, ?)
        """, (
            memory_id,
            json.dumps(embedding)
        ))

        connection.commit()
        connection.close()

        return True

    # =========================================================
    # GET EMBEDDING
    # =========================================================

    def get_embedding(
        self,
        memory_id
    ):

        connection = sqlite3.connect(
            self.database_path
        )

        cursor = connection.cursor()

        cursor.execute("""
            SELECT embedding
            FROM memory_embeddings
            WHERE memory_id = ?
        """, (
            memory_id,
        ))

        row = cursor.fetchone()

        connection.close()

        if row is None:
            return None

        return json.loads(row[0])

    # =========================================================
    # GET ACTIVE EMBEDDINGS
    # =========================================================

    def get_all_embeddings(self):

        connection = sqlite3.connect(
            self.database_path
        )

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                me.memory_id,
                me.embedding
            FROM memory_embeddings me
            INNER JOIN memories m
                ON me.memory_id = m.id
            WHERE m.active = 1
        """)

        rows = cursor.fetchall()

        connection.close()

        results = []

        for memory_id, embedding in rows:

            try:
                vector = json.loads(embedding)

                results.append(
                    (
                        memory_id,
                        vector
                    )
                )

            except (
                json.JSONDecodeError,
                TypeError
            ):

                continue

        return results

    # =========================================================
    # COSINE SIMILARITY
    # =========================================================

    def cosine_similarity(
        self,
        vector_a,
        vector_b
    ):

        if not vector_a or not vector_b:
            return 0.0

        if len(vector_a) != len(vector_b):
            return 0.0

        dot_product = sum(
            a * b
            for a, b in zip(
                vector_a,
                vector_b
            )
        )

        magnitude_a = math.sqrt(
            sum(
                value * value
                for value in vector_a
            )
        )

        magnitude_b = math.sqrt(
            sum(
                value * value
                for value in vector_b
            )
        )

        if (
            magnitude_a == 0
            or magnitude_b == 0
        ):
            return 0.0

        return (
            dot_product
            / (
                magnitude_a
                * magnitude_b
            )
        )

    # =========================================================
    # GET ACTIVE MEMORY
    # =========================================================

    def get_memory(
        self,
        memory_id
    ):

        connection = sqlite3.connect(
            self.database_path
        )

        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                id,
                content,
                category,
                created_at
            FROM memories
            WHERE id = ?
              AND active = 1
        """, (
            memory_id,
        ))

        memory = cursor.fetchone()

        connection.close()

        return memory

    # =========================================================
    # SEMANTIC SEARCH
    # =========================================================

    def search(
        self,
        query,
        top_k=5,
        threshold=0.60
    ):

        if not isinstance(query, str):
            return []

        query = query.strip()

        if not query:
            return []

        query_embedding = self.create_embedding(
            query
        )

        if query_embedding is None:
            return []

        stored_embeddings = (
            self.get_all_embeddings()
        )

        results = []

        for memory_id, embedding in stored_embeddings:

            similarity = self.cosine_similarity(
                query_embedding,
                embedding
            )

            if similarity >= threshold:

                results.append(
                    (
                        memory_id,
                        similarity
                    )
                )

        results.sort(
            key=lambda item: item[1],
            reverse=True
        )

        return results[:top_k]

    # =========================================================
    # SEARCH MEMORIES
    # =========================================================

    def search_memories(
        self,
        query,
        top_k=5,
        threshold=0.60
    ):

        results = self.search(
            query,
            top_k=top_k,
            threshold=threshold
        )

        if not results:
            return []

        memories = []

        connection = sqlite3.connect(
            self.database_path
        )

        cursor = connection.cursor()

        for memory_id, similarity in results:

            cursor.execute("""
                SELECT
                    id,
                    content,
                    category,
                    created_at
                FROM memories
                WHERE id = ?
                  AND active = 1
            """, (
                memory_id,
            ))

            row = cursor.fetchone()

            if row is not None:

                memories.append(
                    (
                        row[0],
                        row[1],
                        row[2],
                        row[3],
                        similarity
                    )
                )

        connection.close()

        return memories