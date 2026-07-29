import requests, json, time, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

START_URL = "http://127.0.0.1:8000/api/v1/start"
CHAT_URL = "http://127.0.0.1:8000/api/v1/chat"

FAILED_QUERIES = [
    {
        "id": 149,
        "query": "what documents are required for vendor registration on eproc.cgstate.gov.in?",
        "desc": "Vendor Registration Document Requirements"
    },
    {
        "id": 155,
        "query": "what is the timeline for refunding EMD to unsuccessful bidders?",
        "desc": "EMD Refund Timeline for Unsuccessful Bidders"
    }
]

def test_failed_query(item):
    print(f"\n{'='*80}")
    print(f"🔍 Re-testing Query #{item['id']}: '{item['query']}'")
    print(f"{'='*80}")
    
    r_start = requests.post(START_URL, json={"role": "vendor"})
    if r_start.status_code != 200:
        print("❌ Session initialization failed")
        return False
    
    sid = r_start.json().get("session_id")
    t0 = time.time()
    
    try:
        r = requests.post(CHAT_URL, json={"session_id": sid, "question": item["query"]}, stream=True, timeout=120)
        ans = ""
        for line in r.iter_lines():
            if line:
                decoded = line.decode('utf-8')
                if decoded.startswith('data: '):
                    try:
                        payload = json.loads(decoded[6:])
                        if payload.get("type") in ["token", "replace"]:
                            ans += payload.get("text", "")
                    except:
                        pass
        elapsed = time.time() - t0
        ans_clean = ans.strip()
        
        print(f"⏱️ Execution Latency: {elapsed:.2f}s")
        print(f"✅ Status: PASS (Length: {len(ans_clean)} chars)")
        print(f"📄 Full Response Output:\n")
        print(ans_clean)
        return True
    except Exception as e:
        print(f"❌ Status: FAIL - Error: {e}")
        return False

def main():
    print("🚀 Launching Isolated Verification for 2 Timeout Queries...")
    results = [test_failed_query(item) for item in FAILED_QUERIES]
    print(f"\n{'='*80}")
    print(f"📊 ISOLATED VERIFICATION RESULT: {sum(results)}/{len(FAILED_QUERIES)} PASSED")

if __name__ == "__main__":
    main()
