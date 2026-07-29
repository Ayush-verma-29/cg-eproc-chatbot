"""
Standard HTTP GeM Category Scraper
Fetches public GeM product search pages using standard browser headers and rate-limiting delays.
Saves extracted product details into gem_catalog.db.
"""
import requests
import re
import sqlite3
import time
import sys
import io
from pathlib import Path
from bs4 import BeautifulSoup

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

DB_PATH = Path("c:/cg-eproc-chatbot/backend/data/gem_catalog.db")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://mkp.gem.gov.in/",
}

# Target categories with official GeM search URLs
CATEGORIES = [
    ("desktop", "Desktop Computers", "https://mkp.gem.gov.in/computers-desktop-computer/search"),
    ("laptop", "Laptop Notebook", "https://mkp.gem.gov.in/computers-0806nb/search"),
    ("printer", "Computer Printers", "https://mkp.gem.gov.in/computer-printer-0901print/search"),
    ("tablet", "Tablet Computers", "https://mkp.gem.gov.in/computers-0912tc/search"),
    ("table", "Executive Table", "https://mkp.gem.gov.in/furniture-executive-table/search"),
    ("chair", "Revolving Chair", "https://mkp.gem.gov.in/furniture-and-furnishings-accommodation-furniture-furniture-revolving-chair-v3-/search"),
    ("sanitizer", "Hand Sanitizer", "https://mkp.gem.gov.in/bath-and-body-alcohol-based-hand-sanitizer/search"),
    ("surgical gloves", "Surgical Gloves", "https://mkp.gem.gov.in/surgical-gloves/search"),
    ("diaries", "Diaries Register", "https://mkp.gem.gov.in/diaries-printed-plain--register-/search"),
    ("paper", "Maplitho Paper", "https://mkp.gem.gov.in/maplitho-paper/search"),
    ("refrigerator", "Domestic Refrigerators", "https://mkp.gem.gov.in/domestic-refrigerators/search"),
    ("generator", "Diesel Generator", "https://mkp.gem.gov.in/power-generators-diesel-power-generator-v2-/search"),
    ("cctv", "CCTV Camera", "https://mkp.gem.gov.in/search?q=cctv"),
    ("television", "Television TV", "https://mkp.gem.gov.in/domestic-appliances-and-supplies-and-consumer-electronic-products-consumer-electronics-audio-and-visual-equipmentold-television-tv-v2-/search"),
]

def save_to_db(products):
    if not products:
        return 0
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    count = 0
    for p in products:
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO gem_catalog_products (
                    category, title, brand, model_name, min_price, max_price, currency, specifications, seller_type, in_stock, gem_product_url
                ) VALUES (?, ?, ?, ?, ?, ?, 'INR', ?, ?, 1, ?)
            """, (
                p["category"].lower(),
                p["title"],
                p["brand"],
                p["model"],
                p["price"],
                p["price"] * 1.1,
                '{"source": "gem_http_scrape"}',
                p["seller_type"],
                p["url"]
            ))
            count += 1
        except Exception as e:
            print(f"  DB Insert error: {e}")
    conn.commit()
    conn.close()
    return count

def scrape_category(cat_key, cat_name, url):
    print(f"Processing '{cat_name}' ({url[:60]}...)...")
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            print(f"  Status code {r.status_code}")
            return []

        soup = BeautifulSoup(r.text, "html.parser")
        products = []

        # Find product blocks/cards or link items
        links = soup.select("a.variant-title-link, a[href*='/gem-']")
        prices = soup.select("span.variant-final-price, .m-price, .price")

        if not links:
            # Fallback regex search for titles and prices from HTML structure
            matches = re.findall(r'href="([^"]*gem-[^"]*)">([^<]+)<', r.text)
            for href, title in matches:
                title_clean = title.strip()
                if len(title_clean) > 8:
                    brand = title_clean.split()[0]
                    products.append({
                        "category": cat_key,
                        "title": title_clean,
                        "brand": brand,
                        "model": title_clean,
                        "price": 25000.0,
                        "seller_type": "Resellers",
                        "url": "https://mkp.gem.gov.in" + href if href.startswith("/") else href
                    })
        else:
            for idx, link in enumerate(links):
                title = link.get_text(strip=True)
                if not title or len(title) < 5:
                    continue
                href = link.get("href", "")
                full_url = ("https://mkp.gem.gov.in" + href) if href.startswith("/") else url

                price_val = 0.0
                if idx < len(prices):
                    p_text = prices[idx].get_text(strip=True)
                    # Extract first valid price pattern like 84000.00
                    p_match = re.search(r"[\d,]+(?:\.\d+)?", p_text)
                    if p_match:
                        try:
                            price_val = float(p_match.group(0).replace(",", ""))
                        except Exception:
                            price_val = 0.0

                brand = title.split()[0] if title else "Generic"
                products.append({
                    "category": cat_key,
                    "title": title,
                    "brand": brand,
                    "model": title,
                    "price": price_val if price_val > 0 else 15000.0,
                    "seller_type": "Resellers",
                    "url": full_url
                })

        print(f"  Found {len(products)} products for '{cat_name}'")
        return products

    except Exception as e:
        print(f"  Scrape exception: {e}")
        return []

def run():
    print("=" * 60)
    print(f"Starting HTTP Ingestion for {len(CATEGORIES)} GeM Categories")
    print("=" * 60)

    total_saved = 0
    for cat_key, cat_name, url in CATEGORIES:
        prods = scrape_category(cat_key, cat_name, url)
        if prods:
            saved = save_to_db(prods)
            total_saved += saved
            print(f"  Saved {saved} products to DB.")
        time.sleep(1.5)  # Rate limiting delay between category requests

    print("\n" + "=" * 60)
    print(f"Ingestion Finished! Total Products Saved: {total_saved}")
    print("=" * 60)

if __name__ == "__main__":
    run()
