import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()

c.execute("SELECT COUNT(*) FROM gem_catalog_products")
total_prods = c.fetchone()[0]

c.execute("SELECT COUNT(DISTINCT category) FROM gem_catalog_products")
total_cats = c.fetchone()[0]

c.execute("SELECT COUNT(*) FROM gem_catalog_products WHERE seller_type LIKE '%Bid Only%'")
q2_prods = c.fetchone()[0]

c.execute("SELECT COUNT(*) FROM gem_catalog_products WHERE seller_type NOT LIKE '%Bid Only%'")
l1_prods = c.fetchone()[0]

print("=" * 60)
print("DATABASE LIVE STATUS REPORT")
print("=" * 60)
print(f"Total Products in DB  : {total_prods}")
print(f"Total Categories in DB: {total_cats}")
print(f"L1 Direct Buyable     : {l1_prods} products")
print(f"Q2 Bid-Only Tagged    : {q2_prods} products")
print("=" * 60)

c.execute("SELECT category, COUNT(*), min_price, seller_type FROM gem_catalog_products WHERE seller_type LIKE '%Bid Only%' GROUP BY category LIMIT 10")
q2_rows = c.fetchall()
if q2_rows:
    print("\nSample Q2 Bid-Only Categories in DB:")
    for r in q2_rows:
        print(f"  • {r[0]:<28} | Base Price: Rs.{r[2]:,.0f} | Tag: {r[3]}")
print("=" * 60)
conn.close()
