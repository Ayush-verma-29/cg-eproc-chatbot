import requests, json, time, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

START_URL = "http://127.0.0.1:8000/api/v1/start"
CHAT_URL = "http://127.0.0.1:8000/api/v1/chat"

r_start = requests.post(START_URL, json={"role": "vendor"})
sid = r_start.json().get("session_id")

# Use a totally unique category term never requested before to force full live HTTP/Playwright execution
rare_item = "xyz_rare_quantum_microscope"
question = f"i want to buy 2 {rare_item} for 15 lakh budget"

print(f"⏱️ Measuring real-time scraping duration for completely new uncached item: '{rare_item}'")
t0 = time.time()
t_first_token = None

r = requests.post(CHAT_URL, json={"session_id": sid, "question": question}, stream=True)

for line in r.iter_lines():
    if line:
        if t_first_token is None:
            t_first_token = time.time() - t0
            print(f"⚡ Time to first stream event (start header): {t_first_token:.2f}s")

total_time = time.time() - t0
print(f"⌛ Total response time (including live scrape attempt + fallback matrix): {total_time:.2f}s")
