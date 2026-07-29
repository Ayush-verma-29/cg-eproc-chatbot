import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()
c.execute("SELECT id, category, title, min_price FROM gem_catalog_products WHERE title LIKE '%coffee%' OR title LIKE '%foosball%'")
rows = c.fetchall()
print(f"Coffee/Foosball rows: {len(rows)}")
for r in rows:
    print(" ", r)
conn.close()
