import sqlite3

c = sqlite3.connect("memory/jarvis_memory.db")

print("--- PERSONAL MEMORIES ---")

for x in c.execute("""
    SELECT id, content, active
    FROM memories
    WHERE category = 'personal_information'
    ORDER BY id
"""):
    print(x)

print("\n--- EMBEDDINGS 147-157 ---")

for x in c.execute("""
    SELECT memory_id
    FROM memory_embeddings
    WHERE memory_id BETWEEN 147 AND 157
    ORDER BY memory_id
"""):
    print(x)

print("\n--- MISSING EMBEDDINGS ---")

for x in c.execute("""
    SELECT id, content, active
    FROM memories
    WHERE category = 'personal_information'
      AND id NOT IN (
          SELECT memory_id
          FROM memory_embeddings
      )
    ORDER BY id
"""):
    print(x)

c.close()
