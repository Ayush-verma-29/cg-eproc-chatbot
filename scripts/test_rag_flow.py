import sys
sys.path.insert(0, 'backend')
import re
from app.services.gem_catalog_db import gem_catalog_db

def extract_category_and_budget(q_lower: str):
    # 1. Target Quantity extraction
    qty_match = re.search(r'(\d+)\s*(?:units?|pcs?|nos?|pieces?|laptops?|desktops?|printers?|copiers?|chairs?|beds?|cameras?|pumps?|equipment|tractors?)?', q_lower, re.IGNORECASE)
    target_qty = int(qty_match.group(1)) if qty_match and qty_match.group(1).isdigit() else None

    # 2. Precision Budget extraction
    total_budget = None
    lakh_match = re.search(r'(\d+(?:\.\d+)?)\s*(lakh|lakhs|lac|lacs|crore|k|thousand)', q_lower, re.IGNORECASE)
    if lakh_match:
        val = float(lakh_match.group(1))
        unit = lakh_match.group(2).lower()
        if "lakh" in unit or "lac" in unit:
            total_budget = val * 100000.0
        elif "crore" in unit:
            total_budget = val * 10000000.0
        elif "k" in unit or "thousand" in unit:
            total_budget = val * 1000.0

    # 3. Product Noun Phrase extraction with word boundaries
    clean_q = re.sub(r'^(?:i\s+)?(?:want\s+)?(?:to\s+)?(?:buy\s+)?(?:procure\s+)?(?:purchase\s+)?(?:need\s+)?', '', q_lower, flags=re.IGNORECASE).strip()
    clean_q = re.sub(r'^\d+\s*(?:units?|pcs?|nos?|pieces?)?\s*', '', clean_q).strip()
    clean_q = re.sub(r'\s*\b(?:upto|under|for|with|of|budget|cost|price|rupees|rs|lakh|lakhs|lac|lacs|₹|\d)\b.*$', '', clean_q, flags=re.IGNORECASE).strip()
    
    if clean_q.endswith('s') and not clean_q.endswith('ss'):
        clean_q = clean_q[:-1]
        
    category = clean_q if len(clean_q) >= 3 else "laptop"
    return category, total_budget, target_qty

q1 = "i want to buy tractor"
cat1, b1, q1_num = extract_category_and_budget(q1)
print("Q1:", q1)
print(f"  Extracted Category: '{cat1}', Budget: {b1}, Qty: {q1_num}")
avail1 = gem_catalog_db.check_catalog_availability(cat1)
print(f"  Available on GeM: {avail1['available']}, Is Q2 Bid Only: {avail1.get('is_q2_bid_only')}")

print("-" * 60)

q2 = "i want to buy 2 tractors for 10 Lakhs budget"
cat2, b2, q2_num = extract_category_and_budget(q2)
print("Q2:", q2)
print(f"  Extracted Category: '{cat2}', Budget: {b2}, Qty: {q2_num}")
res2 = gem_catalog_db.find_products_in_budget(cat2, b2, q2_num)
print(f"  Catalog Available: {res2.get('catalog_available')}, Items: {len(res2.get('comparative_matrix', []))}")
for item in res2.get('comparative_matrix', []):
    print(f"    - {item['title']} | Unit Price: Rs.{item['unit_price']:,.0f} | Mode: {item['seller_type']}")
