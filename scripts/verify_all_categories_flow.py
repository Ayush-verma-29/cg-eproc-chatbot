import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

start_url = "http://127.0.0.1:8000/api/v1/start"
chat_url = "http://127.0.0.1:8000/api/v1/chat"

# Start Session
r_start = requests.post(start_url, json={"role": "vendor"})
session_id = r_start.json().get("session_id")
print(f"Session Started: {session_id}\n")

test_queries = [
    "i want to buy laptop",
    "i want to buy 5 laptops for 3 Lakhs budget",
    "i want to buy ambulance",
    "i want to buy 1 ambulance for 20 Lakhs budget",
    "i want to buy air conditioner",
    "i want to buy cctv camera",
    "i want to buy tractor",
    "i want to buy 2 tractors for 10 Lakhs budget"
]

results = []

for idx, q in enumerate(test_queries, 1):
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
                    
    # Verification assertions
    has_gem = "GeM" in ans or "Rule 3.1.1" in ans
    has_404 = "404" in ans or "modular-work-stations" in ans
    is_q2 = "Bid-Only" in ans or "Bid Only" in ans
    has_pdf = "Download Official GeM Financial Sanction Note" in ans or "download-sanction-pdf" in ans
    
    status_summary = "✅ PASS" if (has_gem and not has_404) else "❌ FAIL"
    results.append({
        "query": q,
        "status": status_summary,
        "is_q2": is_q2,
        "has_pdf": has_pdf,
        "snippet": ans[:300].replace("\n", " ")
    })
    
print("=" * 80)
print("COMPREHENSIVE MULTI-CATEGORY PROCUREMENT VERIFICATION REPORT")
print("=" * 80)

for idx, r in enumerate(results, 1):
    print(f"[{idx}] Query: \"{r['query']}\"")
    print(f"    Status   : {r['status']}")
    print(f"    Bid-Only : {'Yes (Q2)' if r['is_q2'] else 'No (L1 Purchase)'}")
    print(f"    PDF Note : {'Generated' if r['has_pdf'] else 'N/A (No budget/qty)'}")
    print(f"    Snippet  : {r['snippet']}...")
    print("-" * 80)
