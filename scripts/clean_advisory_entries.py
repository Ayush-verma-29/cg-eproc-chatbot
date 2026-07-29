import sqlite3
from pathlib import Path

DB_PATH = Path("c:/cg-eproc-chatbot/backend/data/gem_catalog.db")

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

cursor.execute("DELETE FROM gem_catalog_products WHERE title LIKE '%Click%' OR brand LIKE '%Click%'")
print(f"Removed {cursor.rowcount} erroneous advisory link entries.")

conn.commit()

# Print current database summary
cursor.execute("SELECT category, COUNT(*) FROM gem_catalog_products GROUP BY category ORDER BY category")
rows = cursor.fetchall()
print("\n=== CURRENT DATABASE CATEGORY BREAKDOWN ===")
for cat, count in rows:
    print(f"  {cat:<25}: {count} products")

conn.close()
