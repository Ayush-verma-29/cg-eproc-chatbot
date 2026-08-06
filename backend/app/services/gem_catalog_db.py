# backend/app/services/gem_catalog_db.py
import re
import sqlite3
import json
import urllib.parse
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from app.core.config import settings

# ─────────────────────────────────────────────────────────────────────────────
# UNIVERSAL CATEGORY SQL BUILDER
# Replaces all fragile LIKE substring matching with word-boundary-safe queries.
# Works correctly for short words (pen, fan, bus) AND long words (laptops, tractor).
# ─────────────────────────────────────────────────────────────────────────────

_NOISE_EXCLUDE_TITLES = [
    "dispenser", "dispensing", "foosball", "sanitizer sprayer",
    "soccer table", "contractor", "openable", "suspension bridge",
    "pulley", "bearing", "manikin", "belt for", "parts for"
]


_SEARCH_STOPWORDS = {
    "office", "system", "equipment", "with", "from", "have", "want", "type",
    "unit", "units", "item", "items", "product", "products", "good", "goods",
    "buy", "procure", "purchase", "need", "require", "budget", "cost", "price",
    "lakh", "lakhs", "rupees", "the", "for", "and", "per", "any", "all",
    "hamare", "humare", "hum", "humein", "hamen", "naya", "naye", "nayi", "aapke",
    "chahiye", "kaise", "kaha", "kahan", "start", "karna", "process", "shuru",
    "shuruaat", "ko", "se", "par", "mein", "me", "batao", "kya", "hai", "hain"
}

# Known categories with direct GeM browse URLs (add more as needed)
_GEM_DIRECT_URLS = {
    "tractor": "https://mkp.gem.gov.in/vehicles-and-their-accessories-and-components-motor-vehicles-specialized-and-recreational-vehicles-tractors-v3-/search#/?q=tractor",
    "tractors": "https://mkp.gem.gov.in/vehicles-and-their-accessories-and-components-motor-vehicles-specialized-and-recreational-vehicles-tractors-v3-/search#/?q=tractor",
    "pen": "https://mkp.gem.gov.in/office-equipment-and-accessories-and-supplies-office-supply-writing-instruments-writing-pens/search#/?q=pen",
    "pens": "https://mkp.gem.gov.in/office-equipment-and-accessories-and-supplies-office-supply-writing-instruments-writing-pens/search#/?q=pen",
    "ball pen": "https://mkp.gem.gov.in/office-equipment-and-accessories-and-supplies-office-supply-writing-instruments-writing-pens/search#/?q=pen",
    "ball pens": "https://mkp.gem.gov.in/office-equipment-and-accessories-and-supplies-office-supply-writing-instruments-writing-pens/search#/?q=pen",
    "gel pen": "https://mkp.gem.gov.in/office-equipment-and-accessories-and-supplies-office-supply-writing-instruments-writing-pens/search#/?q=pen",
    "laptop": "https://mkp.gem.gov.in/laptops/search#/?q=laptop",
    "laptops": "https://mkp.gem.gov.in/laptops/search#/?q=laptop",
}


def _build_category_sql(category: str, limit: int = 15) -> Tuple[str, list]:
    """
    Build a universal, word-boundary-safe SQL query for ANY category keyword.
    
    Key invariant: a short word like 'pen' NEVER matches 'dispenser', 'openable',
    'components', etc. because we use full-word boundary matching, not LIKE '%pen%'.
    """
    clean_cat = category.lower().strip()
    cat_stem = clean_cat.rstrip('s') if (clean_cat.endswith('s') and not clean_cat.endswith('ss')) else clean_cat
    
    # Extract tokens from category phrase, skip stopwords
    tokens = [w for w in re.findall(r'[a-zA-Z]{2,}', clean_cat) if w not in _SEARCH_STOPWORDS]
    
    conds = []
    params = []
    
    # 1. Always: exact category match
    conds.append("category = ?")
    params.append(clean_cat)
    
    # 2. Pluralized category
    if not clean_cat.endswith('s'):
        conds.append("category = ?")
        params.append(clean_cat + 's')
    
    # 3. Singularized category
    if cat_stem != clean_cat:
        conds.append("category = ?")
        params.append(cat_stem)
    
    # 4. Per-token matching with appropriate strictness
    for tok in tokens:
        tok_stem = tok.rstrip('s') if (tok.endswith('s') and not tok.endswith('ss')) else tok
        
        if len(tok) <= 5:  # SHORT word: strict word-boundary matching ONLY
            # Matches: 'pen Sanitizer' (starts), 'ballpoint pen' (ends), 'the pen case' (middle)
            # Never matches: 'dispenser', 'openable', 'components', 'independent'
            for t in set([tok, tok_stem]):
                conds.append("(title LIKE ? OR title LIKE ? OR title LIKE ?)")
                params.extend([f"{t} %", f"% {t} %", f"% {t}"])
                conds.append("(category = ? OR category = ?)")
                params.extend([t, t + 's'])
        else:  # LONG word: LIKE is safe enough
            for t in set([tok_stem]):
                conds.append("(category LIKE ? AND category NOT LIKE ? AND category NOT LIKE ?)")
                params.extend([f"%{t}%", "%contractor%", "%dispenser%"])
                conds.append("(title LIKE ? AND title NOT LIKE ? AND title NOT LIKE ?)")
                params.extend([f"%{t}%", "%contractor%", "%dispenser%"])
    
    # Build noise exclusion WHERE clauses
    noise_clauses = " AND ".join(
        [f"title NOT LIKE '%{n}%'" for n in _NOISE_EXCLUDE_TITLES]
    )
    
    sql = (
        f"SELECT * FROM gem_catalog_products "
        f"WHERE ({' OR '.join(conds)}) "
        f"AND in_stock = 1 AND min_price >= 0 "
        f"AND (brand IS NULL OR brand NOT LIKE '%contractor%') "
        f"AND {noise_clauses} "
        f"ORDER BY (CASE WHEN category = ? THEN 0 ELSE 1 END), min_price ASC "
        f"LIMIT {limit}"
    )
    params.append(clean_cat)  # for ORDER BY priority
    
    return sql, params


def _get_gem_url(category: str) -> str:
    """Return a working GeM portal search URL for any category."""
    clean = category.lower().strip()
    if clean in _GEM_DIRECT_URLS:
        return _GEM_DIRECT_URLS[clean]
    # Generic search fallback
    return f"https://mkp.gem.gov.in/search?q={urllib.parse.quote_plus(clean)}"

DB_PATH = settings.DATA_DIR / "gem_catalog.db"

class GeMCatalogDB:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        """Initialize SQLite tables for GeM Catalog products and Scraper Checkpoints."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # 1. Product Catalog Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS gem_catalog_products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category VARCHAR(100) NOT NULL,
                title TEXT NOT NULL,
                brand VARCHAR(100),
                model_name VARCHAR(150),
                min_price REAL NOT NULL,
                max_price REAL,
                currency VARCHAR(10) DEFAULT 'INR',
                specifications TEXT,
                seller_type VARCHAR(50) DEFAULT 'OEM',
                in_stock BOOLEAN DEFAULT 1,
                gem_product_url TEXT,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(category, title, brand) ON CONFLICT REPLACE
            );
            """)

            # 2. Category & Price Index
            cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_gem_category_price 
            ON gem_catalog_products(category, min_price);
            """)

            # 3. Scrape Checkpoint Table (for Resumption)
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS gem_scrape_checkpoints (
                category VARCHAR(100) PRIMARY KEY,
                last_scraped_page INTEGER DEFAULT 0,
                status VARCHAR(50) DEFAULT 'in_progress',
                items_scraped INTEGER DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """)
            conn.commit()

    def upsert_products(self, category: str, products: List[Dict[str, Any]]) -> int:
        """Bulk insert/replace products into SQLite database."""
        if not products:
            return 0
            
        with self.get_connection() as conn:
            cursor = conn.cursor()
            count = 0
            for item in products:
                specs_json = json.dumps(item.get("specifications", {}), ensure_ascii=False)
                cursor.execute("""
                INSERT OR REPLACE INTO gem_catalog_products 
                (category, title, brand, model_name, min_price, max_price, currency, specifications, seller_type, in_stock, gem_product_url, last_updated)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    category.lower(),
                    item.get("title", "GeM Product"),
                    item.get("brand", "Generic"),
                    item.get("model_name", item.get("title", "")),
                    float(item.get("min_price", 0.0)),
                    float(item.get("max_price", item.get("min_price", 0.0))),
                    item.get("currency", "INR"),
                    specs_json,
                    item.get("seller_type", "OEM"),
                    1 if item.get("in_stock", True) else 0,
                    item.get("gem_product_url", "https://mkp.gem.gov.in"),
                    datetime.utcnow().isoformat()
                ))
                count += 1
            conn.commit()
            return count

    def get_checkpoint(self, category: str) -> Dict[str, Any]:
        """Fetch the checkpoint status and last scraped page for a category."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM gem_scrape_checkpoints WHERE category = ?", (category.lower(),))
            row = cursor.fetchone()
            if row:
                return dict(row)
            return {"category": category.lower(), "last_scraped_page": 0, "status": "not_started", "items_scraped": 0}

    def update_checkpoint(self, category: str, page: int, status: str, items_added: int):
        """Update scrape progress for a category."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO gem_scrape_checkpoints
            (category, last_scraped_page, status, items_scraped, updated_at)
            VALUES (?, ?, ?, COALESCE((SELECT items_scraped FROM gem_scrape_checkpoints WHERE category = ?), 0) + ?, ?)
            """, (category.lower(), page, status, category.lower(), items_added, datetime.utcnow().isoformat()))
            conn.commit()

    def detect_categories(self, query: str) -> List[str]:
        """Detect product category keywords from query dynamically with canonical mapping."""
        q_lower = query.lower()
        cats = []
        
        cat_map = {
            "laptop": ["laptop", "laptops", "notebook"],
            "desktop": ["desktop", "desktops", "computer"],
            "chair": ["chair", "chairs", "revolving chair", "executive chair"],
            "table": ["table", "tables", "executive table", "desk"],
            "furniture": ["furniture"],
            "printer": ["printer", "printers"],
            "copier": ["copier", "copiers", "photocopier"],
            "projector": ["projector", "projectors"],
            "cctv": ["cctv", "camera", "surveillance"],
            "generator": ["generator", "generators", "dg set", "silent generator"],
            "ac": ["ac", "air conditioner"],
            "solar": ["solar", "solar panel", "solar pump"],
            "purifier": ["purifier", "water purifier"],
            "tractor": ["tractor", "tractors"],
            "pen": ["pen", "pens", "gel pen", "ball pen"],
            "fan": ["fan", "fans", "exhaust fan"],
            "light": ["light", "lights", "led", "led light"],
            "vehicle": ["vehicle", "vehicles", "sedan", "suv"],
            "crane": ["crane", "cranes"],
            "machinery": ["machinery"]
        }
        
        for base_cat, synonyms in cat_map.items():
            for syn in synonyms:
                if len(syn) <= 3:
                    if re.search(rf'\b{re.escape(syn)}\b', q_lower):
                        if base_cat not in cats:
                            cats.append(base_cat)
                        break
                elif syn in q_lower:
                    if base_cat not in cats:
                        cats.append(base_cat)
                    break

        try:
            from app.services.category_search import extract_product_noun
            extracted = extract_product_noun(query, "")
            if extracted and extracted not in _SEARCH_STOPWORDS and len(extracted) > 1 and len(extracted) < 30:
                clean_extracted = re.sub(r'\b(so|what|is|procurement|process|buy|buying|purchase|want|to|i|a|an|the)\b', '', extracted, flags=re.I).strip()
                clean_extracted = re.sub(r'\s+', ' ', clean_extracted)
                if clean_extracted and clean_extracted not in cats and clean_extracted not in _SEARCH_STOPWORDS and len(clean_extracted) > 1:
                    cats.append(clean_extracted)
        except Exception:
            pass

        return cats

    def check_catalog_availability(self, category: str) -> Dict[str, Any]:
        """
        Check if category or item is available in GeM catalog DB (without requiring budget/qty).
        Uses universal word-boundary SQL so short words like 'pen' never match 'dispenser'.
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            sql, params = _build_category_sql(category, limit=10)
            cursor.execute(sql, params)
            rows = [dict(r) for r in cursor.fetchall()]
            
            if not rows:
                return {"available": False, "category": category, "products": []}
                
            is_q2_bid_only = sum(1 for r in rows if "Bid Only" in str(r.get("seller_type", ""))) > (len(rows) / 2)
            min_price = float(rows[0].get("min_price", 0))
            gem_search_url = _get_gem_url(category)
            
            formatted_products = []
            for r in rows[:5]:
                p_title = r.get("title", "")
                p_brand = r.get("brand", "OEM")
                raw_p_url = r.get("gem_product_url", "")
                if raw_p_url and raw_p_url.startswith("https://mkp.gem.gov.in/"):
                    p_url = raw_p_url
                else:
                    p_search = urllib.parse.quote_plus(f"{p_brand} {p_title}")
                    p_url = f"https://mkp.gem.gov.in/search?q={p_search}"
                formatted_products.append({
                    "title": p_title,
                    "brand": p_brand,
                    "min_price": r.get("min_price"),
                    "seller_type": r.get("seller_type"),
                    "gem_product_url": p_url
                })

            return {
                "available": True,
                "category": category,
                "is_q2_bid_only": is_q2_bid_only,
                "min_price": min_price,
                "products": formatted_products,
                "gem_url": gem_search_url
            }

    def find_products_in_budget(
        self, 
        category: str, 
        total_budget: float, 
        target_qty: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Query available GeM items within total budget.
        Calculates L1, L2, L3 options, max quantity, and MSE waivers.
        Uses find_products_in_budget_with_scrape_signal internally.
        """
        _needs_scraping, result = self.find_products_in_budget_with_scrape_signal(
            category, total_budget, target_qty
        )
        return result

    def find_products_in_budget_with_scrape_signal(
        self,
        category: str,
        total_budget: float,
        target_qty: Optional[int] = None
    ) -> tuple:
        """
        Like find_products_in_budget but also returns a boolean flag indicating
        whether live scraping was (or needs to be) triggered.

        Returns: (scraping_triggered: bool, result_dict: dict)

        The caller can use the flag to emit a "⏳ Fetching from GeM portal..."
        notice to the user before blocking on the scrape.
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            sql, params = _build_category_sql(category, limit=15)
            cursor.execute(sql, params)
            rows = [dict(r) for r in cursor.fetchall()]

            scraping_triggered = False

            if not rows:
                # Signal: DB miss — live scrape required
                scraping_triggered = True
                try:
                    from app.services.gem_scraper_service import gem_scraper_service
                    scraped_count = gem_scraper_service.scrape_category_sync(category)
                    if scraped_count > 0:
                        cursor.execute(sql, params)
                        rows = [dict(r) for r in cursor.fetchall()]
                except Exception as scrape_err:
                    print(f"⚠️ Live GeM scraper fallback exception for '{category}': {scrape_err}")

            if not rows:
                # Not found on GeM portal after live search — use non-GeM rules
                non_gem_rule = self.get_non_gem_procurement_rule(total_budget)
                return scraping_triggered, {
                    "category": category,
                    "total_budget": total_budget,
                    "target_qty": target_qty,
                    "catalog_available": False,
                    "non_gem_rule": non_gem_rule
                }


            # Select distinct products by (title, min_price)
            seen_items = set()
            unique_rows = []
            for r in rows:
                key = (r.get("title", ""), r.get("min_price", 0))
                if key not in seen_items:
                    seen_items.add(key)
                    unique_rows.append(r)
                if len(unique_rows) >= 3:
                    break
            if not unique_rows:
                unique_rows = rows[:3]

            matches = []
            for rank, r in enumerate(unique_rows[:3], start=1):
                unit_price = float(r["min_price"])
                max_qty = int(total_budget // unit_price) if unit_price > 0 else 0
                
                req_qty = target_qty if target_qty and target_qty > 0 else max_qty
                total_cost = unit_price * req_qty
                
                fits_budget = total_cost <= total_budget
                
                raw_p_url = r.get("gem_product_url", "")
                if raw_p_url and raw_p_url.startswith("https://mkp.gem.gov.in/"):
                    real_gem_url = raw_p_url
                else:
                    p_search = urllib.parse.quote_plus(f"{r.get('brand', '')} {r.get('title', '')}".strip())
                    real_gem_url = f"https://mkp.gem.gov.in/search?q={p_search}"
                
                matches.append({
                    "rank": f"L{rank}",
                    "title": r["title"],
                    "brand": r["brand"],
                    "unit_price": unit_price,
                    "max_purchasable_qty": max_qty,
                    "requested_qty": req_qty,
                    "calculated_total_cost": total_cost,
                    "target_qty_fits": fits_budget,
                    "seller_type": r.get("seller_type", "OEM"),
                    "gem_url": real_gem_url
                })

            l1_item = matches[0] if matches else None
            dfp_info = self.get_dfp_approval_authority(total_budget)
            pac_alert = self.check_pac_single_supplier(category, len(rows))
            
            return scraping_triggered, {
                "category": category,
                "total_budget": total_budget,
                "target_qty": target_qty,
                "catalog_available": True,
                "l1_option": l1_item,
                "comparative_matrix": matches,
                "dfp_authority": dfp_info["authority"],
                "dfp_description": dfp_info["description"],
                "pac_alert": pac_alert,
                "single_supplier_detected": len(rows) == 1,
                "total_items_matched": len(rows)
            }


    def get_dfp_approval_authority(self, total_budget: float) -> Dict[str, str]:
        """Calculates delegated financial power sanction authority based on purchase value."""
        if total_budget <= 50000.0:
            return {
                "authority": "Head of Office (HOO)",
                "description": "Direct Purchase permitted under Delegated Financial Powers up to ₹50,000."
            }
        elif total_budget <= 500000.0:
            return {
                "authority": "Head of Department (HOD)",
                "description": "Financial Sanction delegated to HOD for procurements up to ₹5 Lakhs."
            }
        elif total_budget <= 2000000.0:
            return {
                "authority": "Administrative Department (Secretariat)",
                "description": "Requires Financial Sanction from Administrative Department Secretary (₹5L to ₹20L)."
            }
        else:
            return {
                "authority": "Finance Department (FD Concurrence Required)",
                "description": "Requires Finance Department written concurrence & Minister Approval (> ₹20 Lakhs)."
            }

    def get_non_gem_procurement_rule(self, total_budget: float) -> Dict[str, str]:
        """Calculates exact suitable non-GeM Store Purchase Rule based on budget threshold."""
        if total_budget <= 50000.0:
            return {
                "rule": "Rule 4.3.1 (Parishisht 4) & GFR Rule 144",
                "method": "Direct Purchase without Quotation",
                "authority": "Head of Office (HOO)",
                "action": f"Since the required item is not available on GeM and total value (₹{total_budget:,.2f}) is up to ₹50,000, Direct Local Purchase without quotation is permitted under Rule 4.3.1 with HOO sanction."
            }
        elif total_budget <= 300000.0:
            return {
                "rule": "Rule 4.3.2 & GFR Rule 155",
                "method": "Local Purchase Committee (LPC)",
                "authority": "Head of Office (HOO) / Head of Department (HOD)",
                "action": f"Since the item is not on GeM and budget (₹{total_budget:,.2f}) is between ₹50,001 and ₹3,00,000, procurement must be conducted by a 3-member Local Purchase Committee (LPC) obtaining minimum 3 local market quotations."
            }
        elif total_budget <= 500000.0:
            return {
                "rule": "Rule 4.3.3 (Limited / Open Tender)",
                "method": "Newspaper Advertisement Tender",
                "authority": "Head of Department (HOD)",
                "action": f"Since the item is not available on GeM and value (₹{total_budget:,.2f}) is between ₹3 Lakhs and ₹5 Lakhs, procurement requires publishing a brief tender notice in 2 state-level newspapers and on the CG e-Procurement Portal."
            }
        else:
            return {
                "rule": "Rule 4.3.3 & GFR Rule 161",
                "method": "Open e-Tender via CG e-Procurement Portal",
                "authority": "Administrative Department / Finance Department Concurrence",
                "action": f"Since value (₹{total_budget:,.2f}) exceeds ₹5 Lakhs and item is not on GeM, full Open e-Tender must be published on `eproc.cgstate.gov.in` with state/national newspaper publicity and Finance Department concurrence."
            }

    def check_pac_single_supplier(self, category: str, item_count: int) -> Optional[Dict[str, str]]:
        """Triggers Rule 4.3.1 alert if only 1 supplier/brand matches specification on GeM."""
        if item_count == 1:
            return {
                "rule": "Rule 4.3.1 (Parishisht 4)",
                "title": "Proprietary Article Certificate (PAC) Warning",
                "message": f"Single supplier detected on GeM for '{category}'. Procuring this item requires a Proprietary Article Certificate (PAC - Parishisht 4) and a mandatory 30-day public objection notice under Rule 4.3.1."
            }
        return None

    def detect_order_splitting(self, purchase_history: List[float], new_amount: float) -> Optional[Dict[str, str]]:
        """Detects piecemeal order splitting to evade open tender thresholds (Rule 4.13 / GFR 149)."""
        recent_sub_50k = [amt for amt in purchase_history if amt <= 50000.0]
        if new_amount <= 50000.0 and len(recent_sub_50k) >= 2:
            total_combined = sum(recent_sub_50k) + new_amount
            if total_combined > 50000.0:
                return {
                    "rule": "Rule 4.13 & GFR 149",
                    "title": "Compliance Fraud Alert: Order Splitting Prohibition",
                    "message": f"Splitting a single requirement into multiple repeat sub-₹50,000 purchase orders is prohibited under Rule 4.13. Combined purchases total ₹{total_combined:,.2f}, which exceeds the Direct Purchase threshold and requires L1 Quotation / Open Tender."
                }
        return None

    def _generate_fallback_budget_estimate(
        self, 
        category: str, 
        total_budget: float, 
        target_qty: Optional[int]
    ) -> Dict[str, Any]:
        """Provides realistic benchmark estimations when GeM DB is building initial cache."""
        category_configs = {
            "laptop": (38500.0, [("HP", "ProBook 445 G10 Series", "OEM / MSE"), ("Lenovo", "ThinkBook 15 G4 Series", "OEM"), ("Dell", "Vostro 15 3520 Series", "OEM / MSE")]),
            "desktop": (32000.0, [("HP", "ProDesk 400 G9 Tower", "OEM / MSE"), ("Lenovo", "ThinkCentre M70t Tower", "OEM"), ("Dell", "OptiPlex 3000 Desktop", "OEM / MSE")]),
            "table": (7500.0, [("Godrej Interio", "Steel Office Workstation Table", "OEM / MSE"), ("Durian", "Modular Executive Office Desk", "OEM"), ("Featherlite", "Ergonomic Office Desk Table", "OEM / MSE")]),
            "chair": (4500.0, [("Godrej Interio", "Ergonomic High-Back Executive Chair", "OEM / MSE"), ("Featherlite", "Mesh Executive Swivel Chair", "OEM"), ("Nilkamal", "High Back Commercial Office Chair", "OEM / MSE")]),
            "furniture": (6500.0, [("Godrej Interio", "Commercial Steel Storage & Workstation", "OEM / MSE"), ("Durian", "Modular Commercial Office Suite", "OEM"), ("Nilkamal", "Executive Office Furniture", "OEM / MSE")]),
            "printer": (14500.0, [("HP", "LaserJet Pro Multifunction Printer", "OEM / MSE"), ("Canon", "imageCLASS Laser Printer", "OEM"), ("Epson", "EcoTank All-in-One Inkjet Printer", "OEM / MSE")]),
            "copier": (85000.0, [("Canon", "imageRUNNER Multifunction Copier", "OEM / MSE"), ("Ricoh", "Multi-Function Digital Copier", "OEM"), ("Konica Minolta", "bizhub Digital Copier", "OEM / MSE")]),
            "projector": (35000.0, [("Epson", "3LCD Full HD Multimedia Projector", "OEM / MSE"), ("BenQ", "DLP High-Brightness Projector", "OEM"), ("Sony", "VPL Laser Cinema Projector", "OEM / MSE")]),
            "cctv": (18500.0, [("Hikvision", "4K IP Dome & Bullet CCTV Camera Kit", "OEM / MSE"), ("CP Plus", "8-Channel HD Surveillance CCTV Kit", "OEM"), ("Dahua", "Professional IP CCTV Security System", "OEM / MSE")]),
            "camera": (18500.0, [("Hikvision", "4K IP Dome & Bullet CCTV Camera Kit", "OEM / MSE"), ("CP Plus", "8-Channel HD Surveillance CCTV Kit", "OEM"), ("Dahua", "Professional IP CCTV Security System", "OEM / MSE")]),
            "surveillance": (18500.0, [("Hikvision", "4K IP Dome & Bullet CCTV Camera Kit", "OEM / MSE"), ("CP Plus", "8-Channel HD Surveillance CCTV Kit", "OEM"), ("Dahua", "Professional IP CCTV Security System", "OEM / MSE")]),
            "generator": (95000.0, [("Kirloskar", "Silent Diesel Generator Set (10 kVA)", "OEM / MSE"), ("Cummins", "Commercial Silent DG Set (15 kVA)", "OEM"), ("Ashok Leyland", "Heavy Duty Diesel Generator Set", "OEM / MSE")]),
            "ac": (36000.0, [("Voltas", "1.5 Ton 5-Star Inverter Split AC", "OEM / MSE"), ("Daikin", "1.5 Ton 5-Star Heavy Duty Inverter Split AC", "OEM"), ("Blue Star", "1.5 Ton 5-Star Commercial Inverter Split AC", "OEM / MSE")]),
            "solar": (45000.0, [("Tata Power Solar", "3kW Rooftop Solar Power System", "OEM / MSE"), ("Waaree", "High-Efficiency Solar Panel & Inverter System", "OEM"), ("Vikram Solar", "Commercial Monocrystalline Solar System", "OEM / MSE")]),
            "purifier": (24500.0, [("Kent", "Commercial RO + UV Industrial Water Purifier", "OEM / MSE"), ("Eureka Forbes", "Aquaguard Commercial RO Plant", "OEM"), ("Blue Star", "Industrial Water Cooler Cum Purifier", "OEM / MSE")]),
        }
        
        cat_lower = category.lower()
        cat_key = next((k for k in category_configs if k in cat_lower), "laptop")
        base_p, brands = category_configs[cat_key]
        
        l1_p = base_p
        l2_p = base_p * 1.06
        l3_p = base_p * 1.14
        
        matrix = []
        prices = [l1_p, l2_p, l3_p]
        
        for idx, ((b, m, st), p) in enumerate(zip(brands, prices), start=1):
            max_q = int(total_budget // p)
            req_q = target_qty if target_qty else max_q
            matrix.append({
                "rank": f"L{idx}",
                "title": f"{b} {m}",
                "brand": b,
                "model": m,
                "unit_price": p,
                "max_purchasable_qty": max_q,
                "calculated_total_cost": p * req_q,
                "target_qty_fits": (p * req_q) <= total_budget,
                "seller_type": st,
                "mse_eligible": "MSE" in st or "OEM" in st,
                "gem_url": "https://mkp.gem.gov.in"
            })
            
        return {
            "category": category,
            "total_budget": total_budget,
            "target_qty": target_qty,
            "catalog_available": True,
            "indicative_estimate": True,
            "l1_option": matrix[0],
            "comparative_matrix": matrix,
            "single_supplier_detected": False,
            "total_items_matched": 3
        }

gem_catalog_db = GeMCatalogDB()
