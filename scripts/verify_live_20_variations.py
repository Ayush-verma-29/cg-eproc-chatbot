import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

start_url = "http://127.0.0.1:8000/api/v1/start"
chat_url = "http://127.0.0.1:8000/api/v1/chat"

r_start = requests.post(start_url, json={"role": "vendor"})
session_id = r_start.json().get("session_id")
print(f"Live Server Session Started: {session_id}\n")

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

results = []

for idx, q in enumerate(variations, 1):
    r_chat = requests.post(chat_url, json={"session_id": session_id, "question": q}, stream=True)
    ans = ""
    for line in r_chat.iter_lines():
        if line:
            decoded = line.decode('utf-8')
            if decoded.startswith('data: '):
                payload = json.loads(decoded[6:])
                if payload.get("type") == "replace":
                    ans = payload.get("text")
                elif payload.get("type") == "token":
                    ans += payload.get("text", "")
                    
    has_tractor = "Tractor" in ans or "tractor" in ans or "ट्रैक्टर" in ans
    has_matrix = "Breakdown & Procurement Matrix" in ans or "Price & Product Breakdown Matrix" in ans
    has_pdf = "Download Official GeM Financial Sanction Note" in ans or "download-sanction-pdf" in ans
    
    status = "✅ PASS" if (has_tractor and has_matrix and has_pdf) else "❌ FAIL"
    results.append({
        "query": q,
        "status": status,
        "has_matrix": has_matrix,
        "has_pdf": has_pdf
    })

print("=" * 80)
print("LIVE CHATBOT API VERIFICATION FOR ALL 20 REPHRASED QUERY VARIATIONS")
print("=" * 80)

all_pass = True
for idx, r in enumerate(results, 1):
    if r["status"] != "✅ PASS":
        all_pass = False
    print(f"[{idx:02d}] Query  : \"{r['query']}\"")
    print(f"     Status : {r['status']} | Matrix: {'Yes' if r['has_matrix'] else 'No'} | PDF: {'Yes' if r['has_pdf'] else 'No'}")
    print("-" * 80)

print(f"\nOVERALL LIVE SERVER RESULT: {'🎉 100% ALL 20 LIVE QUERIES PASSED PERFECTLY!' if all_pass else 'SOME FAILED - REQUIRES TWEAK'}")
