import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
GeM Scraper v9 - Real Chrome + Human Interaction via Search Box
===============================================================
v8 proved: Real Chrome 150 connects and GeM homepage loads.
Problem: Angular ignores direct URL navigation (Imperva behavioral check).

v9 fix: USE THE SEARCH BOX like a real human
  1. Load GeM homepage (Angular is running)
  2. Find the search input box
  3. Clear it, type the search term slowly (human speed)
  4. Press Enter to trigger Angular search
  5. Wait for product listing API response
  6. Capture prices from API JSON
  7. Repeat for each category with 12-16s delay
"""

import asyncio
import json
import re
import sqlite3
import random
from datetime import datetime
from pathlib import Path
import subprocess
import socket
import time

from playwright.async_api import async_playwright

CHROME_EXE   = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CHROME_PROFILE = r"C:\cg-eproc-chatbot\tmp_chrome_profile"
CDP_URL      = "http://127.0.0.1:9222"

DB_PATH  = Path("c:/cg-eproc-chatbot/backend/data/gem_catalog.db")
LOG_FILE = Path("c:/cg-eproc-chatbot/scripts/scrape_gem_v9.log")
LOG_FILE.write_text("", encoding="utf-8")

GEM_BASE = "https://mkp.gem.gov.in"

# (db_key, display_name, search_query)
# search_query is exactly what to type into the GeM search box
CATEGORIES = [
    ("laptop",              "Laptop Notebook",         "laptop notebook"),
    ("desktop computer",    "Desktop Computer",        "desktop computer"),
    ("computer printer",    "Computer Printer",        "computer printer laser"),
    ("tablet computer",     "Tablet Computer",         "tablet computer"),
    ("computer monitor",    "Computer Monitor",        "computer monitor led"),
    ("network switch",      "Network Switch",          "network switch gigabit"),
    ("wifi router",         "Wi-Fi Router",            "wifi router"),
    ("external hard drive", "External Hard Drive",     "external hard disk drive"),
    ("projector",           "Projector",               "projector lumens"),
    ("ups",                 "UPS Online",              "ups online uninterruptible"),
    ("biometric device",    "Biometric Attendance",    "biometric attendance machine"),
    ("interactive flat panel","Interactive Flat Panel","interactive flat panel"),
    ("flatbed scanner",     "Flatbed Scanner",         "flatbed scanner"),
    ("keyboard mouse",      "Keyboard Mouse",          "keyboard mouse combo"),
    ("pen drive",           "USB Pen Drive",           "usb pen drive"),
    ("photocopier",         "Photocopier",             "photocopier machine"),
    ("paper shredder",      "Paper Shredder",          "paper shredder"),
    ("video conference",    "Video Conferencing",      "video conferencing system"),
    ("air conditioner",     "Air Conditioner",         "split air conditioner"),
    ("ceiling fan",         "Ceiling Fan",             "ceiling fan"),
    ("led street light",    "LED Street Light",        "led street light"),
    ("led tube light",      "LED Tube Light",          "led tube light batten"),
    ("led bulb",            "LED Bulb",                "led bulb"),
    ("led panel light",     "LED Panel Light",         "led panel light"),
    ("solar street light",  "Solar Street Light",      "solar street light integrated"),
    ("diesel generator",    "Diesel Generator",        "diesel generator set kva"),
    ("mcb",                 "MCB Circuit Breaker",     "miniature circuit breaker mcb"),
    ("mccb",                "MCCB Circuit Breaker",    "moulded case circuit breaker mccb"),
    ("solar panel",         "Solar Panel",             "solar panel photovoltaic"),
    ("solar inverter",      "Solar Inverter",          "solar inverter grid tie"),
    ("inverter battery",    "Inverter Battery",        "inverter battery"),
    ("transformer",         "Distribution Transformer","distribution transformer kva"),
    ("electrical cable",    "Electrical Cable",        "frls electrical cable"),
    ("modular switch",      "Modular Switch Plate",    "modular switch plate electrical"),
    ("geyser",              "Electric Water Heater",   "electric water heater geyser"),
    ("revolving chair",     "Revolving Office Chair",  "revolving office chair"),
    ("executive table",     "Executive Office Table",  "executive office table"),
    ("steel almirah",       "Steel Almirah",           "steel almirah"),
    ("sofa set",            "Sofa Set",                "sofa set reception"),
    ("conference table",    "Conference Table",        "conference table"),
    ("notice board",        "Notice Board",            "notice board"),
    ("visitor chair",       "Visitor Chair",           "visitor chair fixed"),
    ("whiteboard",          "Magnetic Whiteboard",     "magnetic whiteboard"),
    ("modular workstation", "Modular Workstation",     "modular workstation partition"),
    ("television",          "Television LED TV",       "led television"),
    ("refrigerator",        "Domestic Refrigerator",   "domestic refrigerator"),
    ("water purifier",      "Water Purifier",          "water purifier ro uv"),
    ("washing machine",     "Washing Machine",         "washing machine"),
    ("water cooler",        "Water Cooler Dispenser",  "water cooler dispenser"),
    ("microwave oven",      "Microwave Oven",          "microwave oven"),
    ("electric kettle",     "Electric Kettle",         "electric kettle stainless"),
    ("cctv camera",         "CCTV Camera",             "cctv camera ip"),
    ("dvr nvr",             "DVR NVR Recorder",        "dvr nvr recorder"),
    ("fire extinguisher",   "Fire Extinguisher",       "fire extinguisher abc powder"),
    ("metal detector",      "Metal Detector",          "metal detector security"),
    ("fire alarm",          "Fire Alarm Panel",        "fire alarm panel conventional"),
    ("smoke detector",      "Smoke Detector",          "smoke detector sensor"),
    ("intercom system",     "Video Door Intercom",     "video door phone intercom"),
    ("surgical gloves",     "Surgical Gloves",         "surgical gloves sterile"),
    ("examination gloves",  "Examination Gloves",      "nitrile examination gloves"),
    ("n95 mask",            "N95 Respirator Mask",     "n95 respirator mask"),
    ("pulse oximeter",      "Pulse Oximeter",          "pulse oximeter fingertip"),
    ("thermometer",         "Digital Thermometer",     "digital thermometer"),
    ("bp apparatus",        "Blood Pressure Monitor",  "blood pressure monitor automatic"),
    ("wheelchair",          "Wheelchair Manual",       "wheelchair manual folding"),
    ("hospital bed",        "Hospital Patient Bed",    "hospital bed patient"),
    ("stretcher",           "Patient Stretcher",       "patient stretcher trolley"),
    ("hand sanitizer",      "Alcohol Hand Sanitizer",  "alcohol hand sanitizer 5 litre"),
    ("first aid kit",       "First Aid Kit",           "first aid box kit"),
    ("nebulizer",           "Nebulizer Machine",       "nebulizer compressor"),
    ("oxygen cylinder",     "Oxygen Cylinder",         "medical oxygen cylinder"),
    ("autoclave",           "Autoclave Sterilizer",    "autoclave sterilizer vertical"),
    ("dental chair",        "Dental Chair",            "dental chair unit"),
    ("gel pen",             "Gel Pen",                 "gel pen blue"),
    ("copier paper",        "A4 Copier Paper",         "a4 copier paper 75 gsm"),
    ("diary register",      "Office Register",         "register diary ruled"),
    ("stapler",             "Heavy Duty Stapler",      "heavy duty stapler"),
    ("stamp pad",           "Stamp Pad",               "stamp pad ink"),
    ("rubber stamp",        "Rubber Stamp",            "self inking rubber stamp"),
    ("calculator",          "Calculator",              "scientific calculator"),
    ("attendance register", "Attendance Register",     "attendance register muster roll"),
    ("submersible pump",    "Submersible Pump",        "submersible pump borewell"),
    ("water tank",          "Water Storage Tank",      "water storage tank plastic"),
    ("pvc pipe",            "PVC Pipe",                "pvc pressure pipe"),
    ("tarpaulin",           "HDPE Tarpaulin",          "tarpaulin hdpe sheet"),
    ("tent",                "Canvas Tent",             "canvas tent waterproof"),
    ("dustbin",             "Waste Bin",               "dustbin waste bin"),
    ("tractor",             "Farm Tractor",            "tractor farm"),
    ("spray pump",          "Agriculture Sprayer",     "knapsack sprayer agriculture"),
    ("desk telephone",      "Desk Telephone",          "desk telephone landline"),
    ("epabx system",        "EPABX System",            "epabx telephone exchange"),
    ("walkie talkie",       "Walkie Talkie",           "walkie talkie two way radio"),
    ("hdmi cable",          "HDMI Cable",              "hdmi cable 4k"),
    ("sedan car",           "Government Sedan Car",    "sedan car government"),
    ("suv vehicle",         "SUV MUV Vehicle",         "suv vehicle government"),
    ("ambulance",           "Ambulance BLS",           "ambulance basic life support"),
    ("bicycle",             "Bicycle",                 "bicycle roadster"),
    ("microscope",          "Binocular Microscope",    "binocular compound microscope"),
    ("weighing scale",      "Platform Weighing Scale", "platform weighing scale digital"),
    ("ph meter",            "Portable pH Meter",       "ph meter portable"),
    ("drone",               "Drone Survey",            "drone survey quadcopter"),
    ("gps device",          "Handheld GPS",            "handheld gps navigation"),
    ("total station",       "Total Station Survey",    "total station survey equipment"),
    ("bedsheet",            "Hospital Bedsheet",       "cotton bedsheet hospital"),
    ("blanket",             "Woollen Blanket",         "woollen blanket"),
    ("uniform fabric",      "Uniform Fabric",          "khaki uniform fabric cotton"),
    ("safety shoes",        "Safety Shoes",            "safety shoes isi steel toe"),
    ("safety helmet",       "Safety Helmet",           "safety helmet isi hard hat"),
    ("sanitary pad",        "Sanitary Napkin",         "sanitary napkin pad"),
    ("insecticide",         "Insecticide Spray",       "mosquito insecticide spray"),
    ("floor cleaner phenyl","Floor Cleaner Phenyl",    "floor cleaner phenyl"),
]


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
        WHERE category = ?
          AND (specifications LIKE '%gem_live_scrape%'
               OR specifications LIKE '%benchmark%'
               OR specifications LIKE '%gem_catalog_comprehensive%'
               OR specifications LIKE '%gem_verified_catalog%')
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
            cat_key, p.get("title", ""), p.get("brand", ""),
            p.get("model", p.get("title", "")),
            price, price * 1.05,
            '{"source":"gem_live_scrape_v9_searchbox"}',
            p.get("seller_type", "OEM"),
            p.get("url", GEM_BASE), ts,
        ))
    conn.commit()
    conn.close()


def parse_any_json(body) -> list:
    products = []
    items = []
    if isinstance(body, list):
        items = body
    elif isinstance(body, dict):
        for key in ("data", "products", "items", "result", "results",
                    "product_list", "search_results", "listing", "records",
                    "productList", "searchResult"):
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
                  "selling_price", "list_price", "rate", "amount", "mrp",
                  "unitListingPrice", "sellingPrice"):
            if k in item:
                try:
                    price = float(str(item[k]).replace(",", ""))
                    break
                except Exception:
                    pass
        title = ""
        for k in ("product_name", "name", "title", "item_name",
                  "product_title", "variant_name", "description",
                  "productName", "itemName"):
            if k in item and item[k]:
                title = str(item[k]).strip()
                break
        brand = ""
        for k in ("brand", "brand_name", "manufacturer", "seller_name", "make",
                  "brandName", "sellerName"):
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
                "seller_type": item.get("seller_type", item.get("sellerType", "OEM")),
                "url": url,
            })
    return products


async def extract_from_dom(page) -> list:
    """DOM fallback: extract visible product titles and prices."""
    products = []
    try:
        selectors = ["a.variant-title-link", ".product-name", ".product-title",
                     "[class*='product-title']", "[class*='product-name']", ".item-title"]
        found_sel = None
        for sel in selectors:
            try:
                await page.wait_for_selector(sel, timeout=5000)
                found_sel = sel
                break
            except Exception:
                pass
        if not found_sel:
            return []
        title_els = await page.query_selector_all(found_sel)
        price_els = []
        for psel in ["span.variant-final-price", ".final-price", ".product-price",
                     "[class*='final-price']", "[class*='product-price']", ".price"]:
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
                        "price": price_num, "seller_type": "OEM", "url": GEM_BASE,
                    })
                    log(f"  [DOM] Rs.{price_num:,.0f} -- {title[:60]}")
            except Exception:
                pass
    except Exception as ex:
        log(f"  [DOM-ERR] {ex}")
    return products


async def search_and_capture(page, cat_key: str, cat_display: str, search_query: str) -> list:
    """
    Use the GeM search box to search for products.
    This is the most human-like interaction and triggers Angular's product API.
    """
    log(f"\n--- [{cat_key}] {cat_display} | query: '{search_query}' ---")
    captured = []
    json_urls = []

    async def on_response(resp):
        if resp.status != 200:
            return
        ct = resp.headers.get("content-type", "")
        if "json" not in ct:
            return
        url = resp.url
        json_urls.append(url)
        try:
            body = await resp.json()
            prods = parse_any_json(body)
            if prods:
                log(f"  [HIT] {len(prods)} products: {url[:90]}")
                captured.extend(prods)
        except Exception:
            pass

    page.on("response", on_response)
    try:
        # Navigate to GeM base URL to ensure Angular is running
        current_url = page.url
        if "mkp.gem.gov.in" not in current_url or "search" in current_url:
            log(f"  [NAV] Navigating to GeM homepage...")
            await page.goto(GEM_BASE, timeout=30000, wait_until="domcontentloaded")
            await asyncio.sleep(4)

        # Human-like mouse movement to wake up Imperva behavioral check
        await page.mouse.move(300 + random.randint(-50, 50), 200 + random.randint(-30, 30))
        await asyncio.sleep(0.5)
        await page.mouse.move(600 + random.randint(-50, 50), 350 + random.randint(-30, 30))
        await asyncio.sleep(0.5)

        # Find the search box - try multiple selectors used by GeM
        search_sel = None
        for sel in [
            "input[name='q']",
            "input[type='search']",
            "input[placeholder*='Search']",
            "input[placeholder*='search']",
            ".search-input input",
            ".search-bar input",
            "#searchInput",
            "input.search-query",
            "input[class*='search']",
            "input[id*='search']",
        ]:
            try:
                el = await page.query_selector(sel)
                if el:
                    search_sel = sel
                    break
            except Exception:
                pass

        if not search_sel:
            # Fallback: navigate directly to search URL
            log(f"  [WARN] Search box not found, using direct URL navigation")
            search_url = f"{GEM_BASE}/search#/?q={search_query.replace(' ', '+')}&sort_by=unit_listing_price&sort_order=asc"
            await page.goto(search_url, timeout=35000, wait_until="domcontentloaded")
            await asyncio.sleep(14)
        else:
            log(f"  [SEARCH] Found search box: {search_sel}")
            # Click search box
            await page.click(search_sel)
            await asyncio.sleep(0.8)
            # Clear existing text
            await page.keyboard.press("Control+a")
            await asyncio.sleep(0.3)
            # Type query at human speed (50-100ms per char)
            for char in search_query:
                await page.keyboard.type(char)
                await asyncio.sleep(random.uniform(0.05, 0.12))
            await asyncio.sleep(1.0)
            # Press Enter
            log(f"  [ENTER] Submitting search...")
            await page.keyboard.press("Enter")
            # Wait for Angular to process search and call product API
            await asyncio.sleep(15)

        # Check results
        if json_urls:
            log(f"  [NET] {len(json_urls)} JSON calls intercepted:")
            for u in json_urls[:5]:
                log(f"    > {u[:100]}")
        else:
            log(f"  [NET] 0 JSON calls seen")

        if captured:
            log(f"  [OK] {len(captured)} products captured via API")
        else:
            log(f"  [DOM] Trying DOM fallback...")
            captured = await extract_from_dom(page)
            if captured:
                log(f"  [DOM-OK] {len(captured)} products from DOM")

    except Exception as ex:
        log(f"  [ERR] {ex}")
    finally:
        page.remove_listener("response", on_response)

    return captured


def launch_chrome():
    """Kill Chrome and relaunch with remote debugging port."""
    log("[CHROME] Killing existing Chrome processes...")
    subprocess.run(["taskkill", "/f", "/im", "chrome.exe"], capture_output=True, shell=True)
    time.sleep(3)

    log(f"[CHROME] Launching Chrome 150 with --remote-debugging-port=9222")
    proc = subprocess.Popen([
        CHROME_EXE,
        "--remote-debugging-port=9222",
        "--remote-allow-origins=*",
        f"--user-data-dir={CHROME_PROFILE}",
        "--no-first-run",
        "--no-default-browser-check",
        "--start-maximized",
        GEM_BASE,   # Open GeM directly so Angular starts loading
    ])

    log("[CHROME] Waiting for debug port 9222...")
    for i in range(25):
        time.sleep(1)
        try:
            with socket.create_connection(("127.0.0.1", 9222), timeout=1):
                log(f"  [OK] Port 9222 ready after {i+1}s")
                break
        except (ConnectionRefusedError, OSError):
            if i % 5 == 4:
                log(f"  [WAIT] Still waiting ({i+1}s)...")
    else:
        log("  [WARN] Port 9222 not ready after 25s, continuing...")

    time.sleep(2)
    return proc


async def main():
    log("=" * 65)
    log(f"GeM Scraper v9 (Real Chrome + Search Box)")
    log(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Categories: {len(CATEGORIES)} | Delay: 12-16s per category")
    log("=" * 65)

    ensure_table()
    chrome_proc = launch_chrome()

    total_saved = 0
    total_failed = 0
    summary = []

    async with async_playwright() as pw:
        log(f"\n[CONNECT] Connecting to Chrome at {CDP_URL}...")
        try:
            browser = await pw.chromium.connect_over_cdp(CDP_URL)
            log(f"  [OK] Connected! Version: {browser.version}")
        except Exception as ex:
            log(f"  [ERR] {ex}")
            chrome_proc.terminate()
            return

        ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()

        # Let GeM finish loading
        log("\n[WARMUP] Waiting for GeM to fully load...")
        try:
            await page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        await asyncio.sleep(5)
        title = await page.title()
        log(f"  [OK] Page loaded: {title[:60]}")

        # Human interaction warmup (scroll the homepage)
        await page.evaluate("window.scrollTo({top:400,behavior:'smooth'})")
        await asyncio.sleep(2)
        await page.evaluate("window.scrollTo({top:0,behavior:'smooth'})")
        await asyncio.sleep(2)

        # Scrape categories
        log(f"\n[START] Processing {len(CATEGORIES)} categories...\n")
        for idx, (cat_key, cat_display, search_query) in enumerate(CATEGORIES, 1):
            log(f"[{idx:03d}/{len(CATEGORIES):03d}] {cat_display}")

            prods = await search_and_capture(page, cat_key, cat_display, search_query)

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
                delay = random.uniform(10, 14)
                log(f"  [WAIT] {delay:.1f}s...\n")
                await asyncio.sleep(delay)

        await browser.close()

    try:
        chrome_proc.terminate()
    except Exception:
        pass

    # Final report
    log("\n" + "=" * 65)
    log("COMPLETE - FINAL SUMMARY")
    log("=" * 65)
    ok = [(c, n) for c, n, s in summary if s == "OK"]
    fail = [c for c, n, s in summary if s == "FAIL"]
    log(f"  SUCCESS: {len(ok)} categories")
    for c, n in ok:
        log(f"    [OK]  {c:<45}: {n} products")
    log(f"\n  FAILED: {len(fail)} categories")
    for c in fail:
        log(f"    [--] {c}")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM gem_catalog_products")
    total_db = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT category) FROM gem_catalog_products")
    cats_db = c.fetchone()[0]
    conn.close()
    log(f"\n  This run: {total_saved} products | Failed: {total_failed}")
    log(f"  DB Total: {total_db} products in {cats_db} categories")
    log("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
