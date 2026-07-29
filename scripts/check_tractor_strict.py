import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()

c.execute("SELECT id, category, title, brand, min_price, seller_type FROM gem_catalog_products WHERE category = 'tractor' OR category LIKE '%tractor%' OR title LIKE '%tractor%'")
rows = c.fetchall()
print(f"Found {len(rows)} strict tractor rows:")
for r in rows:
    print(f"ID: {r[0]} | Cat: {r[1]} | Brand: {r[3]} | Title: {r[2]} | Price: Rs.{r[4]} | SellerType: {r[5]}")
conn.close()
