import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

start_url = "http://127.0.0.1:8000/api/v1/start"
chat_url = "http://127.0.0.1:8000/api/v1/chat"

# 1. Start Session
r_start = requests.post(start_url, json={"role": "vendor"})
print("Start Session Status:", r_start.status_code)
session_data = r_start.json()
session_id = session_data.get("session_id")
print("Session ID:", session_id)

# 2. Test 1: "i want to buy tractor" (Without budget/qty)
r_chat1 = requests.post(chat_url, json={"session_id": session_id, "question": "i want to buy tractor"}, stream=True)
print("\n" + "=" * 60)
print("LIVE CHAT TEST 1: 'i want to buy tractor'")
print("=" * 60)
print("Status:", r_chat1.status_code)
ans1 = ""
for line in r_chat1.iter_lines():
    if line:
        decoded = line.decode('utf-8')
        if decoded.startswith('data: '):
            payload = json.loads(decoded[6:])
            if payload.get("type") == "replace":
                ans1 = payload.get("text")
            elif payload.get("type") == "token":
                ans1 += payload.get("text", "")
print("Final Live Response 1:\n", ans1)

# 3. Test 2: "i want to buy 2 tractors for 10 Lakhs budget"
r_chat2 = requests.post(chat_url, json={"session_id": session_id, "question": "i want to buy 2 tractors for 10 Lakhs budget"}, stream=True)
print("\n" + "=" * 60)
print("LIVE CHAT TEST 2: 'i want to buy 2 tractors for 10 Lakhs budget'")
print("=" * 60)
print("Status:", r_chat2.status_code)
ans2 = ""
for line in r_chat2.iter_lines():
    if line:
        decoded = line.decode('utf-8')
        if decoded.startswith('data: '):
            payload = json.loads(decoded[6:])
            if payload.get("type") == "replace":
                ans2 = payload.get("text")
            elif payload.get("type") == "token":
                ans2 += payload.get("text", "")
print("Final Live Response 2:\n", ans2)
