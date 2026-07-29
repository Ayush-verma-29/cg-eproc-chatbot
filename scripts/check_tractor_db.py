import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()
c.execute("SELECT title, brand, min_price, gem_product_url FROM gem_catalog_products WHERE category LIKE '%tractor%' OR title LIKE '%tractor%'")
rows = c.fetchall()
print(f"Found {len(rows)} tractor-related entries in DB:")
for r in rows:
    print(f"Title: {r[0]}")
    print(f"Brand: {r[1]}")
    print(f"Price: Rs.{r[2]:,.0f}")
    print(f"URL: {r[3]}")
    print("-" * 50)
conn.close()
