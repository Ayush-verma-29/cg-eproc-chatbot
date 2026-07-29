import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

start_url = "http://127.0.0.1:8000/api/v1/start"
chat_url = "http://127.0.0.1:8000/api/v1/chat"

r_start = requests.post(start_url, json={"role": "vendor"})
session_id = r_start.json().get("session_id")
print(f"Session Started: {session_id}\n")

test_questions = [
    "What is Rule 3.1.1 of CG Store Purchase Rules and when can we bypass GeM?",
    "When should we use CG e-procurement portal eproc.cgstate.gov.in instead of GeM?",
    "If an item like substation transformer is not on GeM and budget is 10 Lakhs, what is the procurement procedure?",
    "Does guiding users to GeM portal downgrade CG e-procurement portal preference?"
]

print("=" * 85)
print("LIVE CHATBOT KNOWLEDGE & POLICY RULE VERIFICATION REPORT")
print("=" * 85)

for idx, q in enumerate(test_questions, 1):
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
                    
    has_rule311 = "Rule 3.1.1" in ans or "3.1.1" in ans
    has_cgproc = "eproc.cgstate.gov.in" in ans or "e-Procurement" in ans or "Rule 4.3.3" in ans or "Open e-Tender" in ans
    has_finance = "Finance Department" in ans or "consent" in ans or "Rule 4.3.3" in ans or "5 Lakh" in ans or "5,00,000" in ans
    
    status = "✅ PASS" if (has_rule311 or has_cgproc or has_finance) else "❌ FAIL"
    
    print(f"[{idx}] Question: \"{q}\"")
    print(f"    Status  : {status}")
    print(f"    Answer Snippet:\n{ans[:400]}...\n")
    print("-" * 85)
