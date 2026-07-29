import requests, json, sys, io, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

START_URL = "http://127.0.0.1:8000/api/v1/start"
CHAT_URL = "http://127.0.0.1:8000/api/v1/chat"

r_start = requests.post(START_URL, json={"role": "vendor"})
sid = r_start.json().get("session_id")
print(f"Session: {sid}")

# Rare item query not in pre-scraped DB to trigger live scrape
question = "i want to buy 5 specialized spectrophotometer for 20 lakh budget"
print(f"\nTesting rare query: {question}")
r = requests.post(CHAT_URL, json={"session_id": sid, "question": question}, stream=True)

for line in r.iter_lines():
    if line:
        decoded = line.decode('utf-8')
        if decoded.startswith('data: '):
            print(f"STREAM: {decoded[6:]}")
