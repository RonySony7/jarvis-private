import sqlite3
from datetime import datetime


class MemoryCategory:
    GENERAL = "general"
    PREFERENCE = "preference"
    PERSONAL_INFORMATION = "personal_information"
    TEST = "test"


class MemoryManager:

    def __init__(self, database_path="memory/jarvis_memory.db"):
        self.database_path = database_path
        self._initialize_database()

    # =========================================================
    # DATABASE CONNECTION
    # =========================================================

    def _connect(self):
        return sqlite3.connect(self.database_path)

    # =========================================================
    # VALIDATION
    # =========================================================

    def _validate_memory(self, content, category):

        if not isinstance(content, str) or not content.strip():
            raise ValueError(
                "Memory content must be a non-empty string."
            )

        if not isinstance(category, str) or not category.strip():
            raise ValueError(
                "Memory category must be a non-empty string."
            )

    # =========================================================
    # DATABASE INITIALIZATION
    # =========================================================

    def _initialize_database(self):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                category TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # -----------------------------------------------------
        # Add active column if it does not already exist.
        # This safely upgrades the existing database.
        # -----------------------------------------------------

        cursor.execute("""
            PRAGMA table_info(memories)
        """)

        columns = [
            row[1]
            for row in cursor.fetchall()
        ]

        if "active" not in columns:

            cursor.execute("""
                ALTER TABLE memories
                ADD COLUMN active INTEGER NOT NULL DEFAULT 1
            """)

        connection.commit()
        connection.close()

    # =========================================================
    # SAVE MEMORY
    # =========================================================

    def save_memory(self, content, category):

        self._validate_memory(
            content,
            category
        )

        connection = self._connect()
        cursor = connection.cursor()

        created_at = datetime.now().isoformat(
            timespec="seconds"
        )

        cursor.execute(
            """
            INSERT INTO memories
            (
                content,
                category,
                created_at,
                active
            )
            VALUES (?, ?, ?, 1)
            """,
            (
                content,
                category,
                created_at
            )
        )

        memory_id = cursor.lastrowid

        connection.commit()
        connection.close()

        return memory_id

    # =========================================================
    # UPDATE MEMORY
    # =========================================================

    def update_memory(
        self,
        memory_id,
        content,
        category
    ):

        self._validate_memory(
            content,
            category
        )

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE memories
            SET
                content = ?,
                category = ?,
                active = 1
            WHERE id = ?
            """,
            (
                content,
                category,
                memory_id
            )
        )

        updated = cursor.rowcount > 0

        connection.commit()
        connection.close()

        return updated

    # =========================================================
    # DEACTIVATE MEMORY
    # =========================================================

    def deactivate_memory(self, memory_id):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE memories
            SET active = 0
            WHERE id = ?
            """,
            (memory_id,)
        )

        deactivated = cursor.rowcount > 0

        connection.commit()
        connection.close()

        return deactivated

    # =========================================================
    # ACTIVATE MEMORY
    # =========================================================

    def activate_memory(self, memory_id):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            UPDATE memories
            SET active = 1
            WHERE id = ?
            """,
            (memory_id,)
        )

        activated = cursor.rowcount > 0

        connection.commit()
        connection.close()

        return activated

    # =========================================================
    # GET ALL MEMORIES
    # =========================================================

    def get_memories(self):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                id,
                content,
                category,
                created_at
            FROM memories
            WHERE active = 1
            ORDER BY id
            """
        )

        memories = cursor.fetchall()

        connection.close()

        return memories

    # =========================================================
    # GET ALL MEMORIES INCLUDING INACTIVE
    # =========================================================

    def get_all_memories(self):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                id,
                content,
                category,
                created_at,
                active
            FROM memories
            ORDER BY id
            """
        )

        memories = cursor.fetchall()

        connection.close()

        return memories

    # =========================================================
    # GET MEMORIES BY CATEGORY
    # =========================================================

    def get_memories_by_category(self, category):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                id,
                content,
                category,
                created_at
            FROM memories
            WHERE category = ?
              AND active = 1
            ORDER BY id
            """,
            (category,)
        )

        memories = cursor.fetchall()

        connection.close()

        return memories

    # =========================================================
    # GET ALL MEMORIES BY CATEGORY INCLUDING INACTIVE
    # =========================================================

    def get_all_memories_by_category(self, category):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                id,
                content,
                category,
                created_at,
                active
            FROM memories
            WHERE category = ?
            ORDER BY id
            """,
            (category,)
        )

        memories = cursor.fetchall()

        connection.close()

        return memories

    # =========================================================
    # SEARCH ACTIVE MEMORIES
    # =========================================================

    def search_memories(self, keyword):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                id,
                content,
                category,
                created_at
            FROM memories
            WHERE content LIKE ?
              AND active = 1
            ORDER BY id
            """,
            (f"%{keyword}%",)
        )

        memories = cursor.fetchall()

        connection.close()

        return memories

    # =========================================================
    # SEARCH ALL MEMORIES
    # =========================================================

    def search_all_memories(self, keyword):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT
                id,
                content,
                category,
                created_at,
                active
            FROM memories
            WHERE content LIKE ?
            ORDER BY id
            """,
            (f"%{keyword}%",)
        )

        memories = cursor.fetchall()

        connection.close()

        return memories

    # =========================================================
    # DELETE MEMORY
    # =========================================================

    def delete_memory(self, memory_id):

        connection = self._connect()
        cursor = connection.cursor()

        cursor.execute(
            """
            DELETE FROM memories
            WHERE id = ?
            """,
            (memory_id,)
        )

        deleted = cursor.rowcount > 0

        connection.commit()
        connection.close()

        return deleted