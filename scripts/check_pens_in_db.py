import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()
c.execute("SELECT id, category, title, min_price, gem_product_url FROM gem_catalog_products WHERE category = 'pen' LIMIT 10")
rows = c.fetchall()
print(f"Pens in DB: {len(rows)}")
for r in rows:
    print(" ", r)
conn.close()
