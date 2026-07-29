"""
Universal Category Search Engine for GeM Catalog DB.

This replaces the fragile LIKE substring matching with a multi-strategy
exact-word-boundary SQL query system that works correctly for:
- Short keywords (pen, fan, bus, cab, van) → never match dispensers, cabinet, etc.
- Multi-word phrases (ball pen, diesel generator) → word-boundary matching
- Long keywords (laptops, tractor) → standard LIKE with stemming
"""

import re
from typing import Tuple, List


def make_universal_category_sql(category: str) -> Tuple[str, list, str]:
    """
    Build a robust SQL query + params that finds the right products for ANY category keyword.
    
    Returns: (sql_where_fragment, params, normalized_category)
    
    Strategy:
    1. Normalize the input category
    2. For exact DB category match → always include
    3. For short words (≤ 5 chars): strict word-boundary matching in title
    4. For multi-word: match each key word at boundaries
    5. Always exclude known noisy words (dispenser, foosball, etc.)
    """
    
    EXCLUDE_WORDS = {
        "dispenser", "dispensing", "foosball", "soccer", "contractor",
        "independent", "openable", "suspension", "expensive", "component",
        "dependent", "attendant", "superintendent"
    }
    
    # Stopwords that should not be used as search tokens
    SEARCH_STOPWORDS = {
        "office", "system", "equipment", "with", "from", "have",
        "want", "type", "unit", "units", "item", "items", "product",
        "products", "good", "goods", "buy", "procure", "purchase",
        "need", "require", "budget", "cost", "price", "lakh", "lakhs",
        "rupees", "the", "for", "and", "per", "any", "all"
    }
    
    clean_cat = category.lower().strip()
    
    # Normalize plural → singular stem for matching
    cat_stem = clean_cat.rstrip('s') if clean_cat.endswith('s') and not clean_cat.endswith('ss') else clean_cat
    
    # Extract individual meaningful tokens from the category phrase
    tokens = [w for w in re.findall(r'[a-zA-Z]{2,}', clean_cat)
              if w not in SEARCH_STOPWORDS and w not in EXCLUDE_WORDS]
    token_stems = [t.rstrip('s') if t.endswith('s') else t for t in tokens]
    
    # Build conditions
    conds = []
    params = []
    
    # 1. Exact category match (always)
    conds.append("category = ?")
    params.append(clean_cat)
    
    # 2. Pluralized category
    conds.append("category = ?")
    params.append(clean_cat + 's')
    
    # 3. Singularized category 
    if cat_stem != clean_cat:
        conds.append("category = ?")
        params.append(cat_stem)
    
    # 4. Category LIKE match (loose, but only for long tokens)
    for tok in token_stems:
        if len(tok) >= 5:  # Only long tokens for LIKE
            conds.append("(category LIKE ? AND category NOT LIKE ? AND category NOT LIKE ?)")
            params.extend([f"%{tok}%", "%contractor%", "%dispenser%"])
    
    # 5. Title word-boundary matches for each token
    for tok in tokens:
        tok_stem = tok.rstrip('s') if tok.endswith('s') else tok
        
        if len(tok) <= 4:
            # STRICT word-boundary matching for short words
            # Match: "pen" at start, "... pen ..." in middle, "... pen" at end
            # Never matches: "dispenser", "openable", "components"
            conds.append("(title LIKE ? OR title LIKE ? OR title LIKE ?)")
            params.extend([
                f"{tok} %",       # starts with word
                f"% {tok} %",     # word in middle
                f"% {tok}"        # ends with word
            ])
            if tok_stem != tok:
                conds.append("(title LIKE ? OR title LIKE ? OR title LIKE ?)")
                params.extend([
                    f"{tok_stem} %",
                    f"% {tok_stem} %",
                    f"% {tok_stem}"
                ])
        else:
            # For longer tokens, LIKE is safe enough
            conds.append("(title LIKE ? AND title NOT LIKE ? AND title NOT LIKE ?)")
            params.extend([f"%{tok_stem}%", "%dispenser%", "%foosball%"])
    
    # Build the exclude filter for common noisy patterns
    noise_excludes = " AND title NOT LIKE '%foosball%' AND title NOT LIKE '%dispensing machine%' AND title NOT LIKE '%sanitizer sprayer%'"
    
    sql_fragment = f"({' OR '.join(conds)}) AND in_stock = 1 AND min_price >= 0{noise_excludes}"
    
    return sql_fragment, params, clean_cat


def extract_product_noun(query: str, matched_category: str) -> str:
    """
    From the query, extract the actual product noun (e.g. 'pen', 'tractor', 'laptop').
    This is what gets passed to the DB search.
    Priority: exact query noun > matched_category
    """
    q_lower = query.lower()
    
    # Strip action phrases
    clean_q = re.sub(
        r'^(?:i\s+)?(?:am\s+)?(?:looking\s+)?(?:seeking\s+)?(?:interested\s+in\s+)?'
        r'(?:planning\s+to\s+)?(?:wishing\s+)?(?:wish\s+)?(?:want\s+to\s+)?'
        r'(?:to\s+)?(?:invest\s+)?(?:acquire\s+)?(?:buy\s+)?(?:procure\s+)?'
        r'(?:purchase\s+)?(?:need\s+)?',
        '',
        q_lower,
        flags=re.IGNORECASE
    ).strip()
    
    # Strip leading number + unit
    clean_q = re.sub(r'^\d[\d,]*\s*(?:units?|pcs?|nos?|pieces?)?\s*', '', clean_q).strip()
    
    # Strip trailing budget phrases
    clean_q = re.sub(
        r'\s*\b(?:upto|under|for|with|of|within|budget|cost|price|rupees|rs|lakh|lakhs|lac|lacs|crore|₹|\d).*$',
        '',
        clean_q,
        flags=re.IGNORECASE
    ).strip()
    
    # Remove trailing punctuation
    clean_q = clean_q.strip('?,.! ')
    
    # If clean_q is empty or too generic, fall back to matched_category
    GENERIC_WORDS = {"item", "items", "equipment", "product", "products", "things", "stuff", "goods"}
    
    if not clean_q or clean_q in GENERIC_WORDS:
        return matched_category
    
    # If the clean_q is a single short word, use it directly (best precision)
    if len(clean_q.split()) == 1:
        return clean_q
    
    # For multi-word, try to match against MAXIMUM_TARGET_CATEGORIES
    # (caller should do this) - just return the clean phrase
    return clean_q
