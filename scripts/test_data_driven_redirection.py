import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

chat_url = "http://127.0.0.1:8000/api/v1/chat"
start_url = "http://127.0.0.1:8000/api/v1/start"

r_start = requests.post(start_url, json={"role": "vendor"})
session_id = r_start.json().get("session_id")
print(f"Session ID: {session_id}\n")

cases = [
    # Case 1: Item Available on GeM (Laptop) -> Redirect to GeM
    {"name": "Case 1: Item Available on GeM (Laptop 3L Budget)", "query": "i want to buy 5 laptops for 3 Lakhs budget"},
    
    # Case 2: Item NOT on GeM (Substation Transformer > 5L) -> Redirect to CG e-Procurement (eproc.cgstate.gov.in)
    {"name": "Case 2: Item NOT on GeM > 5L (Substation Transformer 10L Budget)", "query": "i want to buy substation transformer for 10 Lakhs budget"},
    
    # Case 3: Item NOT on GeM <= 50k (Specialized Ceramic Crucible 40k Budget) -> Direct Purchase Rule
    {"name": "Case 3: Item NOT on GeM <= 50k (Specialized Crucible 40k Budget)", "query": "i want to buy specialized ceramic crucible for 40000 budget"}
]

print("=" * 85)
print("DATA-DRIVEN REDIRECTION DECISION ENGINE TEST REPORT")
print("=" * 85)

for c in cases:
    r_chat = requests.post(chat_url, json={"session_id": session_id, "question": c["query"]}, stream=True)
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
                    
    has_gem_link = "mkp.gem.gov.in" in ans or "gem.gov.in" in ans
    has_eproc_link = "eproc.cgstate.gov.in" in ans
    has_pdf = "download-sanction-pdf" in ans
    
    print(f"📌 {c['name']}")
    print(f"   Query               : \"{c['query']}\"")
    print(f"   GeM Link Present    : {'YES (mkp.gem.gov.in)' if has_gem_link else 'NO'}")
    print(f"   CG e-Proc Link Pres : {'YES (eproc.cgstate.gov.in)' if has_eproc_link else 'NO'}")
    print(f"   PDF Note Generated  : {'YES' if has_pdf else 'NO'}")
    print(f"   Response Summary    :\n   {ans[:350].replace(chr(10), ' ')}...\n")
    print("-" * 85)
