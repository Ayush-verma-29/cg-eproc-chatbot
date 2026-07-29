import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
GeM Final Scraper - Pure HTTP API (No Browser Required!)
=========================================================
CONFIRMED APIs (tested, working, no auth needed):

1. Autocomplete (find browse_node_url for any search term):
   GET /browse_nodes/autocomplete?term=QUERY&product_search=true&browse_node=home
   Returns: [{browse_node_id, browse_node_url, browse_node_display_name, bn_name}]

2. Product Listing (real prices sorted low to high):
   GET /{browse_node_url}/search.json?sort_by=unit_listing_price&sort_order=asc&page=1
   Returns: {catalogs: [...products with prices...], number_of_results, curr_page}

This script:
  - For each of 111 categories: calls autocomplete -> gets node URL -> gets product prices
  - Saves REAL GeM prices straight to gem_catalog.db
  - No Playwright, no Chrome, no WAF issues
  - 5-8 second delay between requests to be polite
"""

import requests
import json
import sqlite3
import time
import random
from datetime import datetime
from pathlib import Path

DB_PATH  = Path("c:/cg-eproc-chatbot/backend/data/gem_catalog.db")
LOG_FILE = Path("c:/cg-eproc-chatbot/scripts/scrape_gem_final.log")
LOG_FILE.write_text("", encoding="utf-8")

BASE = "https://mkp.gem.gov.in"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.7871.182 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Referer": "https://mkp.gem.gov.in/",
    "Origin": "https://mkp.gem.gov.in",
    "Connection": "keep-alive",
}

# ── Categories: (db_key, display_name, search_term, known_browse_node_url) ─
# known_browse_node_url: pre-verified from autocomplete; None = call autocomplete
CATEGORIES = [
    # IT HARDWARE
    ("laptop",              "High End Laptop Notebook",    "high end laptop notebook",      "computers-high-end-laptop-notebook"),
    ("laptop entry",        "Entry Mid Level Laptop",      "entry mid level laptop notebook","computers-entry-and-mid-level-laptop-notebook"),
    ("laptop rugged",       "Rugged Laptop Notebook",      "rugged notebook laptop",         "rugged-notebook-laptop"),
    ("desktop computer",    "Desktop Computer",            "desktop computer",               None),
    ("computer printer",    "Computer Printer",            "computer printer",               None),
    ("tablet computer",     "Tablet Computer",             "tablet computer",                None),
    ("computer monitor",    "Computer Monitor",            "computer monitor",               None),
    ("network switch",      "Network Switch",              "network switch",                 None),
    ("wifi router",         "Wi-Fi Router",                "wifi router",                    None),
    ("external hard drive", "External Hard Drive",         "external hard disk drive",       None),
    ("projector",           "Projector",                   "projector",                      None),
    ("ups",                 "UPS Online",                  "ups uninterruptible power supply",None),
    ("biometric device",    "Biometric Attendance Device", "biometric attendance machine",   None),
    ("interactive flat panel","Interactive Flat Panel",    "interactive flat panel",         None),
    ("flatbed scanner",     "Flatbed Scanner",             "flatbed scanner",                None),
    ("keyboard mouse",      "Keyboard Mouse Combo",        "keyboard mouse combo",           None),
    ("pen drive",           "USB Pen Drive",               "usb pen drive flash drive",      None),
    ("photocopier",         "Photocopier Machine",         "photocopier machine",            None),
    ("paper shredder",      "Paper Shredder",              "paper shredder",                 None),
    ("video conference",    "Video Conferencing System",   "video conferencing system",      None),
    # ELECTRICAL
    ("air conditioner",     "Air Conditioner Split",       "split air conditioner",          None),
    ("ceiling fan",         "Ceiling Fan",                 "ceiling fan",                    None),
    ("led street light",    "LED Street Light",            "led street light luminaire",     None),
    ("led tube light",      "LED Tube Light",              "led tube light batten",          None),
    ("led bulb",            "LED Bulb",                    "led bulb",                       None),
    ("led panel light",     "LED Panel Light",             "led panel light",                None),
    ("solar street light",  "Solar Street Light",          "solar integrated street light",  None),
    ("diesel generator",    "Diesel Power Generator",      "diesel power generator",         None),
    ("mcb",                 "MCB Circuit Breaker",         "miniature circuit breaker mcb",  None),
    ("mccb",                "MCCB Circuit Breaker",        "moulded case circuit breaker",   None),
    ("solar panel",         "Solar Panel Photovoltaic",    "solar panel photovoltaic",       None),
    ("solar inverter",      "Solar Inverter",              "solar inverter",                 None),
    ("inverter battery",    "Inverter Battery",            "inverter battery lead acid",     None),
    ("transformer",         "Distribution Transformer",    "distribution transformer",       None),
    ("electrical cable",    "FRLS Electrical Cable",       "frls electrical cable",          None),
    ("modular switch",      "Modular Electrical Switch",   "modular switch plate electrical",None),
    ("geyser",              "Electric Water Heater Geyser","electric water heater geyser",   None),
    # FURNITURE
    ("revolving chair",     "Revolving Office Chair",      "revolving office chair",         None),
    ("executive table",     "Executive Office Table",      "executive office table",         None),
    ("steel almirah",       "Steel Almirah",               "steel almirah",                  None),
    ("sofa set",            "Sofa Set Reception",          "sofa set",                       None),
    ("conference table",    "Conference Table",            "conference table",               None),
    ("notice board",        "Notice Board",                "notice board display board",     None),
    ("visitor chair",       "Visitor Chair Fixed",         "visitor chair",                  None),
    ("whiteboard",          "Magnetic Whiteboard",         "magnetic whiteboard",            None),
    ("modular workstation", "Modular Workstation",         "modular workstation partition",  None),
    # CONSUMER ELECTRONICS
    ("television",          "Television LED TV",           "led television tv",              None),
    ("refrigerator",        "Domestic Refrigerator",       "domestic refrigerator",          None),
    ("water purifier",      "Water Purifier RO UV",        "water purifier ro uv",           None),
    ("washing machine",     "Washing Machine",             "washing machine",                None),
    ("water cooler",        "Water Cooler Dispenser",      "water cooler dispenser",         None),
    ("microwave oven",      "Microwave Oven",              "microwave oven",                 None),
    ("electric kettle",     "Electric Kettle",             "electric kettle",                None),
    # SECURITY
    ("cctv camera",         "CCTV Camera IP",              "cctv camera ip surveillance",    None),
    ("dvr nvr",             "DVR NVR Recorder",            "dvr nvr digital video recorder", None),
    ("fire extinguisher",   "Fire Extinguisher ABC",       "fire extinguisher abc powder",   None),
    ("metal detector",      "Metal Detector Security",     "metal detector security",        None),
    ("fire alarm",          "Fire Alarm Panel",            "fire alarm panel conventional",  None),
    ("smoke detector",      "Smoke Detector Sensor",       "smoke detector sensor",          None),
    ("intercom system",     "Video Door Intercom",         "video door phone intercom",      None),
    # HEALTHCARE
    ("surgical gloves",     "Surgical Gloves Sterile",     "surgical gloves sterile",        None),
    ("examination gloves",  "Nitrile Examination Gloves",  "nitrile examination gloves",     None),
    ("n95 mask",            "N95 Respirator Face Mask",    "n95 respirator mask",            None),
    ("pulse oximeter",      "Pulse Oximeter Fingertip",    "pulse oximeter fingertip",       None),
    ("thermometer",         "Digital Thermometer",         "digital clinical thermometer",   None),
    ("bp apparatus",        "Blood Pressure Monitor",      "blood pressure monitor automatic",None),
    ("wheelchair",          "Wheelchair Manual",           "wheelchair manual folding",      None),
    ("hospital bed",        "Hospital Patient Bed",        "hospital bed patient",           None),
    ("stretcher",           "Patient Transport Stretcher", "patient stretcher trolley",      None),
    ("hand sanitizer",      "Alcohol Hand Sanitizer",      "alcohol hand sanitizer",         None),
    ("first aid kit",       "First Aid Kit Box",           "first aid box kit",              None),
    ("nebulizer",           "Compressor Nebulizer",        "nebulizer compressor machine",   None),
    ("oxygen cylinder",     "Medical Oxygen Cylinder",     "medical oxygen cylinder",        None),
    ("autoclave",           "Autoclave Sterilizer",        "autoclave sterilizer",           None),
    ("dental chair",        "Dental Chair Unit",           "dental chair unit",              None),
    # STATIONERY
    ("gel pen",             "Gel Pen",                     "gel pen",                        None),
    ("copier paper",        "A4 Copier Paper Ream",        "a4 copier paper maplitho",       None),
    ("diary register",      "Office Register Diary",       "office register",                None),
    ("stapler",             "Heavy Duty Stapler",          "heavy duty stapler",             None),
    ("stamp pad",           "Ink Stamp Pad",               "stamp pad ink",                  None),
    ("rubber stamp",        "Self Inking Rubber Stamp",    "self inking rubber stamp",       None),
    ("calculator",          "Scientific Calculator",       "scientific calculator",          None),
    ("attendance register", "Attendance Register",         "attendance register muster roll",None),
    ("ball pen",            "Ball Point Pen",              "ball point pen",                 None),
    ("whiteboard marker",   "Whiteboard Marker Pen",       "whiteboard marker pen",          None),
    ("file folder",         "Office File Folder",          "office file folder",             None),
    ("sticky notes",        "Sticky Memo Pad",             "sticky memo pad",                None),

    # WATER & CIVIL
    ("submersible pump",    "Submersible Water Pump",      "submersible pump borewell",      None),
    ("water tank",          "Plastic Water Storage Tank",  "water storage tank plastic",     None),
    ("pvc pipe",            "PVC Pressure Pipe",           "pvc pressure pipe",              None),
    ("tarpaulin",           "HDPE Tarpaulin Sheet",        "tarpaulin hdpe sheet",           None),
    ("tent",                "Canvas Tent Waterproof",      "canvas tent waterproof",         None),
    ("dustbin",             "Waste Bin Garbage Can",       "dustbin waste bin",              None),
    ("water meter",         "Water Meter Digital",         "water meter digital",            None),

    # AGRICULTURE & OUTDOOR
    ("tractor",             "Farm Tractor",                "tractor farm",                   None),
    ("spray pump",          "Agriculture Spray Pump",      "knapsack sprayer agriculture",   None),
    ("lawn mower",          "Lawn Mower Machine",          "lawn mower machine",             None),
    ("brush cutter",        "Brush Cutter Agriculture",    "brush cutter agriculture",       None),
    ("fogging machine",     "Thermal Fogging Machine",     "thermal fogging machine",        None),

    # COMMUNICATION & AUDIO/VISUAL
    ("desk telephone",      "Landline Desk Telephone",     "desk telephone landline",        None),
    ("epabx system",        "EPABX Exchange System",       "epabx telephone exchange",       None),
    ("walkie talkie",       "Walkie Talkie Two Way Radio", "walkie talkie two way radio",    None),
    ("hdmi cable",          "HDMI Cable 4K",               "hdmi cable 4k",                  None),
    ("pa system",           "Public Address PA System",    "pa system amplifier",            None),
    ("speaker system",      "Audio Speaker System",        "audio speaker system",           None),
    ("digital board",       "Smart Interactive Digital Board","smart interactive digital board",None),
    ("touch kiosk",         "Touch Screen Kiosk",          "touch screen kiosk",             None),

    # VEHICLES & TRANSPORT
    ("sedan car",           "Government Sedan Car",        "sedan car",                      None),
    ("suv vehicle",         "SUV MUV Vehicle",             "suv muv vehicle government",     None),
    ("ambulance",           "Ambulance BLS",               "ambulance basic life support",   None),
    ("bicycle",             "Roadster Bicycle",            "bicycle roadster",               None),
    ("e-rickshaw",          "Electric Cargo Rickshaw",     "electric cargo rickshaw",        None),

    # SCIENTIFIC & LAB
    ("microscope",          "Binocular Microscope",        "binocular compound microscope",  None),
    ("weighing scale",      "Platform Weighing Scale",     "platform weighing scale digital", None),
    ("ph meter",            "Portable pH Meter",           "ph meter portable",              None),
    ("drone",               "Drone Survey Quadcopter",     "drone survey quadcopter",        None),
    ("gps device",          "Handheld GPS Device",         "gps receiver",                   None),
    ("total station",       "Total Station Survey",        "total station survey equipment", None),
    ("centrifuge",          "Laboratory Centrifuge",       "laboratory centrifuge",          None),
    ("spectrophotometer",   "UV VIS Spectrophotometer",    "uv vis spectrophotometer",       None),

    # CLOTHING & SAFETY
    ("bedsheet",            "Cotton Hospital Bedsheet",    "bed sheet",                      None),
    ("blanket",             "Woollen Blanket",             "woollen blanket",                None),
    ("uniform fabric",      "Uniform Fabric Cotton Khaki", "khaki uniform fabric cotton",    None),
    ("safety shoes",        "Safety Shoes ISI Steel Toe",  "safety shoes isi steel toe",     None),
    ("safety helmet",       "Safety Helmet ISI Hard Hat",  "safety helmet isi hard hat",     None),
    ("sanitary pad",        "Sanitary Napkin Pad",         "sanitary napkin pad",            None),
    ("reflective jacket",   "Safety Reflective Jacket",    "safety reflective jacket",       None),
    ("raincoat",            "Waterproof Raincoat",         "waterproof raincoat",            None),
    ("gum boots",           "Safety Gum Boots",            "safety gum boots",               None),
    ("fire hose",           "Fire Hose Pipe",              "fire hose pipe",                 None),

    # SANITATION & CLEANING
    ("insecticide",         "Mosquito Insecticide Spray",  "mosquito insecticide spray",     None),
    ("floor cleaner phenyl","Floor Cleaner Phenyl",        "floor cleaner phenyl",           None),
    ("tissue paper",        "Tissue Paper Box",            "tissue paper box",               None),
    ("liquid handwash",     "Liquid Hand Wash",            "liquid hand wash",               None),
    ("cleaning mop",        "Floor Cleaning Mop",          "floor cleaning mop",             None),

    # NEW ADVANCED OFFICE & POS HARDWARE
    ("barcode scanner",     "Barcode Scanner USB",         "barcode scanner",                None),
    ("thermal printer",     "Thermal Receipt POS Printer", "thermal receipt printer",        None),
    ("pos terminal",        "POS Billing Terminal",        "pos terminal",                   None),
    ("lamination machine",  "Document Lamination Machine", "lamination machine",             None),
    ("binding machine",     "Spiral Binding Machine",      "spiral binding machine",         None),

    # NEW ADVANCED MEDICAL EQUIPMENT
    ("ecg machine",         "ECG Machine 12 Channel",      "ecg machine",                    None),
    ("patient monitor",     "Multi Parameter Patient Monitor","multi parameter patient monitor",None),
    ("defibrillator",       "Biphasic Defibrillator",      "biphasic defibrillator",         None),
    ("suction machine",     "Medical Suction Apparatus",   "medical suction apparatus",      None),
    ("syringe pump",        "Infusion Syringe Pump",       "infusion syringe pump",          None),
    ("icu bed",             "ICU Bed Motorized",           "icu bed motorized",              None),

    # NEW ELECTRICAL & POWER
    ("electric motor",      "Three Phase Electric Motor",  "three phase electric motor",     None),
    ("solar water heater",  "Solar Water Heating System",  "solar water heating system",     None),
    ("solar pump",          "Solar Water Pump",            "solar water pump",               None),
    ("voltage stabilizer",  "Servo Voltage Stabilizer",    "servo voltage stabilizer",       None),
    ("monoblock pump",      "Monoblock Water Pump",        "monoblock water pump",           None),
    ("air cooler",          "Desert Air Cooler",           "desert air cooler",              None),
    ("air purifier",        "Air Purifier HEPA Filter",    "air purifier filter",            None),
    ("tea coffee machine",  "Tea Coffee Vending Machine",  "tea coffee vending machine",     None),
    ("exhaust fan",         "Industrial Exhaust Fan",      "industrial exhaust fan",         None),
    ("air curtain",         "Commercial Air Curtain",      "commercial air curtain",         None),
    ("flood light",         "LED Flood Light",             "led flood light",                None),
    ("high bay light",      "LED High Bay Light",          "led high bay light",             None),
    ("solar lantern",       "Solar LED Lantern",           "solar led lantern",              None),
    ("lightning arrester",  "Lightning Arrester Rod",      "lightning arrester rod",         None),

    # NEW OFFICE FURNITURE & FIXTURES
    ("reception desk",      "Reception Desk Table",        "reception desk table",           None),
    ("library rack",        "Steel Library Storage Rack",  "steel library storage rack",     None),
    ("book shelf",          "Wooden Book Shelf",           "wooden book shelf",              None),
    ("filing cabinet",      "Steel Filing Cabinet",        "steel filing cabinet",           None),
    ("podium lectern",      "Wooden Podium Lectern",       "wooden podium lectern",          None),
    ("auditorium chair",    "Auditorium Push Back Chair",  "auditorium push back chair",     None),
    ("folding table",       "Multipurpose Folding Table",  "multipurpose folding table",     None),
    ("steel locker",        "Steel Storage Locker",        "steel storage locker",           None),

    # NEW IT HARDWARE & NETWORKING
    ("server rack",         "Network Server Rack Cabinet", "network server rack cabinet",    None),
    ("rack server",         "Rack Mount Server",           "rack mount server",              None),
    ("nas storage",         "NAS Storage Server",          "nas storage server",             None),
    ("cat6 cable",          "CAT6 Ethernet Cable Roll",    "cat6 ethernet cable roll",       None),
    ("kvm switch",          "KVM Switch Console",          "kvm switch console",             None),
    ("webcam hd",           "HD USB Webcam",               "hd usb webcam",                  None),
    ("headset mic",         "USB Headset Noise Cancelling","usb headset noise cancelling",   None),
    ("id card printer",     "PVC ID Card Printer",         "pvc id card printer",            None),

    # NEW MEDICAL & HOSPITAL EQUIPMENT
    ("ot light",            "Operation Theatre OT Light",  "operation theatre ot light",     None),
    ("operation table",     "Hydraulic Operation Table",   "hydraulic operation table",      None),
    ("blood bank fridge",   "Blood Bank Refrigerator",     "blood bank refrigerator",        None),
    ("anesthesia machine",  "Anesthesia Workstation",      "anesthesia workstation",         None),
    ("baby incubator",      "Infant Radiant Warmer Incubator","infant radiant warmer incubator",None),
    ("fetal monitor",       "Fetal Doppler CTG Monitor",   "fetal doppler ctg monitor",      None),
    ("stethoscopes",        "Acoustic Stethoscope",        "acoustic stethoscope",           None),
    ("wheelchair electric", "Motorized Electric Wheelchair","motorized electric wheelchair", None),
    ("walker senior",       "Folding Patient Walker",      "folding patient walker",         None),

    # NEW DISASTER, FIRE & SECURITY
    ("fire suit",           "Fire Proximity Suit",         "fire proximity suit",            None),
    ("fire blanket",        "Fiberglass Fire Blanket",     "fiberglass fire blanket",        None),
    ("fire hydrant valve",  "Fire Hydrant Landing Valve",  "fire hydrant landing valve",     None),
    ("cctv nvr 16ch",       "16 Channel Network Video Recorder","16 channel nvr recorder",   None),
    ("door frame metal detector","Door Frame Metal Detector DFMD","door frame metal detector dfmd",None),

    # NEW WATER, CIVIL & AGRICULTURE
    ("sewage pump",         "Submersible Sewage Pump",     "submersible sewage pump",        None),
    ("water chlorinator",   "Dosing Pump Water Chlorinator","dosing pump water chlorinator", None),
    ("water testing kit",   "Field Water Testing Kit",     "field water testing kit",        None),
    ("rotavator",           "Tractor Rotavator",           "tractor rotavator",              None),
    ("chaff cutter",        "Motorized Chaff Cutter",      "motorized chaff cutter",         None),
    ("grain dryer",         "Agricultural Grain Dryer",    "agricultural grain dryer",       None),

    # NEW SPORTS, EDUCATION & GENERAL
    ("table tennis table",  "Table Tennis Board Table",    "table tennis board table",       None),
    ("carrom board",        "Carrom Board Champion Size",  "carrom board champion size",     None),
    ("cricket kit",         "Complete Cricket Equipment Kit","complete cricket equipment kit",None),
    ("gym treadmill",       "Commercial Motorized Treadmill","commercial motorized treadmill",None),
    ("school bench",        "Dual School Desk Bench",      "dual school desk bench",         None),
    ("green board",         "Chalkboard Green Board",      "chalkboard green board",         None),
    ("display stand",       "Poster Display Stand",        "poster display stand",           None),
    ("trophy cup",          "Sports Trophy Award Cup",     "sports trophy award cup",        None),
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
    c.execute("PRAGMA table_info(gem_catalog_products)")
    cols = [row[1] for row in c.fetchall()]
    if "scraped_at" not in cols:
        try:
            c.execute("ALTER TABLE gem_catalog_products ADD COLUMN scraped_at TEXT")
        except Exception:
            pass
    conn.commit()
    conn.close()


def save_products(cat_key: str, products: list):
    if not products:
        return
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    # Remove old scraped entries for this category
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
            cat_key,
            p.get("title", ""),
            p.get("brand", ""),
            p.get("model", p.get("title", "")),
            price,
            price * 1.05,
            '{"source":"gem_live_api_final","api":"search.json"}',
            p.get("seller_type", "OEM"),
            p.get("url", BASE),
            ts,
        ))
    conn.commit()
    conn.close()


def get_browse_node_url(search_term: str) -> str | None:
    """Call autocomplete to get the best matching browse_node_url."""
    url = f"{BASE}/browse_nodes/autocomplete?term={requests.utils.quote(search_term)}&product_search=true&browse_node=home"
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        if r.status_code == 200:
            data = r.json()
            if data and isinstance(data, list):
                return data[0].get("browse_node_url")
    except Exception as ex:
        log(f"  [AUTOCOMPLETE-ERR] {ex}")
    return None


def parse_catalogs(catalogs: list, browse_node_url: str) -> list:
    """Parse catalog items from the search.json response.
    Confirmed API structure:
      id, img_url, url, title, brand, moq, is_buyable,
      list_price: {'value': X, 'currency': 'INR'},
      final_price: {'value': X, 'currency': 'INR'},
      discount_percent, is_l1, stock_source
    """
    products = []
    for item in catalogs[:15]:
        if not isinstance(item, dict):
            continue

        # Extract price - handle both dict {'value':X} and plain number formats
        price = 0.0
        for k in ("final_price", "list_price", "unit_listing_price", "price",
                  "min_price", "selling_price", "rate", "amount"):
            if k in item:
                val = item[k]
                try:
                    if isinstance(val, dict):
                        # GeM format: {'value': 92990.0, 'currency': 'INR'}
                        price = float(val.get("value", val.get("amount", 0)))
                    else:
                        price = float(str(val).replace(",", ""))
                    if price > 0:
                        break
                except Exception:
                    pass

        # Direct keys confirmed from API
        title = str(item.get("title", item.get("product_name", item.get("name", "")))).strip()
        brand = str(item.get("brand", item.get("brand_name", item.get("manufacturer", "")))).strip()
        if not brand and title:
            brand = title.split()[0]

        # Product URL
        item_url_raw = item.get("url", "")
        if isinstance(item_url_raw, list):
            item_url = str(item_url_raw[0]) if item_url_raw else ""
        else:
            item_url = str(item_url_raw or "")

        if item_url and not item_url.startswith("http"):
            item_url = f"{BASE}/{item_url.lstrip('/')}"
        if not item_url:
            item_url = f"{BASE}/{browse_node_url}"

        # Check if item is Q2 Bid-Only vs L1 Direct Purchase
        is_buyable = item.get("is_buyable", True)
        buyable_dict = item.get("buyable", {})
        show_buyable = buyable_dict.get("show", True) if isinstance(buyable_dict, dict) else True

        if is_buyable is False or show_buyable is False:
            seller_type = "Bid Only (Q2)"
        else:
            seller_type = item.get("seller_type", item.get("stock_source", "OEM"))

        if price > 0 and title:
            products.append({
                "title": title, "brand": brand, "model": title,
                "price": price,
                "seller_type": seller_type,
                "url": item_url,
            })
    return products



def fetch_products(browse_node_url: str) -> list:
    """Call the confirmed product listing API."""
    api_url = f"{BASE}/{browse_node_url}/search.json?sort_by=unit_listing_price&sort_order=asc&page=1"
    try:
        r = requests.get(api_url, headers=HEADERS, timeout=20)
        log(f"  [API] {r.status_code} {api_url[:90]}")
        if r.status_code == 200:
            data = r.json()
            catalogs = data.get("catalogs", [])
            n_results = data.get("number_of_results", 0)
            log(f"  [API] {n_results} total results | {len(catalogs)} on this page")

            # Log full catalog structure for first item (for debugging)
            if catalogs:
                first = catalogs[0]
                log(f"  [KEYS] First catalog item keys: {list(first.keys())[:12]}")
                # Try to find price key
                for pk in ("unit_listing_price","price","min_price","base_price","selling_price","list_price","rate","amount","gem_price"):
                    if pk in first:
                        log(f"  [PRICE-KEY] Found '{pk}' = {first[pk]}")

            products = parse_catalogs(catalogs, browse_node_url)
            return products
        elif r.status_code == 404:
            log(f"  [404] Category URL not found: {browse_node_url}")
    except requests.exceptions.Timeout:
        log(f"  [TIMEOUT] {api_url[:80]}")
    except Exception as ex:
        log(f"  [ERR] {ex}")
    return []


def scrape_category(cat_key: str, cat_display: str, search_term: str,
                    known_url: str | None) -> list:
    # Step 1: Get browse_node_url
    browse_node_url = known_url
    if not browse_node_url:
        log(f"  [AUTO] Looking up: '{search_term}'")
        browse_node_url = get_browse_node_url(search_term)
        if browse_node_url:
            log(f"  [AUTO] Found URL: {browse_node_url}")
        else:
            log(f"  [AUTO] No URL found for '{search_term}'")
            return []
        time.sleep(random.uniform(1.5, 2.5))

    # Step 2: Fetch product listing
    products = fetch_products(browse_node_url)
    return products


def main():
    log("=" * 65)
    log(f"GeM Final Scraper (Pure HTTP API - No Browser)")
    log(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Categories: {len(CATEGORIES)}")
    log(f"API: /{{browse_node_url}}/search.json")
    log("=" * 65)

    ensure_table()
    total_saved = 0
    total_failed = 0
    summary = []

    session = requests.Session()
    session.headers.update(HEADERS)

    for idx, (cat_key, cat_display, search_term, known_url) in enumerate(CATEGORIES, 1):
        log(f"\n[{idx:03d}/{len(CATEGORIES):03d}] {cat_display}")

        products = scrape_category(cat_key, cat_display, search_term, known_url)

        if products:
            save_products(cat_key, products)
            total_saved += len(products)
            summary.append((cat_display, len(products), "OK"))
            log(f"  [SAVE] {len(products)} real GeM products saved")
            for p in products[:3]:
                log(f"    Rs.{p['price']:,.0f} | {p['brand']} | {p['title'][:50]}")
        else:
            total_failed += 1
            summary.append((cat_display, 0, "FAIL"))
            log(f"  [SKIP] No products for [{cat_key}]")

        if idx < len(CATEGORIES):
            delay = random.uniform(5, 8)
            log(f"  [WAIT] {delay:.1f}s...")
            time.sleep(delay)

    # Final summary
    log("\n" + "=" * 65)
    log("COMPLETE - FINAL SUMMARY")
    log("=" * 65)
    ok = [(c, n) for c, n, s in summary if s == "OK"]
    fail = [c for c, n, s in summary if s == "FAIL"]

    log(f"\n  SUCCESS: {len(ok)} categories")
    for c, n in ok:
        log(f"    [OK] {c:<45}: {n} products")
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
    main()
