import sqlite3

conn = sqlite3.connect("backend/data/gem_catalog.db")
cursor = conn.cursor()

cursor.execute("SELECT category, brand, title, min_price FROM gem_catalog_products WHERE category LIKE '%laptop%' ORDER BY min_price ASC")
print("=== VERIFIED LAPTOP DATABASE ENTRIES ===")
for r in cursor.fetchall():
    print(f"Category: {r[0]:<16} | Brand: {r[1]:<6} | Title: {r[2]:<50} | Price: Rs. {r[3]:,.2f}")

conn.close()
