import sqlite3

conn = sqlite3.connect('backend/data/gem_catalog.db')
cursor = conn.cursor()

# 1. Test current naive query for 'pen'
cursor.execute("SELECT id, category, title FROM gem_catalog_products WHERE title LIKE '%pen%' OR category LIKE '%pen%' LIMIT 10")
rows_old = cursor.fetchall()
print("OLD Naive Query for 'pen' returned:")
for r in rows_old:
    print(" ", r)

# 2. Check if 'ballpen' or 'pen' exists in database
cursor.execute("SELECT DISTINCT category FROM gem_catalog_products WHERE category LIKE '%pen%' OR category LIKE '%stationery%' OR category LIKE '%office%'")
print("\nCategories containing pen/stationery/office:")
for r in cursor.fetchall():
    print(" ", r)

conn.close()
