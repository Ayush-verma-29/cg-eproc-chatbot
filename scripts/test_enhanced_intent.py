import re, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

WORD_TO_QTY = {
    "pair": 2, "couple": 2, "dono": 2, "दो": 2, "do": 2, "two": 2,
    "three": 3, "tin": 3, "teen": 3, "तीन": 3,
    "four": 4, "char": 4, "चार": 4,
    "five": 5, "paanch": 5, "panch": 5, "पाँच": 5, "पांच": 5,
    "six": 6, "chhe": 6, "छह": 6,
    "seven": 7, "saat": 7, "सात": 7,
    "eight": 8, "aath": 8, "आठ": 8,
    "nine": 9, "nau": 9, "नौ": 9,
    "ten": 10, "das": 10, "दस": 10,
    "one": 1, "a": 1, "an": 1, "ek": 1, "एक": 1
}

def parse_budget_and_qty(text: str):
    q_lower = text.lower()
    total_budget = None
    target_qty = None
    
    # 1. Extract Budget FIRST
    lakh_match = re.search(r'(\d+(?:\.\d+)?)\s*(lakh|lakhs|lac|lacs|crore|k|thousand|लाख|करोड़)', text, re.IGNORECASE)
    cleaned_for_qty = text
    if lakh_match:
        val = float(lakh_match.group(1))
        unit = lakh_match.group(2).lower()
        if any(k in unit for k in ["lakh", "lac", "लाख"]):
            total_budget = val * 100000.0
        elif any(k in unit for k in ["crore", "करोड़"]):
            total_budget = val * 10000000.0
        elif any(k in unit for k in ["k", "thousand"]):
            total_budget = val * 1000.0
            
        # Strip budget phrase from text so digits in "10 lakhs" don't confuse quantity parser
        cleaned_for_qty = re.sub(r'(\d+(?:\.\d+)?)\s*(lakh|lakhs|lac|lacs|crore|k|thousand|लाख|करोड़)', '', text, flags=re.IGNORECASE)
        cleaned_for_qty = re.sub(r'\b(?:budget|cost|price|rupees|rs|lacs?|lakhs?|₹)\b', '', cleaned_for_qty, flags=re.IGNORECASE)

    if not total_budget:
        curr_match = re.search(r'(?:₹|rs\.?|inr|rupees?)\s*([\d,]+(?:\.\d+)?)', text, re.IGNORECASE) or re.search(r'([\d,]+(?:\.\d+)?)\s*(?:rupees?|inr|rs)', text, re.IGNORECASE)
        if curr_match:
            raw_val = curr_match.group(1).replace(",", "")
            try:
                val = float(raw_val)
                if val > 100:
                    total_budget = val
                    cleaned_for_qty = text.replace(curr_match.group(0), "")
            except ValueError:
                pass

    # 2. Extract Quantity AFTER stripping budget phrase
    # Check digits first on cleaned text
    d_match = re.search(r'(\d+)\s*(?:units?|pcs?|nos?|pieces?|laptops?|desktops?|printers?|copiers?|chairs?|beds?|cameras?|pumps?|equipment|tractors?|ट्रैक्टर)?', cleaned_for_qty, re.IGNORECASE)
    if d_match and d_match.group(1).isdigit():
        target_qty = int(d_match.group(1))
    else:
        # Check number words on cleaned text safely for both Devanagari & English
        tokens = [t.strip("?,.!।") for t in cleaned_for_qty.split()]
        for word, qty in WORD_TO_QTY.items():
            if word in tokens or (word.isascii() and re.search(rf'\b{re.escape(word)}\b', cleaned_for_qty, re.IGNORECASE)):
                target_qty = qty
                break

    # 3. Product Noun Phrase / Category
    clean_cat = "tractor" if any(w in text.lower() for w in ["tractor", "tractors", "ट्रैक्टर"]) else "laptop"
    
    return clean_cat, total_budget, target_qty

variations = [
    # English Variations
    "I am looking to buy two tractors with a budget of 10 lakhs.",
    "My budget is 10 lakhs, and I want to purchase two tractors.",
    "I wish to acquire two tractors, keeping my budget at 10 lakhs.",
    "Looking to buy a pair of tractors for a total of 10 lakhs.",
    "I want to invest 10 lakhs to buy two tractors.",
    "Planning to purchase two tractors within a 10 lakh budget.",
    "Seeking two tractors, and my budget for both is 10 lakhs.",
    "I am interested in buying two tractors without exceeding a 10 lakh budget.",

    # Hindi Devanagari Variations
    "मेरा बजट 10 लाख है और मैं दो ट्रैक्टर खरीदना चाहता हूँ।",
    "मैं 10 लाख की सीमा में दो ट्रैक्टर खरीदना चाहता हूँ।",
    "मैं 10 लाख के बजट में दो ट्रैक्टर लेना चाहता हूँ।",
    "दो ट्रैक्टर खरीदने के लिए मेरा बजट 10 लाख है।",
    "10 लाख खर्च करके मैं दो ट्रैक्टर खरीदना चाहता हूँ।",

    # Hinglish & Casual Variations
    "Mera budget 10 lakh hai aur main 2 tractors kharidna chahta hoon.",
    "Main 10 lakh ke budget mein 2 tractors lena chahta hoon.",
    "Looking to buy 2 tractors within 10 lakh budget.",
    "I want to buy 2 tractors with a budget of 10 lakh.",
    "Planning to invest 10 lakh to buy 2 tractors.",
    "Mujhe 2 tractors chahiye aur mera budget 10 lakh hai.",
    "Seeking 2 tractors under a 10 lakh budget."
]

print("=" * 80)
print("TESTING UNICODE-AWARE BUDGET & QUANTITY PARSER ACROSS ALL 20 VARIATIONS")
print("=" * 80)

all_passed = True
for idx, q in enumerate(variations, 1):
    cat, b, qty = parse_budget_and_qty(q)
    
    ok = (cat == "tractor" and b == 1000000.0 and qty == 2)
    if not ok:
        all_passed = False
    status = "✅ PASS" if ok else "❌ FAIL"
    
    print(f"[{idx:02d}] Query: {q}")
    print(f"     Status: {status} | Cat: '{cat}' | Qty: {qty} | Budget: Rs. {b:,.0f}" if b else f"     Status: {status} | Cat: '{cat}' | Qty: {qty} | Budget: None")
    print("-" * 80)

print(f"\nOVERALL RESULT: {'🎉 100% ALL 20 VARIATIONS PASSED PERFECTLY!' if all_passed else 'SOME FAILED - REQUIRES TWEAK'}")
