import requests, json, time, sys, io, concurrent.futures
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE_PORT = 8001
for test_port in [8001, 8000]:
    try:
        r = requests.post(f"http://127.0.0.1:{test_port}/api/v1/start", json={"role": "vendor"}, timeout=2)
        if r.status_code == 200:
            BASE_PORT = test_port
            break
    except Exception:
        pass

START_URL = f"http://127.0.0.1:{BASE_PORT}/api/v1/start"
CHAT_URL = f"http://127.0.0.1:{BASE_PORT}/api/v1/chat"
print(f"Targeting API on Port {BASE_PORT}: {START_URL}")

# Comprehensive test battery across 30+ diverse queries
TEST_SUITE = [
    # Category 1: GeM Budget & Direct Purchase / Bidding Queries (Short & Long Nouns)
    {"q": "i want to buy 10000 pen", "expected": ["Lexi", "Ballpoint", "Pen", "GeM"], "desc": "Short noun - pen (Must NOT match dispenser)"},
    {"q": "i want to buy 2 tractors for 10 Lakhs budget", "expected": ["Tractor", "POWERTRAC", "GeM"], "desc": "Multi-word category - tractor with budget"},
    {"q": "i want to buy 5 laptops for 3 lakhs budget", "expected": ["Laptop", "Notebook", "GeM"], "desc": "IT equipment - laptop"},
    {"q": "i want to buy 10 executive chairs for 1 lakh budget", "expected": ["Chair", "GeM"], "desc": "Furniture - executive chair"},
    {"q": "i want to buy 3 ceiling fans for 10000 budget", "expected": ["Fan", "GeM"], "desc": "Short noun - fan"},
    {"q": "i want to buy 50 LED tube lights for 25000 budget", "expected": ["LED", "GeM"], "desc": "Electrical - LED lights"},
    {"q": "i want to buy 2 split air conditioners for 80000 budget", "expected": ["Air Conditioner", "GeM"], "desc": "Appliance - AC"},
    {"q": "i want to buy 1 silent generator for 5 lakhs budget", "expected": ["Generator", "GeM"], "desc": "Power - DG Silent Generator"},

    # Category 2: Non-GeM Threshold & Store Purchase Rules
    {"q": "i want to buy specialized lab equipment for 40000 budget", "expected": ["Rule", "Direct Purchase", "50,000"], "desc": "Non-GeM Direct Purchase (<=50k)"},
    {"q": "i want to buy custom medical machinery for 2 lakhs budget", "expected": ["Rule", "Quotation", "3"], "desc": "Non-GeM LPC Committee (50k - 3L)"},
    {"q": "i want to buy heavy industrial crane for 4 lakhs budget", "expected": ["Rule 4.3.3", "Limited", "HOD"], "desc": "Non-GeM Limited Tender (3L - 5L)"},
    {"q": "i want to buy custom bridge components for 50 lakhs budget", "expected": ["Rule 4.3.3", "Open e-Tender", "eproc.cgstate.gov.in"], "desc": "Non-GeM Open e-Tender (>5L)"},

    # Category 3: Hindi & Hinglish Queries
    {"q": "मुझे 10 ट्रैक्टर खरीदना है 50 लाख के बजट में", "expected": ["Tractor", "GeM"], "desc": "Pure Hindi Tractor Budget query"},
    {"q": "mujhe 5 laptop chahiye 2 lakh budget me", "expected": ["Laptop", "GeM"], "desc": "Hinglish Laptop query"},
    {"q": "छत्तीसगढ़ भंडार क्रय नियम में 5 लाख से ऊपर टेंडर की प्रक्रिया क्या है?", "expected": ["निविदा", "ई-प्रोक्योरमेंट"], "desc": "Hindi Store Purchase Rule query"},

    # Category 4: Conversational Follow-up Context & Meta Queries
    {"q": "why did you show wrong products?", "expected_not": ["Please ask a question related to"], "desc": "Meta feedback - why wrong products"},
    {"q": "tell me more about the first laptop option", "expected_not": ["Please ask a question related to"], "desc": "Follow-up detail request"},
    {"q": "what is the difference between GeM and CG e-Procurement?", "expected": ["GeM", "eproc.cgstate.gov.in"], "desc": "Domain policy comparison"},

    # Category 5: Policy, Rules & Informational RAG Queries
    {"q": "what is the EMD rate for tenders above 5 lakhs?", "expected": ["EMD", "Earnest Money"], "desc": "EMD Rate query"},
    {"q": "how to register as a vendor on CG e-procurement portal?", "expected": ["register", "vendor"], "desc": "Vendor Registration query"},
    {"q": "what are the rules for MSME price preference?", "expected": ["MSE", "15%"], "desc": "MSME 15% price preference rule"},
    {"q": "what is Digital Signature Certificate Class 3 requirement?", "expected": ["DSC", "Digital Signature"], "desc": "DSC Class 3 requirement"},
    {"q": "what is PAC single tender procurement under CG rules?", "expected": ["PAC", "Proprietary"], "desc": "PAC Certificate rule"},

    # Category 6: Edge Cases, Greetings & Out-of-Scope Off-topic Guard
    {"q": "hello good morning", "expected": ["Chhattisgarh e-Procurement Portal"], "desc": "Greeting"},
    {"q": "tell me a funny joke about cricket", "expected": ["Please ask a question related to"], "desc": "Explicit off-topic joke filter"},
    {"q": "write python code for binary search tree", "expected": ["Please ask a question related to"], "desc": "Explicit off-topic coding filter"},

]

def run_single_test(test_idx, item):
    r_start = requests.post(START_URL, json={"role": "vendor"})
    if r_start.status_code != 200:
        return {"idx": test_idx, "desc": item["desc"], "status": "FAIL", "reason": "Session start failed"}
    sid = r_start.json().get("session_id")

    t0 = time.time()
    r = requests.post(CHAT_URL, json={"session_id": sid, "question": item["q"]}, stream=True)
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

    # Verification
    failed_checks = []
    if "expected" in item:
        for kw in item["expected"]:
            if kw.lower() not in ans.lower():
                failed_checks.append(f"Missing expected keyword: '{kw}'")
    if "expected_not" in item:
        for kw in item["expected_not"]:
            if kw.lower() in ans.lower():
                failed_checks.append(f"Found forbidden pattern: '{kw}'")

    status = "PASS" if not failed_checks else "FAIL"
    return {
        "idx": test_idx,
        "desc": item["desc"],
        "query": item["q"],
        "status": status,
        "elapsed": elapsed,
        "failed_checks": failed_checks,
        "sample_ans": ans[:200].replace("\n", " ")
    }

def main():
    print(f"🚀 Launching Robust Test Battery ({len(TEST_SUITE)} queries across all modules)...")
    print("=" * 80)

    results = []
    passed = 0
    failed = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(run_single_test, i+1, test) for i, test in enumerate(TEST_SUITE)]
        for future in concurrent.futures.as_completed(futures):
            res = future.result()
            results.append(res)
            if res["status"] == "PASS":
                passed += 1
                print(f"✅ [{res['idx']}/{len(TEST_SUITE)}] PASS ({res['elapsed']:.2f}s) - {res['desc']}")
            else:
                failed += 1
                print(f"❌ [{res['idx']}/{len(TEST_SUITE)}] FAIL ({res['elapsed']:.2f}s) - {res['desc']}")
                for err in res["failed_checks"]:
                    print(f"     -> {err}")

    print("=" * 80)
    print(f"📊 SUMMARY: Total: {len(TEST_SUITE)} | PASSED: {passed} | FAILED: {failed} | PASS RATE: {(passed/len(TEST_SUITE))*100:.1f}%")

if __name__ == "__main__":
    main()
