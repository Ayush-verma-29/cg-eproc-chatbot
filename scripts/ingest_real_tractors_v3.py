import requests, json, sqlite3

DB_PATH = "backend/data/gem_catalog.db"
URL = "https://mkp.gem.gov.in/vehicles-and-their-accessories-and-components-motor-vehicles-specialized-and-recreational-vehicles-tractors-v3-/search.json?sort_by=unit_listing_price&sort_order=asc&page=1"

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
    "Referer": "https://mkp.gem.gov.in/"
}

r = requests.get(URL, headers=headers)
if r.status_code == 200:
    data = r.json()
    catalogs = data.get("catalogs", [])
    print(f"Fetched {len(catalogs)} real tractors from GeM API.")
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute("DELETE FROM gem_catalog_products WHERE category = 'tractor'")
    
    inserted = 0
    for item in catalogs:
        title = item.get("title", "")
        brand = item.get("brand", "OEM")
        item_id = item.get("id", "")
        url_parts = item.get("url", [])
        if not title:
            continue
            
        # Construct exact product variant URL as seen in browser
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
            "tractor",
            title,
            brand,
            title,
            1.0,
            1.0,
            "INR",
            json.dumps({"source": "gem_live_api_tractors_v3", "mode": "Q2 Bid Only", "variant_id": item_id}),
            "Bid Only (Q2)",
            1,
            variant_url
        ))
        inserted += 1
        
    conn.commit()
    print(f"Successfully inserted {inserted} tractors with exact variant URLs!")
    conn.close()
