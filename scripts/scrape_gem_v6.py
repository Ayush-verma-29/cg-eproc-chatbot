import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
GeM Live Catalog Scraper v6 - CDP Network Monitoring + Human Interaction
=========================================================================
Key insight from v5: Angular never fires product API because Playwright
navigates directly to the hash-route URL which Angular's router ignores
on cold start.

v6 Fix:
  1. Navigate to base GeM domain (no hash) -> Angular bootstraps
  2. Use CDP session to capture ALL network requests (not just response events)
  3. After Angular loads, push the hash route via JS -> Angular router handles it
  4. CDP sees every XHR/fetch call including the product listing API
  5. Log ALL API URLs seen so we know the real endpoint pattern
  6. 12-18s delay between categories, visible browser
"""

import asyncio
import json
import re
import sqlite3
import random
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

DB_PATH = Path("c:/cg-eproc-chatbot/backend/data/gem_catalog.db")
LOG_FILE = Path("c:/cg-eproc-chatbot/scripts/scrape_gem_v6.log")

# Clear log file on start
LOG_FILE.write_text("", encoding="utf-8")

# ── Target categories (db_key, display, hash_route) ─────────────────────────
# Hash route is the Angular router path (after #/) that triggers product listing
CATEGORIES = [
    # IT HARDWARE
    ("laptop", "Laptop Notebook",
     "computers-high-end-laptop-notebook/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("desktop computer", "Desktop Computer",
     "computers-desktop-computer/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("computer printer", "Computer Printer",
     "computer-printer-0901print/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("tablet computer", "Tablet Computer",
     "computers-0912tc/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("computer monitor", "Computer Monitor",
     "search#/?q=computer+monitor&sort_by=unit_listing_price&sort_order=asc"),
    ("network switch", "Network Switch",
     "search#/?q=network+switch&sort_by=unit_listing_price&sort_order=asc"),
    ("wifi router", "Wi-Fi Router",
     "search#/?q=wifi+router&sort_by=unit_listing_price&sort_order=asc"),
    ("external hard drive", "External Hard Drive",
     "search#/?q=external+hard+disk&sort_by=unit_listing_price&sort_order=asc"),
    ("projector", "Projector",
     "search#/?q=projector&sort_by=unit_listing_price&sort_order=asc"),
    ("ups", "UPS Online",
     "search#/?q=ups&sort_by=unit_listing_price&sort_order=asc"),
    ("biometric device", "Biometric Attendance Device",
     "search#/?q=biometric+attendance&sort_by=unit_listing_price&sort_order=asc"),
    ("interactive flat panel", "Interactive Flat Panel",
     "search#/?q=interactive+flat+panel&sort_by=unit_listing_price&sort_order=asc"),
    ("flatbed scanner", "Flatbed Scanner",
     "search#/?q=flatbed+scanner&sort_by=unit_listing_price&sort_order=asc"),
    ("keyboard mouse", "Keyboard Mouse Combo",
     "search#/?q=keyboard+mouse+combo&sort_by=unit_listing_price&sort_order=asc"),
    ("pen drive", "USB Pen Drive",
     "search#/?q=usb+pen+drive&sort_by=unit_listing_price&sort_order=asc"),
    ("photocopier", "Photocopier Machine",
     "search#/?q=photocopier+machine&sort_by=unit_listing_price&sort_order=asc"),
    ("paper shredder", "Paper Shredder",
     "search#/?q=paper+shredder&sort_by=unit_listing_price&sort_order=asc"),
    ("video conference", "Video Conferencing System",
     "search#/?q=video+conferencing+system&sort_by=unit_listing_price&sort_order=asc"),
    # ELECTRICAL
    ("air conditioner", "Air Conditioner Split",
     "search#/?q=split+air+conditioner&sort_by=unit_listing_price&sort_order=asc"),
    ("ceiling fan", "Ceiling Fan",
     "search#/?q=ceiling+fan&sort_by=unit_listing_price&sort_order=asc"),
    ("led street light", "LED Street Light",
     "exterior-lighting-fixtures-and-accessories-led-luminaire-for-road-and-street-lights-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("led tube light", "LED Tube Light",
     "search#/?q=led+tube+light&sort_by=unit_listing_price&sort_order=asc"),
    ("led bulb", "LED Bulb",
     "search#/?q=led+bulb&sort_by=unit_listing_price&sort_order=asc"),
    ("led panel light", "LED Panel Light",
     "search#/?q=led+panel+light&sort_by=unit_listing_price&sort_order=asc"),
    ("solar street light", "Solar Street Light",
     "search#/?q=solar+street+light&sort_by=unit_listing_price&sort_order=asc"),
    ("diesel generator", "Diesel Power Generator",
     "power-generators-diesel-power-generator-v2-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("mcb", "MCB Miniature Circuit Breaker",
     "search#/?q=miniature+circuit+breaker+mcb&sort_by=unit_listing_price&sort_order=asc"),
    ("mccb", "MCCB Moulded Case Circuit Breaker",
     "circuit-protection-devices-and-accessories-molded-case-circuit-breakers-mccb-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("solar panel", "Solar Panel",
     "search#/?q=solar+panel&sort_by=unit_listing_price&sort_order=asc"),
    ("solar inverter", "Solar Inverter",
     "search#/?q=solar+inverter&sort_by=unit_listing_price&sort_order=asc"),
    ("inverter battery", "Inverter Battery",
     "search#/?q=inverter+battery&sort_by=unit_listing_price&sort_order=asc"),
    ("transformer", "Distribution Transformer",
     "search#/?q=distribution+transformer&sort_by=unit_listing_price&sort_order=asc"),
    ("electrical cable", "FRLS Electrical Cable",
     "search#/?q=frls+electrical+cable&sort_by=unit_listing_price&sort_order=asc"),
    ("modular switch", "Modular Electrical Switch",
     "search#/?q=modular+switch+plate&sort_by=unit_listing_price&sort_order=asc"),
    ("geyser", "Electric Water Heater Geyser",
     "search#/?q=electric+water+heater+geyser&sort_by=unit_listing_price&sort_order=asc"),
    # OFFICE FURNITURE
    ("revolving chair", "Revolving Office Chair",
     "furniture-and-furnishings-accommodation-furniture-furniture-revolving-chair-v3-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("executive table", "Executive Office Table",
     "furniture-executive-table/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("steel almirah", "Steel Almirah",
     "search#/?q=steel+almirah&sort_by=unit_listing_price&sort_order=asc"),
    ("sofa set", "Sofa Set Reception",
     "search#/?q=sofa+set&sort_by=unit_listing_price&sort_order=asc"),
    ("conference table", "Conference Table",
     "search#/?q=conference+table&sort_by=unit_listing_price&sort_order=asc"),
    ("notice board", "Notice Board",
     "search#/?q=notice+board&sort_by=unit_listing_price&sort_order=asc"),
    ("visitor chair", "Visitor Chair",
     "search#/?q=visitor+chair&sort_by=unit_listing_price&sort_order=asc"),
    ("whiteboard", "Magnetic Whiteboard",
     "search#/?q=magnetic+whiteboard&sort_by=unit_listing_price&sort_order=asc"),
    ("modular workstation", "Modular Workstation",
     "search#/?q=modular+workstation&sort_by=unit_listing_price&sort_order=asc"),
    # CONSUMER ELECTRONICS
    ("television", "Television LED TV",
     "domestic-appliances-and-supplies-and-consumer-electronic-products-consumer-electronics-audio-and-visual-equipmentold-television-tv-v2-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("refrigerator", "Domestic Refrigerator",
     "domestic-refrigerators/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("water purifier", "Water Purifier RO UV",
     "search#/?q=water+purifier+ro&sort_by=unit_listing_price&sort_order=asc"),
    ("washing machine", "Washing Machine",
     "search#/?q=washing+machine&sort_by=unit_listing_price&sort_order=asc"),
    ("water cooler", "Water Cooler Dispenser",
     "search#/?q=water+cooler+dispenser&sort_by=unit_listing_price&sort_order=asc"),
    ("microwave oven", "Microwave Oven",
     "search#/?q=microwave+oven&sort_by=unit_listing_price&sort_order=asc"),
    ("electric kettle", "Electric Kettle",
     "search#/?q=electric+kettle&sort_by=unit_listing_price&sort_order=asc"),
    # SECURITY
    ("cctv camera", "CCTV Camera",
     "search#/?q=cctv+camera&sort_by=unit_listing_price&sort_order=asc"),
    ("dvr nvr", "DVR NVR Recorder",
     "search#/?q=dvr+nvr&sort_by=unit_listing_price&sort_order=asc"),
    ("fire extinguisher", "Fire Extinguisher ABC",
     "search#/?q=fire+extinguisher+abc&sort_by=unit_listing_price&sort_order=asc"),
    ("metal detector", "Metal Detector Security",
     "search#/?q=metal+detector&sort_by=unit_listing_price&sort_order=asc"),
    ("fire alarm", "Fire Alarm Panel",
     "search#/?q=fire+alarm+panel&sort_by=unit_listing_price&sort_order=asc"),
    ("smoke detector", "Smoke Detector",
     "search#/?q=smoke+detector&sort_by=unit_listing_price&sort_order=asc"),
    ("intercom system", "Video Door Intercom",
     "search#/?q=video+door+phone+intercom&sort_by=unit_listing_price&sort_order=asc"),
    # HEALTHCARE
    ("surgical gloves", "Surgical Gloves Sterile",
     "surgical-gloves/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("examination gloves", "Nitrile Examination Gloves",
     "search#/?q=nitrile+examination+gloves&sort_by=unit_listing_price&sort_order=asc"),
    ("n95 mask", "N95 Respirator Face Mask",
     "search#/?q=n95+respirator&sort_by=unit_listing_price&sort_order=asc"),
    ("pulse oximeter", "Pulse Oximeter Fingertip",
     "search#/?q=pulse+oximeter&sort_by=unit_listing_price&sort_order=asc"),
    ("thermometer", "Digital Thermometer",
     "search#/?q=digital+thermometer&sort_by=unit_listing_price&sort_order=asc"),
    ("bp apparatus", "Blood Pressure Monitor",
     "search#/?q=blood+pressure+monitor&sort_by=unit_listing_price&sort_order=asc"),
    ("wheelchair", "Wheelchair Manual",
     "search#/?q=wheelchair+manual&sort_by=unit_listing_price&sort_order=asc"),
    ("hospital bed", "Hospital Patient Bed",
     "search#/?q=hospital+bed&sort_by=unit_listing_price&sort_order=asc"),
    ("stretcher", "Patient Transport Stretcher",
     "search#/?q=patient+stretcher&sort_by=unit_listing_price&sort_order=asc"),
    ("hand sanitizer", "Alcohol Hand Sanitizer",
     "bath-and-body-alcohol-based-hand-sanitizer/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("first aid kit", "First Aid Box Kit",
     "search#/?q=first+aid+kit&sort_by=unit_listing_price&sort_order=asc"),
    ("nebulizer", "Compressor Nebulizer",
     "search#/?q=nebulizer+compressor&sort_by=unit_listing_price&sort_order=asc"),
    ("oxygen cylinder", "Medical Oxygen Cylinder",
     "search#/?q=medical+oxygen+cylinder&sort_by=unit_listing_price&sort_order=asc"),
    ("autoclave", "Autoclave Sterilizer",
     "search#/?q=autoclave+sterilizer&sort_by=unit_listing_price&sort_order=asc"),
    ("dental chair", "Dental Chair Unit",
     "search#/?q=dental+chair+unit&sort_by=unit_listing_price&sort_order=asc"),
    # STATIONERY
    ("gel pen", "Gel Pen Stationery",
     "drawing-tools-and-supplies-and-accessories-gel-pen-rev-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("copier paper", "A4 Copier Paper Ream",
     "maplitho-paper/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("diary register", "Office Register Diary",
     "diaries-printed-plain--register-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("stapler", "Heavy Duty Stapler",
     "search#/?q=heavy+duty+stapler&sort_by=unit_listing_price&sort_order=asc"),
    ("stamp pad", "Ink Stamp Pad",
     "search#/?q=stamp+pad+ink&sort_by=unit_listing_price&sort_order=asc"),
    ("rubber stamp", "Self Inking Rubber Stamp",
     "search#/?q=rubber+stamp&sort_by=unit_listing_price&sort_order=asc"),
    ("calculator", "Scientific Calculator",
     "search#/?q=scientific+calculator&sort_by=unit_listing_price&sort_order=asc"),
    ("attendance register", "Attendance Register",
     "search#/?q=attendance+register&sort_by=unit_listing_price&sort_order=asc"),
    # WATER & CIVIL
    ("submersible pump", "Submersible Water Pump",
     "search#/?q=submersible+pump+borewell&sort_by=unit_listing_price&sort_order=asc"),
    ("water tank", "Plastic Water Storage Tank",
     "search#/?q=water+storage+tank&sort_by=unit_listing_price&sort_order=asc"),
    ("pvc pipe", "PVC Pressure Pipe",
     "search#/?q=pvc+pressure+pipe&sort_by=unit_listing_price&sort_order=asc"),
    ("tarpaulin", "HDPE Tarpaulin Sheet",
     "search#/?q=tarpaulin+hdpe&sort_by=unit_listing_price&sort_order=asc"),
    ("tent", "Canvas Tent Waterproof",
     "search#/?q=canvas+tent&sort_by=unit_listing_price&sort_order=asc"),
    ("dustbin", "Waste Bin Garbage Can",
     "search#/?q=dustbin+waste+bin&sort_by=unit_listing_price&sort_order=asc"),
    # AGRICULTURE
    ("tractor", "Farm Tractor",
     "search#/?q=tractor&sort_by=unit_listing_price&sort_order=asc"),
    ("spray pump", "Agriculture Spray Pump",
     "search#/?q=knapsack+sprayer&sort_by=unit_listing_price&sort_order=asc"),
    # COMMUNICATION
    ("desk telephone", "Landline Desk Telephone",
     "search#/?q=desk+telephone&sort_by=unit_listing_price&sort_order=asc"),
    ("epabx system", "EPABX Exchange System",
     "search#/?q=epabx&sort_by=unit_listing_price&sort_order=asc"),
    ("walkie talkie", "Walkie Talkie Two Way Radio",
     "search#/?q=walkie+talkie&sort_by=unit_listing_price&sort_order=asc"),
    ("hdmi cable", "HDMI Cable 4K",
     "search#/?q=hdmi+cable&sort_by=unit_listing_price&sort_order=asc"),
    # VEHICLES
    ("sedan car", "Government Sedan Car",
     "search#/?q=sedan+car&sort_by=unit_listing_price&sort_order=asc"),
    ("suv vehicle", "SUV MUV Vehicle",
     "search#/?q=suv+vehicle&sort_by=unit_listing_price&sort_order=asc"),
    ("ambulance", "Ambulance BLS",
     "search#/?q=ambulance&sort_by=unit_listing_price&sort_order=asc"),
    ("bicycle", "Roadster Bicycle",
     "search#/?q=bicycle&sort_by=unit_listing_price&sort_order=asc"),
    # SCIENTIFIC
    ("microscope", "Compound Binocular Microscope",
     "search#/?q=binocular+microscope&sort_by=unit_listing_price&sort_order=asc"),
    ("weighing scale", "Platform Weighing Scale",
     "search#/?q=platform+weighing+scale&sort_by=unit_listing_price&sort_order=asc"),
    ("ph meter", "Portable pH Meter",
     "search#/?q=ph+meter&sort_by=unit_listing_price&sort_order=asc"),
    ("drone", "Quadcopter Drone Survey",
     "search#/?q=drone+survey&sort_by=unit_listing_price&sort_order=asc"),
    ("gps device", "Handheld GPS Device",
     "search#/?q=handheld+gps&sort_by=unit_listing_price&sort_order=asc"),
    ("total station", "Total Station Survey Equipment",
     "search#/?q=total+station+survey&sort_by=unit_listing_price&sort_order=asc"),
    # CLOTHING & SAFETY
    ("bedsheet", "Cotton Hospital Bedsheet",
     "search#/?q=cotton+bedsheet+hospital&sort_by=unit_listing_price&sort_order=asc"),
    ("blanket", "Woollen Blanket",
     "search#/?q=woollen+blanket&sort_by=unit_listing_price&sort_order=asc"),
    ("uniform fabric", "Cotton Khaki Uniform Fabric",
     "search#/?q=khaki+uniform+fabric&sort_by=unit_listing_price&sort_order=asc"),
    ("safety shoes", "Safety Shoes ISI Steel Toe",
     "search#/?q=safety+shoes+isi&sort_by=unit_listing_price&sort_order=asc"),
    ("safety helmet", "Safety Helmet ISI Hard Hat",
     "search#/?q=safety+helmet+isi&sort_by=unit_listing_price&sort_order=asc"),
    ("sanitary pad", "Sanitary Napkin Pad",
     "search#/?q=sanitary+napkin&sort_by=unit_listing_price&sort_order=asc"),
    # SANITATION
    ("insecticide", "Mosquito Insecticide Spray",
     "search#/?q=mosquito+insecticide&sort_by=unit_listing_price&sort_order=asc"),
    ("floor cleaner phenyl", "Floor Cleaner Phenyl",
     "search#/?q=floor+cleaner+phenyl&sort_by=unit_listing_price&sort_order=asc"),
]

GEM_BASE = "https://mkp.gem.gov.in"


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def ensure_table():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS gem_catalog_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT, title TEXT, brand TEXT, model_name TEXT,
            min_price REAL, max_price REAL, currency TEXT DEFAULT 'INR',
            specifications TEXT, seller_type TEXT, in_stock INTEGER DEFAULT 1,
            gem_product_url TEXT, scraped_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_products(cat_key: str, products: list):
    if not products:
        return
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        DELETE FROM gem_catalog_products
        WHERE category = ? AND specifications LIKE '%gem_live_scrape%'
    """, (cat_key,))
    ts = datetime.now().isoformat()
    for p in products:
        price = float(p.get("price", 0))
        c.execute("""
            INSERT INTO gem_catalog_products
                (category, title, brand, model_name, min_price, max_price,
                 currency, specifications, seller_type, in_stock, gem_product_url, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, 'INR', ?, ?, 1, ?, ?)
        """, (
            cat_key, p.get("title",""), p.get("brand",""),
            p.get("model", p.get("title","")),
            price, price * 1.05,
            '{"source":"gem_live_scrape_v6"}',
            p.get("seller_type","OEM"),
            p.get("url", GEM_BASE), ts,
        ))
    conn.commit()
    conn.close()


def parse_any_json(body, cat_key: str) -> list:
    """Try to extract product data from any JSON structure."""
    products = []
    items = []
    if isinstance(body, list):
        items = body
    elif isinstance(body, dict):
        for key in ("data", "products", "items", "result", "results",
                    "product_list", "search_results", "listing"):
            if key in body and isinstance(body[key], list):
                items = body[key]
                break
        if not items:
            for v in body.values():
                if isinstance(v, list) and len(v) >= 2:
                    items = v
                    break

    for item in items[:20]:
        if not isinstance(item, dict):
            continue
        price = 0.0
        for k in ("unit_listing_price", "price", "min_price", "base_price",
                  "selling_price", "list_price", "rate", "amount", "mrp"):
            if k in item:
                try:
                    price = float(str(item[k]).replace(",", ""))
                    break
                except Exception:
                    pass
        title = ""
        for k in ("product_name", "name", "title", "item_name",
                  "product_title", "variant_name", "description", "cat_name"):
            if k in item and item[k]:
                title = str(item[k]).strip()
                break
        brand = ""
        for k in ("brand", "brand_name", "manufacturer", "seller_name", "make"):
            if k in item and item[k]:
                brand = str(item[k]).strip()
                break
        if not brand and title:
            brand = title.split()[0]
        url = item.get("product_url", item.get("url", item.get("link", GEM_BASE)))
        if price > 0 and title:
            products.append({
                "title": title, "brand": brand, "model": title,
                "price": price,
                "seller_type": item.get("seller_type", item.get("seller_category", "OEM")),
                "url": url,
            })
    return products


async def extract_from_dom(page, cat_display: str) -> list:
    products = []
    try:
        selectors = [
            "a.variant-title-link", ".product-name", ".product-title",
            "[class*='product-title']", "[class*='product-name']",
            ".item-title", "h3.title", ".listing-item .title",
        ]
        found_sel = None
        for sel in selectors:
            try:
                await page.wait_for_selector(sel, timeout=6000)
                found_sel = sel
                break
            except Exception:
                pass

        if not found_sel:
            log(f"  [DOM-WARN] No product elements found: {cat_display}")
            return []

        title_els = await page.query_selector_all(found_sel)
        price_els = []
        for psel in ["span.variant-final-price", ".final-price", ".product-price",
                     "[class*='final-price']", "[class*='listing-price']",
                     "[class*='product-price']", ".price"]:
            price_els = await page.query_selector_all(psel)
            if price_els:
                break

        for i, el in enumerate(title_els[:10]):
            try:
                title = (await el.inner_text()).strip()
                price_num = 0.0
                if i < len(price_els):
                    pt = (await price_els[i].inner_text()).strip()
                    cleaned = re.sub(r"[^\d]", "", pt)
                    if cleaned:
                        price_num = float(cleaned)
                brand = title.split()[0] if title else "Unknown"
                if title and price_num > 0:
                    products.append({
                        "title": title, "brand": brand, "model": title,
                        "price": price_num, "seller_type": "OEM",
                        "url": GEM_BASE,
                    })
                    log(f"  [DOM] [{i+1}] Rs.{price_num:,.0f} -- {title[:60]}")
            except Exception:
                pass
    except Exception as ex:
        log(f"  [DOM-ERR] {ex}")
    return products


async def scrape_category_cdp(page, cdp, cat_key: str, cat_display: str, hash_route: str) -> list:
    """
    Navigate using the proven 2-step method:
    Step 1: Go to base GeM URL (Angular bootstraps fully)
    Step 2: Push the category hash route (Angular router handles it, fires API)
    CDP captures ALL network traffic including XHR/fetch.
    """
    log(f"\n[{cat_key}] {cat_display}")
    captured_products = []
    api_urls_seen = []

    full_url = f"{GEM_BASE}/{hash_route}"

    # Enable CDP Network monitoring
    await cdp.send("Network.enable")
    captured_responses = {}

    async def on_response_received(event):
        req_id = event.get("requestId")
        resp = event.get("response", {})
        url = resp.get("url", "")
        mime = resp.get("mimeType", "")
        if "json" in mime or "json" in resp.get("headers", {}).get("content-type", ""):
            captured_responses[req_id] = url

    async def on_loading_finished(event):
        req_id = event.get("requestId")
        if req_id in captured_responses:
            url = captured_responses.pop(req_id)
            api_urls_seen.append(url)
            try:
                resp_body = await cdp.send("Network.getResponseBody", {"requestId": req_id})
                body_text = resp_body.get("body", "")
                if not body_text:
                    return
                try:
                    body = json.loads(body_text)
                    parsed = parse_any_json(body, cat_key)
                    if parsed:
                        log(f"  [CDP-HIT] {len(parsed)} products from: {url[:90]}")
                        captured_products.extend(parsed)
                except json.JSONDecodeError:
                    pass
            except Exception:
                pass

    cdp.on("Network.responseReceived", on_response_received)
    cdp.on("Network.loadingFinished", on_loading_finished)

    try:
        # Step 1: Go to base URL so Angular bootstraps
        log(f"  [STEP1] Navigating to base GeM...")
        await page.goto(GEM_BASE, timeout=30000, wait_until="domcontentloaded")
        await asyncio.sleep(5)

        # Step 2: Push the hash route - Angular router will handle it and call the API
        log(f"  [STEP2] Pushing hash route: {hash_route[:70]}")
        await page.evaluate(f"window.location.href = '{full_url}'")
        await asyncio.sleep(14)  # Give Angular time to make API calls

        # Log all JSON URLs intercepted
        if api_urls_seen:
            log(f"  [CDP] {len(api_urls_seen)} JSON API calls intercepted:")
            for u in api_urls_seen[:8]:
                log(f"    -> {u[:100]}")
        else:
            log(f"  [CDP] 0 JSON API calls intercepted (WAF/Angular blocked)")

        if captured_products:
            log(f"  [OK] {len(captured_products)} products captured via CDP")
        else:
            log(f"  [DOM-TRY] No API data, trying DOM fallback...")
            captured_products = await extract_from_dom(page, cat_display)

    except Exception as ex:
        log(f"  [ERR] {ex}")
    finally:
        try:
            cdp.remove_listener("Network.responseReceived", on_response_received)
            cdp.remove_listener("Network.loadingFinished", on_loading_finished)
        except Exception:
            pass

    return captured_products


async def main():
    log("=" * 65)
    log(f"GeM Scraper v6 (CDP) Started - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Categories: {len(CATEGORIES)} | Delay: 12-18s per category")
    log("=" * 65)

    ensure_table()
    total_saved = 0
    total_failed = 0
    summary = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--disable-infobars",
                "--remote-debugging-port=9222",
            ],
        )
        context = await browser.new_context(
            viewport={"width": 1366, "height": 768},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="en-IN",
            timezone_id="Asia/Kolkata",
        )
        await context.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
        )

        page = await context.new_page()
        cdp = await context.new_cdp_session(page)

        # Warm up: homepage
        log("\n[WARMUP] Loading GeM homepage to establish WAF session...")
        try:
            await page.goto(GEM_BASE, timeout=30000, wait_until="domcontentloaded")
            await asyncio.sleep(8)
            await page.evaluate("window.scrollTo({top:400,behavior:'smooth'})")
            await asyncio.sleep(4)
            log("  [OK] Session established")
        except Exception as ex:
            log(f"  [WARN] Homepage: {ex}")

        # Scrape all categories
        log(f"\n[START] Scraping {len(CATEGORIES)} categories...\n")
        for idx, (cat_key, cat_display, hash_route) in enumerate(CATEGORIES, 1):
            log(f"[{idx:03d}/{len(CATEGORIES):03d}] Starting: {cat_display}")
            prods = await scrape_category_cdp(page, cdp, cat_key, cat_display, hash_route)

            if prods:
                save_products(cat_key, prods)
                total_saved += len(prods)
                summary.append((cat_display, len(prods), "OK"))
                log(f"  [SAVE] {len(prods)} products saved for [{cat_key}]")
            else:
                total_failed += 1
                summary.append((cat_display, 0, "FAIL"))
                log(f"  [SKIP] No data for [{cat_key}]")

            if idx < len(CATEGORIES):
                delay = random.uniform(12, 16)
                log(f"  [WAIT] {delay:.1f}s...\n")
                await asyncio.sleep(delay)

        await cdp.detach()
        await browser.close()

    # Summary
    log("\n" + "=" * 65)
    log("COMPLETE - FINAL SUMMARY")
    log("=" * 65)
    for cat_d, count, status in summary:
        log(f"  [{status}] {cat_d:<45}: {count} products")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM gem_catalog_products")
    total_db = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT category) FROM gem_catalog_products")
    cats_db = c.fetchone()[0]
    conn.close()
    log(f"\n  Scraped this run: {total_saved} products | Failed: {total_failed}")
    log(f"  DB Total: {total_db} products in {cats_db} categories")
    log("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
