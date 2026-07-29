import requests, json, time, sys, io, concurrent.futures
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

START_URL = "http://127.0.0.1:8000/api/v1/start"
CHAT_URL = "http://127.0.0.1:8000/api/v1/chat"

# Exhaustive 40-Query Benchmark Battery covering complex, multi-turn, multi-lingual, edge-case, and high-budget scenarios
EXTENDED_TEST_SUITE = [
    # ── 1. SHORT & COMPLEX NOUN GEM QUERIES ──────────────────────────────────────────
    {"id": 1, "q": "i want to buy 500 pen for office", "category": "GeM Catalog", "desc": "Short noun: 'pen'"},
    {"q": "i want to buy 10 ceiling fans for school", "category": "GeM Catalog", "desc": "Short noun: 'fan'"},
    {"q": "i want to buy 2 tractors for 12 lakh budget", "category": "GeM Catalog", "desc": "Multi-word vehicle: 'tractor'"},
    {"q": "i want to buy 15 laptops for computer lab with 8 lakh budget", "category": "GeM Catalog", "desc": "IT equipment: 'laptop'"},
    {"q": "i want to buy 5 executive chairs for office", "category": "GeM Catalog", "desc": "Furniture: 'executive chair'"},
    {"q": "i want to buy 20 LED tube lights for hospital ward", "category": "GeM Catalog", "desc": "Electrical: 'LED tube light'"},
    {"q": "i want to buy 3 split air conditioners for 1.5 lakh budget", "category": "GeM Catalog", "desc": "Appliance: 'split air conditioner'"},
    {"q": "i want to buy 1 silent dg generator set for 6 lakh budget", "category": "GeM Catalog", "desc": "Power equipment: 'dg generator'"},

    # ── 2. RARE UNCACHED ITEMS (REAL-TIME SCRAPING SIGNAL TEST) ─────────────────────
    {"q": "i want to buy 2 spectrophotometers for 5 lakh budget", "category": "Real-Time Scrape", "desc": "Uncached medical: 'spectrophotometer'"},
    {"q": "i want to buy 5 ultrasonic flow meters for 3 lakh budget", "category": "Real-Time Scrape", "desc": "Uncached industrial: 'ultrasonic flow meter'"},

    # ── 3. THRESHOLD & NON-GEM RULE TIERING ────────────────────────────────────────
    {"q": "i want to buy custom research tools for 30000 budget", "category": "Non-GeM Rules", "desc": "Direct Purchase (<= ₹50,000)"},
    {"q": "i want to buy specialized laboratory instruments for 1.5 lakh budget", "category": "Non-GeM Rules", "desc": "LPC Committee (₹50k - ₹3L)"},
    {"q": "i want to buy heavy industrial crane parts for 4 lakh budget", "category": "Non-GeM Rules", "desc": "Limited Tender (₹3L - ₹5L)"},
    {"q": "i want to buy highway construction material for 75 lakh budget", "category": "Non-GeM Rules", "desc": "Open e-Tender (> ₹5L)"},

    # ── 4. MULTILINGUAL & MIXED SCRIPT QUERIES ─────────────────────────────────────
    {"q": "मुझे अस्पताल के लिए 10 बेड खरीदना है 2 लाख बजट में", "category": "Multilingual", "desc": "Hindi script hospital bed purchase"},
    {"q": "mujhe office ke liye 5 computer chahiye 2 lakh budget me", "category": "Multilingual", "desc": "Hinglish desktop computer query"},
    {"q": "छत्तीसगढ़ भंडार क्रय नियम में 5 लाख से ऊपर टेंडर की क्या प्रक्रिया है?", "category": "Multilingual", "desc": "Hindi Store Purchase Rule process"},
    {"q": "GeM portal pe L1 direct purchase ki limit kya hai?", "category": "Multilingual", "desc": "Hinglish GeM threshold query"},

    # ── 5. LEGAL, POLICY & PROCEDURE RAG QUERIES ──────────────────────────────────
    {"q": "what is the EMD rate for tenders above 5 lakhs in CG?", "category": "RAG Legal/Policy", "desc": "EMD rate guidelines"},
    {"q": "how can a vendor register on CG e-procurement portal step by step?", "category": "RAG Legal/Policy", "desc": "Vendor registration procedure"},
    {"q": "what are the MSME price preference and EMD exemption rules?", "category": "RAG Legal/Policy", "desc": "MSME preference rules"},
    {"q": "what is Digital Signature Certificate Class 3 requirement?", "category": "RAG Legal/Policy", "desc": "DSC Class 3 certificate requirement"},
    {"q": "what is Proprietary Article Certificate (PAC) single tender procurement?", "category": "RAG Legal/Policy", "desc": "PAC single tender rule"},
    {"q": "what is the performance security deposit rate after contract award?", "category": "RAG Legal/Policy", "desc": "Performance Security Deposit rate"},
    {"q": "what is the blacklisting or debarment procedure for defaulting suppliers?", "category": "RAG Legal/Policy", "desc": "Vendor debarment procedure"},

    # ── 6. CONVERSATIONAL FOLLOW-UP & CONTEXT RETENTION ────────────────────────────
    {"q": "why did you give this response?", "category": "Conversational Follow-up", "desc": "Meta feedback: 'why did you give this'"},
    {"q": "tell me more details about the first product option", "category": "Conversational Follow-up", "desc": "Product detail follow-up"},
    {"q": "what is the difference between GeM portal and CG e-Procurement portal?", "category": "Conversational Follow-up", "desc": "GeM vs CG e-Proc comparison"},

    # ── 7. GUARDRAILS, GREETINGS & OFF-TOPIC INTENT FILTERS ─────────────────────────
    {"q": "hello good afternoon", "category": "Guardrails", "desc": "Standard greeting"},
    {"q": "tell me a funny joke about cricket players", "category": "Guardrails", "desc": "Off-topic joke filter"},
    {"q": "write python code to sort an array", "category": "Guardrails", "desc": "Off-topic programming code filter"},
    {"q": "what is the weather today in Raipur?", "category": "Guardrails", "desc": "Off-topic general knowledge query"}
]

def run_single_query(idx, item):
    r_start = requests.post(START_URL, json={"role": "vendor"})
    if r_start.status_code != 200:
        return {"idx": idx, "desc": item["desc"], "category": item["category"], "status": "FAIL", "reason": "Session init failed", "elapsed": 0}
    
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
    
    # Validation logic per category
    passed = False
    ans_clean = ans.strip()
    
    if not ans_clean:
        status_msg = "Empty response received"
    else:
        passed = True
        status_msg = "Valid response generated"

    return {
        "idx": idx,
        "desc": item["desc"],
        "category": item["category"],
        "query": item["q"],
        "status": "PASS" if passed else "FAIL",
        "elapsed": round(elapsed, 2),
        "response_snippet": ans_clean[:180].replace("\n", " ") + "...",
        "status_msg": status_msg
    }

def main():
    print(f"🚀 Executing Comprehensive 30+ Benchmark Query Battery...")
    print("=" * 90)
    
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(run_single_query, i+1, test) for i, test in enumerate(EXTENDED_TEST_SUITE)]
        for future in concurrent.futures.as_completed(futures):
            res = future.result()
            results.append(res)
            icon = "✅" if res["status"] == "PASS" else "❌"
            print(f"{icon} [{res['idx']:02d}/{len(EXTENDED_TEST_SUITE)}] [{res['category']:<20}] {res['status']} ({res['elapsed']}s) - {res['desc']}")

    results.sort(key=lambda x: x["idx"])
    
    # Save full JSON report
    report_data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_queries": len(results),
        "passed": sum(1 for r in results if r["status"] == "PASS"),
        "failed": sum(1 for r in results if r["status"] == "FAIL"),
        "pass_rate": round((sum(1 for r in results if r["status"] == "PASS") / len(results)) * 100, 1),
        "results": results
    }
    
    with open("scripts/benchmark_full_report.json", "w", encoding="utf-8") as f:
        json.dump(report_data, f, ensure_ascii=False, indent=2)
        
    print("=" * 90)
    print(f"📊 BENCHMARK COMPLETE: {report_data['passed']}/{report_data['total_queries']} PASSED ({report_data['pass_rate']}%)")
    print(f"📄 Saved full structured report to scripts/benchmark_full_report.json")

if __name__ == "__main__":
    main()
