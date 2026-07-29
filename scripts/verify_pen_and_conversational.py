import requests, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

start_url = "http://127.0.0.1:8000/api/v1/start"
chat_url = "http://127.0.0.1:8000/api/v1/chat"

r_start = requests.post(start_url, json={"role": "vendor"})
session_id = r_start.json().get("session_id")
print(f"Session Started: {session_id}\n")

# Test 1: Pen procurement
print("=" * 80)
print("TEST 1: 'i want to buy 10000 pen'")
print("=" * 80)
r_chat = requests.post(chat_url, json={"session_id": session_id, "question": "i want to buy 10000 pen"}, stream=True)
ans1 = ""
for line in r_chat.iter_lines():
    if line:
        decoded = line.decode('utf-8')
        if decoded.startswith('data: '):
            payload = json.loads(decoded[6:])
            if payload.get("type") == "replace":
                ans1 = payload.get("text")
            elif payload.get("type") == "token":
                ans1 += payload.get("text", "")
                
print(ans1[:600])

# Test 2: Conversational follow-up
print("\n" + "=" * 80)
print("TEST 2: Conversational follow-up 'why you give me water dispenser links?'")
print("=" * 80)
r_chat2 = requests.post(chat_url, json={"session_id": session_id, "question": "why you give me water dispenser links?"}, stream=True)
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

print(ans2[:600])
