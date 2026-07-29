import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
GeM API Discovery:
1. Call browse_nodes/autocomplete directly (no browser needed - it's public!)
2. Parse browse_node_url + browse_node_id from response
3. Use node URL to call the product listing API
4. Find the correct product listing endpoint URL
"""

import requests
import json
import time

BASE = "https://mkp.gem.gov.in"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en;q=0.9",
    "Referer": "https://mkp.gem.gov.in/",
    "Origin": "https://mkp.gem.gov.in",
}

def autocomplete(term):
    url = f"{BASE}/browse_nodes/autocomplete?term={term}&product_search=true&browse_node=home"
    r = requests.get(url, headers=HEADERS, timeout=15)
    print(f"[AUTO] status={r.status_code} url={url[:80]}")
    if r.status_code == 200:
        data = r.json()
        print(f"[AUTO] {len(data)} suggestions:")
        for item in data[:5]:
            print(f"  id={item.get('browse_node_id')}")
            print(f"  url={item.get('browse_node_url')}")
            print(f"  name={item.get('browse_node_display_name')}")
            print()
        return data
    return []

def try_product_apis(browse_node_url, browse_node_id):
    """Try various product listing API patterns."""
    endpoints = [
        # Pattern 1: /search.json or /search?format=json
        f"{BASE}/{browse_node_url}/search.json?sort_by=unit_listing_price&sort_order=asc&page=1",
        # Pattern 2: Direct product list with node in query
        f"{BASE}/products?browse_node_url={browse_node_url}&sort_by=unit_listing_price&sort_order=asc",
        f"{BASE}/products.json?browse_node_url={browse_node_url}&sort_by=unit_listing_price&sort_order=asc",
        # Pattern 3: node_code_data (seen in earlier scraping)
        f"{BASE}/node_code_data?browse_node_id={browse_node_id}&sort_by=unit_listing_price&sort_order=asc",
        f"{BASE}/products/node_code_data?node_id={browse_node_id}&page=1",
        # Pattern 4: search API
        f"{BASE}/search?browse_node_id={browse_node_id}&sort_by=unit_listing_price&sort_order=asc&format=json",
        f"{BASE}/api/search?browse_node_id={browse_node_id}&sort_by=unit_listing_price",
        # Pattern 5: catalog
        f"{BASE}/catalog/products?browse_node_url={browse_node_url}&sort=price_asc",
    ]
    for ep in endpoints:
        try:
            r = requests.get(ep, headers=HEADERS, timeout=10, allow_redirects=True)
            ct = r.headers.get("content-type", "")
            print(f"  [{r.status_code}] ({ct[:30]}) {ep[:90]}")
            if r.status_code == 200 and "json" in ct:
                try:
                    data = r.json()
                    print(f"    >>> JSON FOUND! Keys: {list(data.keys()) if isinstance(data, dict) else f'list[{len(data)}]'}")
                    print(f"    >>> First 400 chars: {json.dumps(data, ensure_ascii=False)[:400]}")
                except Exception:
                    pass
            time.sleep(1)
        except Exception as ex:
            print(f"  [ERR] {ex}")

# Step 1: get autocomplete for laptops
print("="*65)
print("Step 1: Testing autocomplete API (no browser needed)")
print("="*65)
suggestions = autocomplete("laptop notebook")
time.sleep(2)

# Step 2: find the right browse node for laptops
print("\nStep 2: Looking for 'High End Laptop Notebook' node...")
laptop_node = None
for s in suggestions:
    name = s.get("browse_node_display_name","").lower()
    bn = s.get("bn_name","").lower()
    if "laptop" in name and ("high end" in name or "notebook" in name or "laptop" in bn):
        laptop_node = s
        print(f"  [MATCH] {s.get('browse_node_display_name')}")
        print(f"          ID: {s.get('browse_node_id')}")
        print(f"          URL: {s.get('browse_node_url')}")
        break
if not laptop_node and suggestions:
    laptop_node = suggestions[0]
    print(f"  [FIRST] Using first suggestion: {laptop_node.get('browse_node_display_name')}")

# Step 3: try product listing APIs
if laptop_node:
    bnu = laptop_node.get("browse_node_url","")
    bni = laptop_node.get("browse_node_id","")
    print(f"\nStep 3: Testing product listing APIs for node '{bnu[:60]}'")
    print("-"*65)
    try_product_apis(bnu, bni)

# Step 4: Also try calling the browse_nodes API with a known URL
print("\n\nStep 4: Try known browse node URL for High End Laptop Notebook")
known_url = "computers-high-end-laptop-notebook"
known_id_guess = "home_info_comp_comp_hi86310775"  # guessed from truncated output
print(f"  Testing with known URL: {known_url}")
try_product_apis(known_url, known_id_guess)
