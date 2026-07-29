import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
GeM Scraper v8 - Attach to Running Chrome via Remote Debugging
==============================================================
Root cause summary of all previous failures:
  - Playwright Chromium: fingerprinted as bot by Imperva WAF
  - launch_persistent_context w/ Chrome 150: hangs (version mismatch)

v8 solution - 2-step:
  Step 1: Launch YOUR real Chrome 150 via subprocess with --remote-debugging-port=9222
          (Chrome starts completely normally, no automation flags)
  Step 2: Playwright connects to it via connect_over_cdp()
          (Playwright just observes, doesn't control launch)
  Result: Real Chrome, your profile, your cookies, no bot fingerprint

USAGE:
  Just run: .\\venv\\Scripts\\python.exe scripts\\scrape_gem_v8.py
  (The script closes Chrome, reopens it with debug port, then connects)
"""

import asyncio
import json
import re
import sqlite3
import random
import subprocess
import time
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

CHROME_EXE = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
# Use a temporary profile to avoid profile-lock (real Chrome profile stays locked while Chrome 150 is running)
# The scraper will load GeM fresh — WAF sees real Chrome 150, not Playwright Chromium
CHROME_PROFILE = r"C:\cg-eproc-chatbot\tmp_chrome_profile"
CDP_URL = "http://127.0.0.1:9222"

DB_PATH = Path("c:/cg-eproc-chatbot/backend/data/gem_catalog.db")
LOG_FILE = Path("c:/cg-eproc-chatbot/scripts/scrape_gem_v8.log")
LOG_FILE.write_text("", encoding="utf-8")

GEM_BASE = "https://mkp.gem.gov.in"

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
    ("mcb", "MCB Circuit Breaker",
     "search#/?q=miniature+circuit+breaker+mcb&sort_by=unit_listing_price&sort_order=asc"),
    ("mccb", "MCCB Circuit Breaker",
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
    # FURNITURE
    ("revolving chair", "Revolving Office Chair",
     "furniture-and-furnishings-accommodation-furniture-furniture-revolving-chair-v3-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("executive table", "Executive Office Table",
     "furniture-executive-table/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("steel almirah", "Steel Almirah",
     "search#/?q=steel+almirah&sort_by=unit_listing_price&sort_order=asc"),
    ("sofa set", "Sofa Set",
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
    ("metal detector", "Metal Detector",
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
    ("pulse oximeter", "Pulse Oximeter",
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
    ("safety helmet", "Safety Helmet ISI",
     "search#/?q=safety+helmet+isi&sort_by=unit_listing_price&sort_order=asc"),
    ("sanitary pad", "Sanitary Napkin Pad",
     "search#/?q=sanitary+napkin&sort_by=unit_listing_price&sort_order=asc"),
    # SANITATION
    ("insecticide", "Mosquito Insecticide Spray",
     "search#/?q=mosquito+insecticide&sort_by=unit_listing_price&sort_order=asc"),
    ("floor cleaner phenyl", "Floor Cleaner Phenyl",
     "search#/?q=floor+cleaner+phenyl&sort_by=unit_listing_price&sort_order=asc"),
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
            '{"source":"gem_live_scrape_v8_cdp_attach"}',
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
                    "product_list", "search_results", "listing", "records"):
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
                  "product_title", "variant_name", "description"):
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
        url = item.get("product_url", item.get("url", GEM_BASE))
        if price > 0 and title:
            products.append({
                "title": title, "brand": brand, "model": title,
                "price": price,
                "seller_type": item.get("seller_type", "OEM"),
                "url": url,
            })
    return products


async def extract_from_dom(page) -> list:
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


async def scrape_one(page, cat_key: str, cat_display: str, hash_route: str) -> list:
    log(f"\n--- [{cat_key}] {cat_display} ---")
    captured = []
    json_urls = []

    full_url = f"{GEM_BASE}/{hash_route}"

    async def on_response(resp):
        if resp.status != 200:
            return
        ct = resp.headers.get("content-type", "")
        if "json" not in ct:
            return
        json_urls.append(resp.url)
        try:
            body = await resp.json()
            prods = parse_any_json(body)
            if prods:
                log(f"  [HIT] {len(prods)} products: {resp.url[:90]}")
                captured.extend(prods)
        except Exception:
            pass

    page.on("response", on_response)
    try:
        await page.goto(full_url, timeout=40000, wait_until="networkidle")
        await asyncio.sleep(6)

        if not captured:
            # Push hash explicitly via JS
            await page.evaluate(f"window.location.href = '{full_url}'")
            await asyncio.sleep(10)

        if json_urls:
            log(f"  [NET] {len(json_urls)} JSON calls intercepted:")
            for u in json_urls[:5]:
                log(f"    > {u[:100]}")
        else:
            log(f"  [NET] 0 JSON calls seen")

        if captured:
            log(f"  [OK] {len(captured)} products via network")
        else:
            log(f"  [DOM] Trying DOM fallback...")
            captured = await extract_from_dom(page)
    except Exception as ex:
        log(f"  [ERR] {ex}")
    finally:
        page.remove_listener("response", on_response)

    return captured


def launch_chrome_debug():
    """Kill Chrome and relaunch with remote debugging port."""
    import socket
    log("[CHROME] Killing any running Chrome processes...")
    subprocess.run(["taskkill", "/f", "/im", "chrome.exe"],
                   capture_output=True, shell=True)
    time.sleep(3)

    log(f"[CHROME] Launching Chrome 150 with --remote-debugging-port=9222")
    log(f"[CHROME] Profile: {CHROME_PROFILE}")
    chrome_proc = subprocess.Popen([
        CHROME_EXE,
        "--remote-debugging-port=9222",
        "--remote-allow-origins=*",
        f"--user-data-dir={CHROME_PROFILE}",
        "--no-first-run",
        "--no-default-browser-check",
        "--start-maximized",
        "about:blank",
    ])

    # Wait until port 9222 is actually open (up to 20s)
    log("[CHROME] Waiting for debug port 9222 to open...")
    for i in range(20):
        time.sleep(1)
        try:
            with socket.create_connection(("127.0.0.1", 9222), timeout=1):
                log(f"  [OK] Port 9222 open after {i+1}s")
                break
        except (ConnectionRefusedError, OSError):
            if i % 5 == 4:
                log(f"  [WAIT] Still waiting... ({i+1}s)")
    else:
        log("  [WARN] Port 9222 did not open in 20s, trying anyway...")

    time.sleep(2)  # Extra buffer for Chrome to finish initializing
    return chrome_proc


async def main():
    log("=" * 65)
    log(f"GeM Scraper v8 (CDP Attach to Real Chrome)")
    log(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Categories: {len(CATEGORIES)} | Delay: 12-16s per category")
    log("=" * 65)

    ensure_table()

    # Step 1: Launch Chrome with debug port
    chrome_proc = launch_chrome_debug()

    total_saved = 0
    failed = 0
    summary = []

    async with async_playwright() as pw:
        log(f"\n[CONNECT] Connecting Playwright to Chrome at {CDP_URL}...")
        try:
            browser = await pw.chromium.connect_over_cdp(CDP_URL)
            log(f"  [OK] Connected! Chrome version: {browser.version}")
        except Exception as ex:
            log(f"  [ERR] Cannot connect to Chrome: {ex}")
            log("  Is Chrome running? Check if port 9222 is open.")
            chrome_proc.terminate()
            return

        # Get the default context and page
        contexts = browser.contexts
        if contexts:
            context = contexts[0]
            pages = context.pages
            page = pages[0] if pages else await context.new_page()
        else:
            context = await browser.new_context()
            page = await context.new_page()

        # Warm up on GeM homepage
        log("\n[WARMUP] Opening GeM homepage to get valid session...")
        try:
            await page.goto(GEM_BASE, timeout=30000, wait_until="domcontentloaded")
            await asyncio.sleep(8)
            await page.mouse.move(400, 300)
            await asyncio.sleep(2)
            await page.evaluate("window.scrollTo({top:500,behavior:'smooth'})")
            await asyncio.sleep(5)
            title = await page.title()
            log(f"  [OK] Page title: {title[:60]}")
        except Exception as ex:
            log(f"  [WARN] {ex}")

        # Scrape all categories
        log(f"\n[START] Scraping {len(CATEGORIES)} categories...\n")
        for idx, (cat_key, cat_display, hash_route) in enumerate(CATEGORIES, 1):
            log(f"[{idx:03d}/{len(CATEGORIES):03d}] {cat_display}")
            prods = await scrape_one(page, cat_key, cat_display, hash_route)

            if prods:
                save_products(cat_key, prods)
                total_saved += len(prods)
                summary.append((cat_display, len(prods), "OK"))
                log(f"  [SAVE] {len(prods)} products saved for [{cat_key}]")
            else:
                failed += 1
                summary.append((cat_display, 0, "FAIL"))
                log(f"  [SKIP] No data for [{cat_key}]")

            if idx < len(CATEGORIES):
                delay = random.uniform(12, 16)
                log(f"  [WAIT] {delay:.1f}s...\n")
                await asyncio.sleep(delay)

        await browser.close()

    # Kill Chrome
    try:
        chrome_proc.terminate()
    except Exception:
        pass

    # Final report
    log("\n" + "=" * 65)
    log("COMPLETE - FINAL SUMMARY")
    log("=" * 65)
    ok = [(c, n) for c, n, s in summary if s == "OK"]
    fail = [(c, n) for c, n, s in summary if s == "FAIL"]
    log(f"  SUCCESS: {len(ok)} categories")
    for c, n in ok:
        log(f"    [OK] {c:<45}: {n} products")
    log(f"  FAILED:  {len(fail)} categories")
    for c, _ in fail:
        log(f"    [--] {c}")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM gem_catalog_products")
    total_db = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT category) FROM gem_catalog_products")
    cats_db = c.fetchone()[0]
    conn.close()
    log(f"\n  This run: {total_saved} products scraped | {failed} failed")
    log(f"  DB Total: {total_db} products in {cats_db} categories")
    log("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
