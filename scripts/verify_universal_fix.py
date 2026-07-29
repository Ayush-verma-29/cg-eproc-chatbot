import requests, json, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

START_URL = "http://127.0.0.1:8000/api/v1/start"
CHAT_URL = "http://127.0.0.1:8000/api/v1/chat"

def chat(session_id, question, label=""):
    print(f"\n{'='*70}")
    print(f"TEST: {label or question}")
    print('='*70)
    r = requests.post(CHAT_URL, json={"session_id": session_id, "question": question}, stream=True)
    ans = ""
    for line in r.iter_lines():
        if line:
            decoded = line.decode('utf-8')
            if decoded.startswith('data: '):
                try:
                    payload = json.loads(decoded[6:])
                    if payload.get("type") == "replace":
                        ans = payload.get("text", "")
                    elif payload.get("type") == "token":
                        ans += payload.get("text", "")
                except:
                    pass
    print(ans[:500])
    return ans

# New session
r_start = requests.post(START_URL, json={"role": "vendor"})
sid = r_start.json().get("session_id")
print(f"Session: {sid}")

# Test 1: Pen (short word - was broken)
chat(sid, "i want to buy 10000 pen", "SHORT WORD: pen")
time.sleep(1)

# Test 2: Conversational follow-up (was broken)
chat(sid, "why did you show wrong products?", "CONVERSATIONAL FOLLOW-UP: why wrong products")
time.sleep(1)

# Test 3: Tractor (multi-word category)
chat(sid, "i want to buy 2 tractors for 10 lakhs", "MULTI-WORD CATEGORY: tractor")
time.sleep(1)

# Test 4: Different product - laptop
chat(sid, "i want to buy 5 laptops for 3 lakhs budget", "LONG WORD: laptop")
time.sleep(1)

# Test 5: Generic unknown product
chat(sid, "i want to buy specialized lab equipment for 50000 budget", "UNKNOWN PRODUCT: lab equipment")
time.sleep(1)

# Test 6: More detail request
chat(sid, "tell me more about the first laptop you showed", "MORE DETAIL FOLLOW-UP")
time.sleep(1)

# Test 7: Completely different informational topic
chat(sid, "what is the EMD rate for tenders above 5 lakhs?", "INFORMATIONAL: EMD rate")
time.sleep(1)

# Test 8: Hindi/Hinglish
chat(sid, "mujhe 10 tractor lena hai 50 lakh budget mein", "HINDI: 10 tractor 50 lakh")
