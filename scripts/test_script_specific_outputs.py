import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

START_URL = "http://127.0.0.1:8000/api/v1/start"
CHAT_URL = "http://127.0.0.1:8000/api/v1/chat"

r_start = requests.post(START_URL, json={"role": "vendor"})
sid = r_start.json().get("session_id")

def test_query(q, label):
    print(f"\n{'='*70}\nTEST: {label} -> Query: '{q}'\n{'='*70}")
    r = requests.post(CHAT_URL, json={"session_id": sid, "question": q}, stream=True)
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
    print(ans)
    return ans

# 1. Pure Hindi Query (Must return in Devanagari Hindi)
test_query("मुझे 10 ट्रैक्टर खरीदना है 50 लाख के बजट में", "PURE HINDI SCRIPT (Devanagari)")

# 2. Hinglish Query (Must return in Roman-script Hinglish)
test_query("mujhe office ke liye 5 computer chahiye 2 lakh budget me", "ROMAN HINGLISH SCRIPT")

# 3. English Query (Must return in English)
test_query("i want to buy 5 laptops for 3 lakhs budget", "ENGLISH")
