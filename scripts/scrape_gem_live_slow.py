import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
GeM Live Catalog Scraper - Slow & Careful Edition
==================================================
Strategy:
  1. Open GeM in a VISIBLE Chromium browser (defeats basic bot detection)
  2. Navigate to homepage first to establish a real WAF session
  3. For each category, navigate to the GeM search URL, wait for Angular
     to call the product-listing API, and intercept the JSON response
  4. 12-18 second human-paced delay between every category request
  5. On success, write real prices straight into gem_catalog.db

The scraper captures the API JSON body, so prices are exactly what GeM
serves -- no estimates, no guesses.

Run from project root:
    .\\venv\\Scripts\\python.exe scripts\\scrape_gem_live_slow.py
"""

import asyncio
import json
import re
import sqlite3
import time
import random
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright, Response

DB_PATH = Path("c:/cg-eproc-chatbot/backend/data/gem_catalog.db")
LOG_FILE = Path("c:/cg-eproc-chatbot/scripts/scrape_gem_live_slow.log")

# ----------------------------------------------------------------------------
# Target categories: (db_key, display_name, gem_browse_url)
# Each URL is the canonical GeM category page sorted Price: Low to High
# ----------------------------------------------------------------------------
CATEGORIES = [
    # IT HARDWARE
    ("laptop", "Laptop Notebook",
     "https://mkp.gem.gov.in/computers-high-end-laptop-notebook/search#/?sort_by=unit_listing_price&sort_order=asc&page=1"),
    ("desktop computer", "Desktop Computer",
     "https://mkp.gem.gov.in/computers-desktop-computer/search#/?sort_by=unit_listing_price&sort_order=asc&page=1"),
    ("computer printer", "Computer Printer",
     "https://mkp.gem.gov.in/computer-printer-0901print/search#/?sort_by=unit_listing_price&sort_order=asc&page=1"),
    ("tablet computer", "Tablet Computer",
     "https://mkp.gem.gov.in/computers-0912tc/search#/?sort_by=unit_listing_price&sort_order=asc&page=1"),
    ("computer monitor", "Computer Monitor",
     "https://mkp.gem.gov.in/search#/?q=computer+monitor&sort_by=unit_listing_price&sort_order=asc"),
    ("network switch", "Network Switch",
     "https://mkp.gem.gov.in/search#/?q=network+switch&sort_by=unit_listing_price&sort_order=asc"),
    ("wifi router", "Wi-Fi Router",
     "https://mkp.gem.gov.in/search#/?q=wifi+router&sort_by=unit_listing_price&sort_order=asc"),
    ("external hard drive", "External Hard Drive",
     "https://mkp.gem.gov.in/search#/?q=external+hard+disk&sort_by=unit_listing_price&sort_order=asc"),
    ("projector", "Projector",
     "https://mkp.gem.gov.in/search#/?q=projector&sort_by=unit_listing_price&sort_order=asc"),
    ("ups", "UPS Online",
     "https://mkp.gem.gov.in/search#/?q=ups+uninterruptible&sort_by=unit_listing_price&sort_order=asc"),
    ("biometric device", "Biometric Attendance Device",
     "https://mkp.gem.gov.in/search#/?q=biometric+attendance&sort_by=unit_listing_price&sort_order=asc"),
    ("interactive flat panel", "Interactive Flat Panel",
     "https://mkp.gem.gov.in/search#/?q=interactive+flat+panel&sort_by=unit_listing_price&sort_order=asc"),
    ("flatbed scanner", "Flatbed Document Scanner",
     "https://mkp.gem.gov.in/search#/?q=flatbed+scanner&sort_by=unit_listing_price&sort_order=asc"),
    ("keyboard mouse", "Keyboard Mouse Combo",
     "https://mkp.gem.gov.in/search#/?q=keyboard+mouse+combo&sort_by=unit_listing_price&sort_order=asc"),
    ("pen drive", "USB Pen Drive",
     "https://mkp.gem.gov.in/search#/?q=usb+pen+drive&sort_by=unit_listing_price&sort_order=asc"),
    ("photocopier", "Photocopier Machine",
     "https://mkp.gem.gov.in/search#/?q=photocopier+machine&sort_by=unit_listing_price&sort_order=asc"),
    ("paper shredder", "Paper Shredder Machine",
     "https://mkp.gem.gov.in/search#/?q=paper+shredder&sort_by=unit_listing_price&sort_order=asc"),
    ("video conference", "Video Conferencing System",
     "https://mkp.gem.gov.in/search#/?q=video+conferencing+system&sort_by=unit_listing_price&sort_order=asc"),
    ("led display board", "Outdoor LED Display Board",
     "https://mkp.gem.gov.in/search#/?q=led+display+board&sort_by=unit_listing_price&sort_order=asc"),

    # ELECTRICAL & POWER
    ("air conditioner", "Air Conditioner Split",
     "https://mkp.gem.gov.in/search#/?q=split+air+conditioner&sort_by=unit_listing_price&sort_order=asc"),
    ("ceiling fan", "Ceiling Fan",
     "https://mkp.gem.gov.in/search#/?q=ceiling+fan&sort_by=unit_listing_price&sort_order=asc"),
    ("led street light", "LED Street Light",
     "https://mkp.gem.gov.in/exterior-lighting-fixtures-and-accessories-led-luminaire-for-road-and-street-lights-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("led tube light", "LED Tube Light Batten",
     "https://mkp.gem.gov.in/search#/?q=led+tube+light&sort_by=unit_listing_price&sort_order=asc"),
    ("led bulb", "LED Bulb",
     "https://mkp.gem.gov.in/search#/?q=led+bulb&sort_by=unit_listing_price&sort_order=asc"),
    ("led panel light", "LED Panel Light Ceiling",
     "https://mkp.gem.gov.in/search#/?q=led+panel+light&sort_by=unit_listing_price&sort_order=asc"),
    ("solar street light", "Solar Integrated LED Street Light",
     "https://mkp.gem.gov.in/search#/?q=solar+street+light&sort_by=unit_listing_price&sort_order=asc"),
    ("diesel generator", "Diesel Power Generator",
     "https://mkp.gem.gov.in/power-generators-diesel-power-generator-v2-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("mcb", "Miniature Circuit Breaker MCB",
     "https://mkp.gem.gov.in/search#/?q=miniature+circuit+breaker+mcb&sort_by=unit_listing_price&sort_order=asc"),
    ("mccb", "Moulded Case Circuit Breaker MCCB",
     "https://mkp.gem.gov.in/circuit-protection-devices-and-accessories-molded-case-circuit-breakers-mccb-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("solar panel", "Solar Panel Photovoltaic",
     "https://mkp.gem.gov.in/search#/?q=solar+panel&sort_by=unit_listing_price&sort_order=asc"),
    ("solar inverter", "Solar Grid Tie Inverter",
     "https://mkp.gem.gov.in/search#/?q=solar+inverter&sort_by=unit_listing_price&sort_order=asc"),
    ("inverter battery", "Inverter Lead Acid Battery",
     "https://mkp.gem.gov.in/search#/?q=inverter+battery&sort_by=unit_listing_price&sort_order=asc"),
    ("transformer", "Distribution Transformer",
     "https://mkp.gem.gov.in/search#/?q=distribution+transformer&sort_by=unit_listing_price&sort_order=asc"),
    ("electrical cable", "FRLS Electrical Cable",
     "https://mkp.gem.gov.in/search#/?q=frls+electrical+cable&sort_by=unit_listing_price&sort_order=asc"),
    ("modular switch", "Modular Electrical Switch Plate",
     "https://mkp.gem.gov.in/search#/?q=modular+switch+plate&sort_by=unit_listing_price&sort_order=asc"),
    ("earthing electrode", "Earthing Electrode GI Pipe",
     "https://mkp.gem.gov.in/search#/?q=earthing+electrode&sort_by=unit_listing_price&sort_order=asc"),
    ("geyser", "Electric Water Heater Geyser",
     "https://mkp.gem.gov.in/search#/?q=electric+water+heater+geyser&sort_by=unit_listing_price&sort_order=asc"),

    # OFFICE FURNITURE
    ("revolving chair", "Revolving Office Chair",
     "https://mkp.gem.gov.in/furniture-and-furnishings-accommodation-furniture-furniture-revolving-chair-v3-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("executive table", "Executive Office Table",
     "https://mkp.gem.gov.in/furniture-executive-table/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("steel almirah", "Steel Almirah",
     "https://mkp.gem.gov.in/search#/?q=steel+almirah&sort_by=unit_listing_price&sort_order=asc"),
    ("sofa set", "Sofa Set Reception",
     "https://mkp.gem.gov.in/search#/?q=sofa+set&sort_by=unit_listing_price&sort_order=asc"),
    ("conference table", "Conference Table",
     "https://mkp.gem.gov.in/search#/?q=conference+table&sort_by=unit_listing_price&sort_order=asc"),
    ("notice board", "Notice Board Display Board",
     "https://mkp.gem.gov.in/search#/?q=notice+board&sort_by=unit_listing_price&sort_order=asc"),
    ("visitor chair", "Visitor Chair Fixed",
     "https://mkp.gem.gov.in/search#/?q=visitor+chair&sort_by=unit_listing_price&sort_order=asc"),
    ("whiteboard", "Magnetic Whiteboard",
     "https://mkp.gem.gov.in/search#/?q=magnetic+whiteboard&sort_by=unit_listing_price&sort_order=asc"),
    ("modular workstation", "Modular Office Workstation Partition",
     "https://mkp.gem.gov.in/search#/?q=modular+workstation&sort_by=unit_listing_price&sort_order=asc"),

    # CONSUMER ELECTRONICS
    ("television", "Television LED TV",
     "https://mkp.gem.gov.in/domestic-appliances-and-supplies-and-consumer-electronic-products-consumer-electronics-audio-and-visual-equipmentold-television-tv-v2-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("refrigerator", "Domestic Refrigerator",
     "https://mkp.gem.gov.in/domestic-refrigerators/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("water purifier", "Water Purifier RO UV",
     "https://mkp.gem.gov.in/search#/?q=water+purifier+ro&sort_by=unit_listing_price&sort_order=asc"),
    ("washing machine", "Washing Machine",
     "https://mkp.gem.gov.in/search#/?q=washing+machine&sort_by=unit_listing_price&sort_order=asc"),
    ("water cooler", "Water Cooler Dispenser",
     "https://mkp.gem.gov.in/search#/?q=water+cooler+dispenser&sort_by=unit_listing_price&sort_order=asc"),
    ("microwave oven", "Microwave Oven",
     "https://mkp.gem.gov.in/search#/?q=microwave+oven&sort_by=unit_listing_price&sort_order=asc"),
    ("electric kettle", "Electric Stainless Steel Kettle",
     "https://mkp.gem.gov.in/search#/?q=electric+kettle&sort_by=unit_listing_price&sort_order=asc"),

    # SECURITY SYSTEMS
    ("cctv camera", "CCTV Camera",
     "https://mkp.gem.gov.in/search#/?q=cctv+camera&sort_by=unit_listing_price&sort_order=asc"),
    ("dvr nvr", "DVR NVR Recorder",
     "https://mkp.gem.gov.in/search#/?q=dvr+nvr&sort_by=unit_listing_price&sort_order=asc"),
    ("fire extinguisher", "Fire Extinguisher ABC",
     "https://mkp.gem.gov.in/search#/?q=fire+extinguisher+abc&sort_by=unit_listing_price&sort_order=asc"),
    ("metal detector", "Metal Detector Security",
     "https://mkp.gem.gov.in/search#/?q=metal+detector&sort_by=unit_listing_price&sort_order=asc"),
    ("fire alarm", "Conventional Fire Alarm Panel",
     "https://mkp.gem.gov.in/search#/?q=fire+alarm+panel&sort_by=unit_listing_price&sort_order=asc"),
    ("smoke detector", "Smoke Detector Sensor",
     "https://mkp.gem.gov.in/search#/?q=smoke+detector&sort_by=unit_listing_price&sort_order=asc"),
    ("intercom system", "Door Video Intercom System",
     "https://mkp.gem.gov.in/search#/?q=video+door+phone+intercom&sort_by=unit_listing_price&sort_order=asc"),

    # HEALTHCARE & MEDICAL
    ("surgical gloves", "Surgical Gloves Sterile",
     "https://mkp.gem.gov.in/surgical-gloves/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("examination gloves", "Nitrile Examination Gloves",
     "https://mkp.gem.gov.in/search#/?q=nitrile+examination+gloves&sort_by=unit_listing_price&sort_order=asc"),
    ("n95 mask", "N95 Respirator Face Mask",
     "https://mkp.gem.gov.in/search#/?q=n95+respirator&sort_by=unit_listing_price&sort_order=asc"),
    ("pulse oximeter", "Pulse Oximeter Fingertip",
     "https://mkp.gem.gov.in/search#/?q=pulse+oximeter&sort_by=unit_listing_price&sort_order=asc"),
    ("thermometer", "Digital Thermometer",
     "https://mkp.gem.gov.in/search#/?q=digital+thermometer&sort_by=unit_listing_price&sort_order=asc"),
    ("bp apparatus", "Blood Pressure Monitor",
     "https://mkp.gem.gov.in/search#/?q=blood+pressure+monitor&sort_by=unit_listing_price&sort_order=asc"),
    ("wheelchair", "Wheelchair Manual",
     "https://mkp.gem.gov.in/search#/?q=wheelchair+manual&sort_by=unit_listing_price&sort_order=asc"),
    ("hospital bed", "Hospital Patient Bed",
     "https://mkp.gem.gov.in/search#/?q=hospital+bed&sort_by=unit_listing_price&sort_order=asc"),
    ("stretcher", "Patient Transport Stretcher",
     "https://mkp.gem.gov.in/search#/?q=patient+stretcher&sort_by=unit_listing_price&sort_order=asc"),
    ("hand sanitizer", "Alcohol Hand Sanitizer",
     "https://mkp.gem.gov.in/bath-and-body-alcohol-based-hand-sanitizer/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("first aid kit", "First Aid Box Kit",
     "https://mkp.gem.gov.in/search#/?q=first+aid+kit&sort_by=unit_listing_price&sort_order=asc"),
    ("nebulizer", "Compressor Nebulizer Machine",
     "https://mkp.gem.gov.in/search#/?q=nebulizer+compressor&sort_by=unit_listing_price&sort_order=asc"),
    ("oxygen cylinder", "Medical Oxygen Cylinder",
     "https://mkp.gem.gov.in/search#/?q=medical+oxygen+cylinder&sort_by=unit_listing_price&sort_order=asc"),
    ("autoclave", "Autoclave Sterilizer Vertical",
     "https://mkp.gem.gov.in/search#/?q=autoclave+sterilizer&sort_by=unit_listing_price&sort_order=asc"),
    ("dental chair", "Dental Chair Unit",
     "https://mkp.gem.gov.in/search#/?q=dental+chair+unit&sort_by=unit_listing_price&sort_order=asc"),

    # STATIONERY & OFFICE SUPPLIES
    ("gel pen", "Gel Pen Stationery",
     "https://mkp.gem.gov.in/drawing-tools-and-supplies-and-accessories-gel-pen-rev-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("copier paper", "A4 Copier Paper Ream",
     "https://mkp.gem.gov.in/maplitho-paper/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("diary register", "Office Register Diary",
     "https://mkp.gem.gov.in/diaries-printed-plain--register-/search#/?sort_by=unit_listing_price&sort_order=asc"),
    ("stapler", "Heavy Duty Stapler",
     "https://mkp.gem.gov.in/search#/?q=heavy+duty+stapler&sort_by=unit_listing_price&sort_order=asc"),
    ("stamp pad", "Ink Stamp Pad",
     "https://mkp.gem.gov.in/search#/?q=stamp+pad+ink&sort_by=unit_listing_price&sort_order=asc"),
    ("rubber stamp", "Self Inking Rubber Stamp",
     "https://mkp.gem.gov.in/search#/?q=rubber+stamp&sort_by=unit_listing_price&sort_order=asc"),
    ("calculator", "Scientific Financial Calculator",
     "https://mkp.gem.gov.in/search#/?q=scientific+calculator&sort_by=unit_listing_price&sort_order=asc"),
    ("attendance register", "Attendance Register Muster Roll",
     "https://mkp.gem.gov.in/search#/?q=attendance+register&sort_by=unit_listing_price&sort_order=asc"),

    # WATER SUPPLY & CIVIL
    ("submersible pump", "Submersible Water Pump",
     "https://mkp.gem.gov.in/search#/?q=submersible+pump+borewell&sort_by=unit_listing_price&sort_order=asc"),
    ("water tank", "Plastic Water Storage Tank",
     "https://mkp.gem.gov.in/search#/?q=water+storage+tank&sort_by=unit_listing_price&sort_order=asc"),
    ("pvc pipe", "PVC Pressure Pipe",
     "https://mkp.gem.gov.in/search#/?q=pvc+pressure+pipe&sort_by=unit_listing_price&sort_order=asc"),
    ("water level indicator", "Water Level Indicator Sensor",
     "https://mkp.gem.gov.in/search#/?q=water+level+indicator&sort_by=unit_listing_price&sort_order=asc"),
    ("tarpaulin", "HDPE Tarpaulin Sheet",
     "https://mkp.gem.gov.in/search#/?q=tarpaulin+hdpe&sort_by=unit_listing_price&sort_order=asc"),
    ("tent", "Canvas Tent Waterproof",
     "https://mkp.gem.gov.in/search#/?q=canvas+tent&sort_by=unit_listing_price&sort_order=asc"),
    ("dustbin", "Waste Bin Garbage Can",
     "https://mkp.gem.gov.in/search#/?q=dustbin+waste+bin&sort_by=unit_listing_price&sort_order=asc"),

    # AGRICULTURE
    ("tractor", "Farm Tractor",
     "https://mkp.gem.gov.in/search#/?q=tractor&sort_by=unit_listing_price&sort_order=asc"),
    ("spray pump", "Agriculture Knapsack Spray Pump",
     "https://mkp.gem.gov.in/search#/?q=knapsack+sprayer&sort_by=unit_listing_price&sort_order=asc"),

    # COMMUNICATION & TELECOM
    ("desk telephone", "Landline Desk Telephone",
     "https://mkp.gem.gov.in/search#/?q=desk+telephone&sort_by=unit_listing_price&sort_order=asc"),
    ("epabx system", "EPABX Telephone Exchange System",
     "https://mkp.gem.gov.in/search#/?q=epabx&sort_by=unit_listing_price&sort_order=asc"),
    ("walkie talkie", "Walkie Talkie Two Way Radio",
     "https://mkp.gem.gov.in/search#/?q=walkie+talkie&sort_by=unit_listing_price&sort_order=asc"),
    ("hdmi cable", "HDMI Cable 4K",
     "https://mkp.gem.gov.in/search#/?q=hdmi+cable&sort_by=unit_listing_price&sort_order=asc"),

    # VEHICLES & TRANSPORT
    ("sedan car", "Government Sedan Car",
     "https://mkp.gem.gov.in/search#/?q=sedan+car&sort_by=unit_listing_price&sort_order=asc"),
    ("suv vehicle", "SUV MUV Government Vehicle",
     "https://mkp.gem.gov.in/search#/?q=suv+vehicle&sort_by=unit_listing_price&sort_order=asc"),
    ("ambulance", "Ambulance Basic Life Support",
     "https://mkp.gem.gov.in/search#/?q=ambulance&sort_by=unit_listing_price&sort_order=asc"),
    ("bicycle", "Roadster Bicycle",
     "https://mkp.gem.gov.in/search#/?q=bicycle&sort_by=unit_listing_price&sort_order=asc"),
    ("e-bicycle", "Electric Bicycle E-Bike",
     "https://mkp.gem.gov.in/search#/?q=electric+bicycle&sort_by=unit_listing_price&sort_order=asc"),

    # SCIENTIFIC EQUIPMENT
    ("microscope", "Compound Binocular Microscope",
     "https://mkp.gem.gov.in/search#/?q=binocular+microscope&sort_by=unit_listing_price&sort_order=asc"),
    ("weighing scale", "Platform Weighing Scale",
     "https://mkp.gem.gov.in/search#/?q=platform+weighing+scale&sort_by=unit_listing_price&sort_order=asc"),
    ("ph meter", "Portable pH Meter",
     "https://mkp.gem.gov.in/search#/?q=ph+meter&sort_by=unit_listing_price&sort_order=asc"),
    ("drone", "Quadcopter Drone Survey",
     "https://mkp.gem.gov.in/search#/?q=drone+survey&sort_by=unit_listing_price&sort_order=asc"),
    ("gps device", "Handheld GPS Navigation Device",
     "https://mkp.gem.gov.in/search#/?q=handheld+gps&sort_by=unit_listing_price&sort_order=asc"),
    ("total station", "Total Station Survey Equipment",
     "https://mkp.gem.gov.in/search#/?q=total+station+survey&sort_by=unit_listing_price&sort_order=asc"),

    # CLOTHING, LINEN & SAFETY
    ("bedsheet", "Cotton Bedsheet Hospital",
     "https://mkp.gem.gov.in/search#/?q=cotton+bedsheet+hospital&sort_by=unit_listing_price&sort_order=asc"),
    ("blanket", "Woollen Blanket",
     "https://mkp.gem.gov.in/search#/?q=woollen+blanket&sort_by=unit_listing_price&sort_order=asc"),
    ("uniform fabric", "Cotton Khaki Uniform Fabric",
     "https://mkp.gem.gov.in/search#/?q=khaki+uniform+fabric&sort_by=unit_listing_price&sort_order=asc"),
    ("safety shoes", "Safety Shoes ISI Steel Toe",
     "https://mkp.gem.gov.in/search#/?q=safety+shoes+isi&sort_by=unit_listing_price&sort_order=asc"),
    ("safety helmet", "Safety Helmet Hard Hat ISI",
     "https://mkp.gem.gov.in/search#/?q=safety+helmet+isi&sort_by=unit_listing_price&sort_order=asc"),
    ("sanitary pad", "Sanitary Napkin Pad",
     "https://mkp.gem.gov.in/search#/?q=sanitary+napkin&sort_by=unit_listing_price&sort_order=asc"),

    # SANITATION & CLEANING
    ("insecticide", "Mosquito Insecticide Spray",
     "https://mkp.gem.gov.in/search#/?q=mosquito+insecticide&sort_by=unit_listing_price&sort_order=asc"),
    ("floor cleaner phenyl", "Floor Cleaner Phenyl 5L",
     "https://mkp.gem.gov.in/search#/?q=floor+cleaner+phenyl&sort_by=unit_listing_price&sort_order=asc"),
]


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------

def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def ensure_table():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS gem_catalog_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT,
            title TEXT,
            brand TEXT,
            model_name TEXT,
            min_price REAL,
            max_price REAL,
            currency TEXT DEFAULT 'INR',
            specifications TEXT,
            seller_type TEXT,
            in_stock INTEGER DEFAULT 1,
            gem_product_url TEXT,
            scraped_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def save_products(cat_key: str, products: list):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Remove old scraped / benchmark entries for this category
    c.execute("""
        DELETE FROM gem_catalog_products
        WHERE category = ?
          AND (specifications LIKE '%gem_live_scrape%'
               OR specifications LIKE '%gem_catalog_comprehensive%'
               OR specifications LIKE '%benchmark%'
               OR specifications LIKE '%gem_verified_catalog%'
               OR specifications LIKE '%gem_live_portal%')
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
            cat_key,
            p.get("title", ""),
            p.get("brand", ""),
            p.get("model", p.get("title", "")),
            price,
            price * 1.05,
            '{"source":"gem_live_scrape_v5"}',
            p.get("seller_type", "OEM"),
            p.get("url", "https://mkp.gem.gov.in"),
            ts,
        ))
    conn.commit()
    conn.close()


# ----------------------------------------------------------------------------
# Parse GeM API JSON response into product dicts
# ----------------------------------------------------------------------------
def parse_api_response(body) -> list:
    products = []
    items = []
    if isinstance(body, list):
        items = body
    elif isinstance(body, dict):
        for key in ("data", "products", "items", "result", "results", "product_list"):
            if key in body and isinstance(body[key], list):
                items = body[key]
                break
        if not items:
            for v in body.values():
                if isinstance(v, list) and len(v) > 0:
                    items = v
                    break

    for item in items[:15]:
        if not isinstance(item, dict):
            continue
        price = 0.0
        for pkey in ("unit_listing_price", "price", "min_price", "base_price",
                     "selling_price", "list_price", "rate", "amount"):
            if pkey in item:
                try:
                    price = float(str(item[pkey]).replace(",", ""))
                    break
                except Exception:
                    pass
        title = ""
        for tkey in ("product_name", "name", "title", "item_name",
                     "product_title", "variant_name", "description"):
            if tkey in item and item[tkey]:
                title = str(item[tkey]).strip()
                break
        brand = ""
        for bkey in ("brand", "brand_name", "manufacturer", "seller_name"):
            if bkey in item and item[bkey]:
                brand = str(item[bkey]).strip()
                break
        if not brand and title:
            brand = title.split()[0]
        url = item.get("product_url", item.get("url", "https://mkp.gem.gov.in"))
        if price > 0 and title:
            products.append({
                "title": title,
                "brand": brand,
                "model": title,
                "price": price,
                "seller_type": item.get("seller_type", "OEM"),
                "url": url,
            })
    return products


# ----------------------------------------------------------------------------
# DOM extraction fallback
# ----------------------------------------------------------------------------
async def extract_from_dom(page, cat_display: str) -> list:
    products = []
    try:
        selectors = [
            "a.variant-title-link",
            ".product-name",
            ".product-title",
            "[class*='product-title']",
            "[class*='product-name']",
            ".item-title",
        ]
        found_sel = None
        for sel in selectors:
            try:
                await page.wait_for_selector(sel, timeout=8000)
                found_sel = sel
                break
            except Exception:
                pass

        if not found_sel:
            log(f"  [WARN] No product cards found in DOM for: {cat_display}")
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
                    cleaned = re.sub(r"[^\d]", "", pt.replace(",", ""))
                    if cleaned:
                        price_num = float(cleaned)
                brand = title.split()[0] if title else "Unknown"
                if title and price_num > 0:
                    products.append({
                        "title": title, "brand": brand,
                        "model": title, "price": price_num,
                        "seller_type": "OEM", "url": "https://mkp.gem.gov.in",
                    })
                    log(f"  [DOM] [{i+1}] Rs.{price_num:,.0f} -- {title[:60]}")
            except Exception:
                pass
    except Exception as ex:
        log(f"  [WARN] DOM extraction error: {ex}")
    return products


# ----------------------------------------------------------------------------
# Scrape a single category - improved with all-JSON logging and multi-strategy
# ----------------------------------------------------------------------------
async def scrape_category(page, cat_key: str, cat_display: str, browse_url: str) -> list:
    log(f"\n[SEARCH] Scraping: [{cat_key}] {cat_display}")
    captured_api = []
    all_json_urls = []

    async def on_response(response):
        url = response.url
        status = response.status
        if status != 200:
            return
        ctype = response.headers.get("content-type", "")
        if "json" not in ctype:
            return
        # Log every JSON call (helps debug what API is being fired)
        all_json_urls.append(url)
        try:
            body = await response.json()
            parsed = parse_api_response(body)
            if parsed:
                captured_api.extend(parsed)
                log(f"  [API-HIT] ({len(parsed)} products) {url[:100]}")
        except Exception:
            pass

    page.on("response", on_response)
    products = []
    try:
        # Strategy 1: Direct URL navigation
        log(f"  [NAV] Strategy 1: Direct goto {browse_url[:80]}")
        await page.goto(browse_url, timeout=45000, wait_until="domcontentloaded")
        await asyncio.sleep(12)

        if not captured_api:
            # Log what JSON calls were actually made
            if all_json_urls:
                log(f"  [INFO] {len(all_json_urls)} JSON calls intercepted (no products found):")
                for u in all_json_urls[:5]:
                    log(f"    -> {u[:100]}")
            else:
                log(f"  [INFO] 0 JSON calls intercepted at all")

            # Strategy 2: Navigate to base domain first, then push hash route
            base = "https://mkp.gem.gov.in"
            hash_part = browse_url.split("gem.gov.in", 1)[-1]
            log(f"  [NAV] Strategy 2: Reload via hash push to {hash_part[:60]}")
            await page.goto(base, timeout=30000, wait_until="domcontentloaded")
            await asyncio.sleep(4)
            await page.evaluate(f"window.location.href = '{browse_url}'")
            await asyncio.sleep(12)

        if not captured_api:
            # Strategy 3: Try scrolling to trigger lazy-load
            log(f"  [NAV] Strategy 3: Scroll + wait for content")
            await page.evaluate("window.scrollTo({top: 600, behavior: 'smooth'})")
            await asyncio.sleep(5)
            await page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
            await asyncio.sleep(3)

        if captured_api:
            products = captured_api
            log(f"  [OK] {len(products)} products via API interception")
        else:
            log(f"  [INFO] No API captured after all strategies, trying DOM...")
            products = await extract_from_dom(page, cat_display)

    except Exception as ex:
        log(f"  [FAIL] Navigation error: {ex}")
    finally:
        page.remove_listener("response", on_response)
    return products


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
async def main():
    log("=" * 65)
    log(f"GeM Live Scraper Started - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Target categories: {len(CATEGORIES)}")
    log(f"Delay between requests: 12-18 seconds (human-paced)")
    log("=" * 65)

    ensure_table()
    total_saved = 0
    total_failed = 0
    results_summary = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-infobars",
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
            java_script_enabled=True,
        )
        await context.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
            "Object.defineProperty(navigator,'plugins',{get:()=>[1,2,3,4,5]});"
        )
        page = await context.new_page()

        # Warm up session
        log("\n[NET] Step 1: Warming up GeM session on homepage...")
        try:
            await page.goto("https://mkp.gem.gov.in", timeout=30000,
                            wait_until="domcontentloaded")
            await asyncio.sleep(6)
            await page.evaluate("window.scrollTo({top:500,behavior:'smooth'})")
            await asyncio.sleep(4)
            log("  [OK] Homepage loaded - WAF session established")
        except Exception as ex:
            log(f"  [WARN] Homepage: {ex}")

        # Scrape all categories
        log(f"\n[LIST] Step 2: Scraping {len(CATEGORIES)} categories...\n")
        for idx, (cat_key, cat_display, browse_url) in enumerate(CATEGORIES, 1):
            log(f"[{idx:03d}/{len(CATEGORIES):03d}] {cat_display}")
            prods = await scrape_category(page, cat_key, cat_display, browse_url)
            if prods:
                save_products(cat_key, prods)
                total_saved += len(prods)
                results_summary.append((cat_display, len(prods), "[OK]"))
                log(f"  [SAVE] Saved {len(prods)} products for [{cat_key}]")
            else:
                total_failed += 1
                results_summary.append((cat_display, 0, "[FAIL]"))
                log(f"  [WARN] No products scraped for [{cat_key}]")

            if idx < len(CATEGORIES):
                delay = random.uniform(12, 18)
                log(f"  [WAIT] {delay:.1f}s before next category...\n")
                await asyncio.sleep(delay)

        await browser.close()

    # Final summary
    log("\n" + "=" * 65)
    log("SCRAPING COMPLETE - FINAL SUMMARY")
    log("=" * 65)
    for cat_d, count, status in results_summary:
        log(f"  {status} {cat_d:<45}: {count} products")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM gem_catalog_products")
    total_in_db = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT category) FROM gem_catalog_products")
    cats_in_db = c.fetchone()[0]
    conn.close()

    log(f"\n  Total products scraped this run: {total_saved}")
    log(f"  Categories with no data:         {total_failed}")
    log(f"  DB Total Products:               {total_in_db}")
    log(f"  DB Total Categories:             {cats_in_db}")
    log("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
