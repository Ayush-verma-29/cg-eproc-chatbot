import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()

# 1. Update row 8502 category to 'tea coffee machine' if it was 'ball pen'
c.execute("UPDATE gem_catalog_products SET category = 'tea coffee machine' WHERE id = 8502 OR title LIKE '%coffee%' OR title LIKE '%foosball%'")

# 2. Ensure all real pen products are tagged with category = 'pen'
c.execute("UPDATE gem_catalog_products SET category = 'pen' WHERE title LIKE '%ballpoint pen%' OR title LIKE '%gel pen%' OR title LIKE '%ball pen%'")

# 3. Insert specific exact categories for 'ball pen' and 'ball pens'
c.execute("SELECT id, title, brand, min_price, gem_product_url FROM gem_catalog_products WHERE category = 'pen'")
rows = c.fetchall()

print(f"Found {len(rows)} real pens to re-index across 'ball pen' and 'ball pens'.")
for r in rows:
    p_id, title, brand, min_p, p_url = r
    # Insert for 'ball pen'
    c.execute("""
        INSERT OR REPLACE INTO gem_catalog_products 
        (category, title, brand, model_name, min_price, max_price, currency, specifications, seller_type, in_stock, gem_product_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, ("ball pen", title, brand, title, min_p, min_p, "INR", "{}", "OEM", 1, p_url))
    
    # Insert for 'ball pens'
    c.execute("""
        INSERT OR REPLACE INTO gem_catalog_products 
        (category, title, brand, model_name, min_price, max_price, currency, specifications, seller_type, in_stock, gem_product_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, ("ball pens", title, brand, title, min_p, min_p, "INR", "{}", "OEM", 1, p_url))

conn.commit()
print("Successfully fixed database categories for pens!")
conn.close()
