import requests
import json
import time

BASE = "https://mkp.gem.gov.in"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.7871.182 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}

NEW_SEARCH_TERMS = [
    # Electronics & IT
    ("bar code scanner", "barcode scanner"),
    ("thermal printer", "thermal receipt printer"),
    ("pos machine", "pos terminal"),
    ("lamination machine", "lamination machine"),
    ("binding machine", "spiral binding machine"),
    ("public address system", "pa system amplifier"),
    ("speaker system", "audio speaker"),
    ("digital board", "smart board interactive"),
    ("kiosk", "touch screen kiosk"),
    ("voltage stabilizer", "servo voltage stabilizer"),
    ("air cooler", "desert air cooler"),
    ("air purifier", "air purifier filter"),
    ("tea coffee machine", "tea coffee vending machine"),
    
    # Medical & Lab
    ("ecg machine", "ecg machine"),
    ("patient monitor", "multi parameter patient monitor"),
    ("defibrillator", "biphasic defibrillator"),
    ("suction machine", "medical suction apparatus"),
    ("syringe pump", "infusion syringe pump"),
    ("icu bed", "icu bed motorized"),
    ("x-ray machine", "digital x ray machine"),
    
    # Office & Supplies
    ("ball pen", "ball point pen"),
    ("whiteboard marker", "whiteboard marker pen"),
    ("file folder", "office file folder"),
    ("sticky notes", "sticky memo pad"),
    ("tissue paper", "tissue paper box"),
    ("handwash", "liquid hand wash"),
    ("cleaning mop", "floor cleaning mop"),
    
    # Electrical & Power
    ("electric motor", "three phase electric motor"),
    ("solar water heater", "solar water heating system"),
    ("solar pump", "solar water pump"),
    ("servo stabilizer", "servo stabilizer"),
    ("monoblock pump", "monoblock water pump"),
    
    # Safety, Security & Industrial
    ("reflective jacket", "safety reflective jacket"),
    ("raincoat", "waterproof raincoat"),
    ("gum boots", "safety gum boots"),
    ("fire hose", "fire hose pipe"),
    ("boom barrier", "automatic boom barrier"),
    ("fogging machine", "thermal fogging machine"),
    ("lawn mower", "lawn mower machine"),
    ("brush cutter", "brush cutter agriculture"),
    
    # Retry failed ones with simpler queries
    ("wifi router retry", "wireless router"),
    ("scanner retry", "scanner"),
    ("pen drive retry", "pen drive"),
    ("solar panel retry", "solar panel"),
    ("inverter battery retry", "tubular battery"),
    ("transformer retry", "transformer"),
    ("intercom retry", "video door phone"),
    ("gloves retry", "examination gloves"),
    ("oxygen retry", "oxygen cylinder"),
    ("register retry", "office register"),
    ("gps retry", "gps receiver"),
    ("bedsheet retry", "bed sheet"),
]

print(f"Testing {len(NEW_SEARCH_TERMS)} new category queries via GeM Autocomplete API...")
results = {}

for cat_name, query in NEW_SEARCH_TERMS:
    url = f"{BASE}/browse_nodes/autocomplete?term={requests.utils.quote(query)}&product_search=true&browse_node=home"
    try:
        r = requests.get(url, headers=HEADERS, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if data and isinstance(data, list):
                bn_url = data[0].get("browse_node_url")
                bn_name = data[0].get("bn_name", data[0].get("browse_node_display_name"))
                results[cat_name] = (query, bn_url, bn_name)
                print(f"  [OK] {cat_name:<25} -> URL: {bn_url[:50]}")
            else:
                print(f"  [EMPTY] {cat_name:<25} -> query '{query}' returned no nodes")
        else:
            print(f"  [ERR {r.status_code}] {cat_name:<25}")
    except Exception as ex:
        print(f"  [EXC] {cat_name:<25}: {ex}")
    time.sleep(0.5)

print(f"\nSuccessfully resolved {len(results)} / {len(NEW_SEARCH_TERMS)} new categories!")
with open("scripts/resolved_new_cats.json", "w") as f:
    json.dump(results, f, indent=2)
