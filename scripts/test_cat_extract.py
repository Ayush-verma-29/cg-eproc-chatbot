import sys
sys.path.insert(0, 'backend')
from app.services.gem_scraper_service import MAXIMUM_TARGET_CATEGORIES
import re

q_lower = 'i want to buy 2 tractors for 10 lakhs budget'
q_tokens = [t.strip('?,.!') for t in q_lower.split() if len(t.strip('?,.!')) >= 2]
ignored_tokens = {'the', 'a', 'an', 'in', 'on', 'for', 'to', 'of', 'with', 'and', 'or', 'is', 'are', 'was', 'were', 'buy', 'want', 'procure', 'purchase', 'need', 'budget', 'cost', 'price', 'lakh', 'lakhs', 'rs', 'rupees', 'under', 'upto'}

matched_category = None
for cat_kw in MAXIMUM_TARGET_CATEGORIES:
    cat_lower = cat_kw.lower()
    for token in q_tokens:
        if token not in ignored_tokens:
            if token in cat_lower or cat_lower.rstrip('s') in token:
                matched_category = cat_kw
                break
    if matched_category:
        break

print("Matched Category from MAXIMUM_TARGET_CATEGORIES:", matched_category)

clean_q = re.sub(r'^(?:i\s+)?(?:want\s+)?(?:to\s+)?(?:buy\s+)?(?:procure\s+)?(?:purchase\s+)?(?:need\s+)?', '', q_lower, flags=re.IGNORECASE).strip()
clean_q = re.sub(r'\s*(?:upto|under|for|with|of|budget|cost|price|rupees|rs|lakh|lakhs|lac|lacs|₹|\d).*$', '', clean_q, flags=re.IGNORECASE).strip()
print("clean_q:", f'"{clean_q}"')
