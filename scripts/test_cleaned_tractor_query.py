import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()

category = "tractor"
clean_cat = category.lower().strip()
words = [w.strip("?,.!") for w in clean_cat.split() if len(w.strip("?,.!")) >= 3]
keywords = [w.rstrip("s") for w in words if w.rstrip("s") not in {"item", "items", "equipment", "product", "products", "good", "goods", "want", "purchase", "procure"}]

query_conds = ["category = ?", "(category LIKE ? AND category NOT LIKE '%contractor%')", "(title LIKE ? AND title NOT LIKE '%contractor%')"]
params = [clean_cat, f"%{clean_cat.rstrip('s')}%", f"%{clean_cat.rstrip('s')}%"]

sql = f"SELECT id, category, title, brand, min_price, seller_type FROM gem_catalog_products WHERE ({' OR '.join(query_conds)}) AND in_stock = 1 AND min_price > 0 AND (brand IS NULL OR brand NOT LIKE '%contractor%') ORDER BY min_price ASC LIMIT 10"
c.execute(sql, params)
rows = c.fetchall()

print(f"Cleaned Tractor Query returned {len(rows)} products:")
for r in rows:
    print(f"ID: {r[0]} | Cat: {r[1]} | Brand: {r[3]} | Title: {r[2]} | Price: Rs.{r[4]} | SellerType: {r[5]}")

conn.close()
