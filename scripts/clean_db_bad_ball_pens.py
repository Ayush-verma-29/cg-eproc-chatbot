import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
c = conn.cursor()

# Delete mismatched coffee/foosball items tagged under ball pen / pen
c.execute("""
    DELETE FROM gem_catalog_products 
    WHERE category IN ('ball pen', 'pen', 'pens', 'gel pen') 
    AND (title LIKE '%coffee%' OR title LIKE '%foosball%' OR title LIKE '%dispens%' OR title LIKE '%soccer%')
""")

deleted = c.rowcount
conn.commit()
print(f"Deleted {deleted} mismatched coffee/foosball products tagged under pens!")
conn.close()
