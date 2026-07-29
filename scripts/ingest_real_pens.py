import requests, json, sqlite3

DB_PATH = "backend/data/gem_catalog.db"
URL = "https://mkp.gem.gov.in/office-equipment-and-accessories-and-supplies-office-supply-writing-instruments-writing-pens/search.json?sort_by=unit_listing_price&sort_order=asc&page=1"
LIVE_CAT_URL = "https://mkp.gem.gov.in/office-equipment-and-accessories-and-supplies-office-supply-writing-instruments-writing-pens/search#/?q=pen"

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Referer": "https://mkp.gem.gov.in/"
}

r = requests.get(URL, headers=headers)
if r.status_code == 200:
    data = r.json()
    catalogs = data.get("catalogs", [])
    print(f"Fetched {len(catalogs)} real pens from GeM API.")
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute("DELETE FROM gem_catalog_products WHERE category IN ('pen', 'pens', 'ball pen', 'gel pen')")
    
    inserted = 0
    for item in catalogs:
        title = item.get("title", "")
        brand = item.get("brand", "OEM")
        item_id = item.get("id", "")
        url_parts = item.get("url", [])
        raw_price = item.get("min_price")
        min_p = float(raw_price) if raw_price else 10.0
        if not title:
            continue
            
        if isinstance(url_parts, list) and len(url_parts) >= 3:
            path = "/".join(url_parts)
            variant_url = f"https://mkp.gem.gov.in/{path}#variant_id={item_id}"
        elif isinstance(url_parts, str) and url_parts:
            variant_url = f"https://mkp.gem.gov.in/{url_parts}#variant_id={item_id}"
        else:
            variant_url = f"https://mkp.gem.gov.in/search?q={title}"
        
        c.execute("""
            INSERT OR REPLACE INTO gem_catalog_products 
            (category, title, brand, model_name, min_price, max_price, currency, specifications, seller_type, in_stock, gem_product_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "pen",
            title,
            brand,
            title,
            min_p if min_p > 0 else 10.0,
            min_p if min_p > 0 else 10.0,
            "INR",
            json.dumps({"source": "gem_live_api_writing_pens", "mode": "L1 Direct Purchase"}),
            "OEM",
            1,
            variant_url
        ))
        inserted += 1
        
    conn.commit()
    print(f"Successfully inserted {inserted} real pens into gem_catalog.db!")
    conn.close()
