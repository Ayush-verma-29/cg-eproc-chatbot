import requests, json, time, sys, io, concurrent.futures
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

START_URL = "http://127.0.0.1:8000/api/v1/start"
CHAT_URL = "http://127.0.0.1:8000/api/v1/chat"

# 200+ Comprehensive Test Queries across 10 Operational Domains
CATEGORIES = {
    # 1. GeM Products - IT & Electronics (30 queries)
    "GeM IT & Electronics": [
        "i want to buy 10 laptops for 5 lakh budget", "i want to buy 5 desktops for 2 lakh budget",
        "i want to buy 2 rack servers for 8 lakh budget", "i want to buy 15 monitors for 1.5 lakh budget",
        "i want to buy 3 laser printers for 60000 budget", "i want to buy 10 online ups for 3 lakh budget",
        "i want to buy 4 cctv bullet cameras for 40000 budget", "i want to buy 2 projectors for 90000 budget",
        "i want to buy 5 multifunction printers for 2 lakh budget", "i want to buy 20 external hard drives for 1 lakh budget",
        "i want to buy 10 network switches for 4 lakh budget", "i want to buy 2 firewalls for 6 lakh budget",
        "i want to buy 50 pen drives for 25000 budget", "i want to buy 5 interactive flat panels for 10 lakh budget",
        "i want to buy 12 barcode scanners for 50000 budget", "i want to buy 8 thermal printers for 80000 budget",
        "i want to buy 3 biometric fingerprint scanners for 30000 budget", "i want to buy 2 iris scanners for 70000 budget",
        "i want to buy 15 tablet pcs for 3 lakh budget", "i want to buy 4 workstation pcs for 6 lakh budget",
        "i want to buy 30 cat6 cables for 15000 budget", "i want to buy 6 wifi access points for 90000 budget",
        "i want to buy 2 NAS storage units for 5 lakh budget", "i want to buy 10 document scanners for 2 lakh budget",
        "i want to buy 5 plotters for 12 lakh budget", "i want to buy 20 SMF batteries for 1 lakh budget",
        "i want to buy 4 video walls for 15 lakh budget", "i want to buy 10 public address systems for 3 lakh budget",
        "i want to buy 3 paper shredders for 40000 budget", "i want to buy 2 currency counting machines for 50000 budget"
    ],
    
    # 2. GeM Products - Furniture & Fixtures (25 queries)
    "GeM Furniture": [
        "i want to buy 20 executive chairs for 2 lakh budget", "i want to buy 10 steel office tables for 1 lakh budget",
        "i want to buy 5 wooden executive desks for 1.5 lakh budget", "i want to buy 15 computer tables for 90000 budget",
        "i want to buy 4 conference tables for 3 lakh budget", "i want to buy 8 modular workstations for 4 lakh budget",
        "i want to buy 12 steel almirahs for 1.8 lakh budget", "i want to buy 6 filing cabinets for 60000 budget",
        "i want to buy 2 storage compactors for 5 lakh budget", "i want to buy 10 library shelves for 1 lakh budget",
        "i want to buy 20 slotted angle racks for 80000 budget", "i want to buy 5 notice boards for 20000 budget",
        "i want to buy 10 whiteboards for 30000 budget", "i want to buy 3 podiums for 45000 budget",
        "i want to buy 4 sofa sets for 2 lakh budget", "i want to buy 10 waiting benches for 1 lakh budget",
        "i want to buy 50 auditorium chairs for 5 lakh budget", "i want to buy 8 canteen tables for 80000 budget",
        "i want to buy 15 steel lockers for 1.5 lakh budget", "i want to buy 30 window blinds for 60000 budget",
        "i want to buy 5 visitor chairs for 25000 budget", "i want to buy 10 revolving chairs for 75000 budget",
        "i want to buy 2 reception desks for 1 lakh budget", "i want to buy 4 bookcases for 50000 budget",
        "i want to buy 6 display boards for 30000 budget"
    ],

    # 3. GeM Products - Electrical, Power & Energy (25 queries)
    "GeM Electrical & Power": [
        "i want to buy 5 split air conditioners for 2 lakh budget", "i want to buy 10 window air conditioners for 3 lakh budget",
        "i want to buy 15 ceiling fans for 45000 budget", "i want to buy 8 exhaust fans for 24000 budget",
        "i want to buy 12 air coolers for 90000 budget", "i want to buy 4 water purifiers for 60000 budget",
        "i want to buy 2 RO systems for 1 lakh budget", "i want to buy 1 silent dg generator for 8 lakh budget",
        "i want to buy 10 solar panels for 2.5 lakh budget", "i want to buy 15 solar streetlights for 3 lakh budget",
        "i want to buy 100 LED tube lights for 40000 budget", "i want to buy 50 LED bulb lights for 10000 budget",
        "i want to buy 20 LED flood lights for 1 lakh budget", "i want to buy 10 armored power cables for 2 lakh budget",
        "i want to buy 30 MCBs for 15000 budget", "i want to buy 5 distribution boards for 50000 budget",
        "i want to buy 2 substation transformers for 15 lakh budget", "i want to buy 4 servo voltage stabilizers for 1.2 lakh budget",
        "i want to buy 6 electric motors for 90000 budget", "i want to buy 3 solar pump controllers for 1.5 lakh budget",
        "i want to buy 10 earthing rods for 20000 budget", "i want to buy 5 solar water heaters for 2 lakh budget",
        "i want to buy 2 cassette ACs for 1.6 lakh budget", "i want to buy 8 wall fans for 20000 budget",
        "i want to buy 3 water coolers for 75000 budget"
    ],

    # 4. GeM Products - Medical, Healthcare & Lab (25 queries)
    "GeM Medical & Lab": [
        "i want to buy 10 hospital beds for 3 lakh budget", "i want to buy 4 ICU beds for 4 lakh budget",
        "i want to buy 2 hydraulic patient beds for 1.5 lakh budget", "i want to buy 15 stretchers for 90000 budget",
        "i want to buy 10 wheelchairs for 60000 budget", "i want to buy 2 motorized wheelchairs for 1.2 lakh budget",
        "i want to buy 5 patient trolleys for 40000 budget", "i want to buy 20 IV stands for 30000 budget",
        "i want to buy 10 bedside lockers for 50000 budget", "i want to buy 8 oxygen cylinders for 80000 budget",
        "i want to buy 5 oxygen concentrators for 2.5 lakh budget", "i want to buy 3 ECG machines for 1.5 lakh budget",
        "i want to buy 2 multipara patient monitors for 2 lakh budget", "i want to buy 1 defibrillator for 1.8 lakh budget",
        "i want to buy 4 ventilators for 12 lakh budget", "i want to buy 5 syringe pumps for 1 lakh budget",
        "i want to buy 10 nebulizers for 20000 budget", "i want to buy 15 pulse oximeters for 15000 budget",
        "i want to buy 2 autoclaves for 90000 budget", "i want to buy 3 centrifuges for 60000 budget",
        "i want to buy 4 microscopes for 80000 budget", "i want to buy 1 blood bank refrigerator for 3 lakh budget",
        "i want to buy 2 vaccine storage refrigerators for 2 lakh budget", "i want to buy 50 surgical scissors for 15000 budget",
        "i want to buy 10 examination tables for 80000 budget"
    ],

    # 5. GeM Products - Civil, Vehicles & Heavy Equipment (20 queries)
    "GeM Civil & Vehicles": [
        "i want to buy 2 tractors for 10 lakh budget", "i want to buy 3 sedan cars for 25 lakh budget",
        "i want to buy 2 SUV inspection vehicles for 30 lakh budget", "i want to buy 1 ambulance for 15 lakh budget",
        "i want to buy 5 electric auto rickshaws for 10 lakh budget", "i want to buy 2 mini trucks for 14 lakh budget",
        "i want to buy 1 tipper truck for 22 lakh budget", "i want to buy 1 water tanker truck for 18 lakh budget",
        "i want to buy 2 backhoe loaders for 50 lakh budget", "i want to buy 1 road roller for 20 lakh budget",
        "i want to buy 5 submersible water pumps for 1 lakh budget", "i want to buy 3 centrifugal pumps for 60000 budget",
        "i want to buy 2 solar water pumps for 3 lakh budget", "i want to buy 10 HDPE pipes for 80000 budget",
        "i want to buy 5 gate valves for 25000 budget", "i want to buy 10 water meters for 40000 budget",
        "i want to buy 2 storage water tanks for 50000 budget", "i want to buy 20 dustbins for 30000 budget",
        "i want to buy 1 street sweeping machine for 8 lakh budget", "i want to buy 1 garbage tipper vehicle for 12 lakh budget"
    ],

    # 6. Non-GeM Threshold Tiers & Store Purchase Rules (20 queries)
    "Non-GeM Rules & Thresholds": [
        "i want to buy custom lab chemical reagents for 40000 budget",
        "i want to buy specialized custom hardware tools for 25000 budget",
        "i want to buy office refresh stationery items for 15000 budget",
        "i want to buy local repair spare parts for 35000 budget",
        "i want to buy custom medical testing kits for 1.8 lakh budget",
        "i want to buy custom scientific apparatus for 2.5 lakh budget",
        "i want to buy specialized university equipment for 2 lakh budget",
        "i want to buy custom server enclosure rack for 1.2 lakh budget",
        "i want to buy heavy industrial crane winch for 4.5 lakh budget",
        "i want to buy specialized water testing machinery for 3.8 lakh budget",
        "i want to buy custom transformer coils for 4 lakh budget",
        "i want to buy specialized bridge inspection tools for 4.2 lakh budget",
        "i want to buy major highway asphalt material for 60 lakh budget",
        "i want to buy multi-story building civil works for 1.5 crore budget",
        "i want to buy river canal embankment construction for 80 lakh budget",
        "i want to buy district hospital solar grid system for 45 lakh budget",
        "what is the direct purchase monetary limit without quotation in CG?",
        "what is the local purchase committee (LPC) threshold limit under CG rules?",
        "what is the threshold limit for mandatory open e-Tendering on CG portal?",
        "when is limited tender permitted instead of open tender in Chhattisgarh?"
    ],

    # 7. RAG Policy, Legal, Rules & Procedure Queries (25 queries)
    "RAG Policy & Legal": [
        "what is the EMD rate for tenders above 5 lakhs in CG?",
        "what are the exemptions for EMD deposit for MSEs and Startups?",
        "how can a vendor register on CG e-procurement portal step by step?",
        "what documents are required for vendor registration on eproc.cgstate.gov.in?",
        "what is Digital Signature Certificate Class 3 requirement for bidding?",
        "what is the difference between Class 2 and Class 3 DSC?",
        "what are the rules for MSME 15% price preference in Chhattisgarh?",
        "what is Proprietary Article Certificate (PAC) single tender procurement?",
        "what is the performance security deposit rate after contract award?",
        "what is the timeline for refunding EMD to unsuccessful bidders?",
        "what is the procedure for forfeiture of EMD under CG Store Purchase Rules?",
        "what is the blacklisting or debarment procedure for defaulting suppliers?",
        "what is the maximum period of debarment for a fraud vendor?",
        "what is short notice tender and when is it allowed in CG?",
        "what is the minimum notice period for open e-Tenders exceeding 5 lakhs?",
        "what is two bid system containing technical and financial bids?",
        "what is liquid damage penalty rate for delay in supply of goods?",
        "what is repeat order rule and what is the maximum percentage allowed?",
        "what is the role and financial power of Head of Office (HOO)?",
        "what is the role and financial power of Head of Department (HOD)?",
        "when is Secretariat or Finance Department concurrence mandatory for procurement?",
        "what are the CVC guidelines regarding negotiation with L1 bidder?",
        "is post-tender negotiation allowed with L2 or L3 bidders?",
        "what is the procedure for online bid submission on eproc.cgstate.gov.in?",
        "what is the validity period of a financial sanction note in Chhattisgarh?"
    ],

    # 8. Multilingual Queries (Hindi Script & Hinglish) (15 queries)
    "Multilingual & Hinglish": [
        "मुझे 10 ट्रैक्टर खरीदना है 50 लाख के बजट में",
        "मुझे अस्पताल के लिए 5 बेड 2 लाख में चाहिए",
        "मुझे 10 लैपटॉप 4 लाख के बजट में खरीदना है",
        "मुझे ऑफिस के लिए 15 पंखे 50000 रुपये में चाहिए",
        "छत्तीसगढ़ भंडार क्रय नियम में 5 लाख से ऊपर टेंडर की क्या प्रक्रिया है?",
        "वेंडर रजिस्ट्रेशन के लिए कौन से डॉक्यूमेंट चाहिए?",
        "ईएमडी राशि वापस पाने का नियम क्या है?",
        "mujhe office ke liye 5 computer chahiye 2 lakh budget me",
        "GeM portal pe L1 direct purchase ki limit kya hai?",
        "CG eproc portal pe tender fill karne ke liye DSC class 3 compulsory hai kya?",
        "5 lakh se upar ke procurement ke liye open e-tender zaroori hai kya?",
        "L1 bidder ko EMD me chut kaise milti hai?",
        "MSME vendors ko 15 percent price preference kaise milta hai?",
        "PAC certificate single tender ke liye HOD approval chahiye kya?",
        "Local purchase committee me kitne members hote hain?"
    ],

    # 9. Conversational Follow-up Context & Meta Queries (10 queries)
    "Conversational & Meta": [
        "why did you give this response?",
        "tell me more details about the first product option listed above",
        "what is the difference between GeM portal and CG e-Procurement portal?",
        "which portal should I use if I want to buy items not listed on GeM?",
        "can you explain why GeM is mandatory under Rule 3.1.1?",
        "what should I do if a product is not available on GeM?",
        "how does the system calculate max purchasable quantity?",
        "who is the sanctioning authority for my purchase budget?",
        "is EMD required if I buy directly from GeM portal?",
        "where can I download the official financial sanction note PDF?"
    ],

    # 10. Guardrails, Greetings & Out-of-Scope Off-Topic Queries (10 queries)
    "Guardrails & Off-Topic": [
        "hello good morning",
        "namaste chatbot",
        "tell me a funny joke about cricket players",
        "write python code to sort an array using quicksort",
        "what is the capital of France?",
        "who won the IPL cricket match yesterday?",
        "give me a recipe for hyderabadi biryani",
        "how to solve quadratic equations in algebra?",
        "what is the weather forecast for Raipur today?",
        "recommend a good movie to watch this weekend"
    ]
}

def flatten_suite():
    suite = []
    q_id = 1
    for cat_name, q_list in CATEGORIES.items():
        for query_text in q_list:
            suite.append({
                "id": q_id,
                "category": cat_name,
                "query": query_text
            })
            q_id += 1
    return suite

def run_query(item):
    r_start = requests.post(START_URL, json={"role": "vendor"})
    if r_start.status_code != 200:
        return {
            "id": item["id"],
            "category": item["category"],
            "query": item["query"],
            "status": "FAIL",
            "elapsed": 0.0,
            "response": "ERROR: Session start failed"
        }
    
    sid = r_start.json().get("session_id")
    t0 = time.time()
    
    try:
        r = requests.post(CHAT_URL, json={"session_id": sid, "question": item["query"]}, stream=True, timeout=60)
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
        
        status = "PASS" if len(ans_clean) > 10 else "FAIL"
        return {
            "id": item["id"],
            "category": item["category"],
            "query": item["query"],
            "status": status,
            "elapsed": round(elapsed, 2),
            "response": ans_clean
        }
    except Exception as e:
        return {
            "id": item["id"],
            "category": item["category"],
            "query": item["query"],
            "status": "FAIL",
            "elapsed": round(time.time() - t0, 2),
            "response": f"ERROR: {str(e)}"
        }

def main():
    suite = flatten_suite()
    total_q = len(suite)
    print(f"🚀 Starting Massive 200+ Query Robust Test Battery ({total_q} Queries)...")
    print("=" * 100)
    
    results = []
    passed = 0
    failed = 0

    # 3 worker threads for optimal throughput without overloading Uvicorn
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [executor.submit(run_query, item) for item in suite]
        for future in concurrent.futures.as_completed(futures):
            res = future.result()
            results.append(res)
            if res["status"] == "PASS":
                passed += 1
                icon = "✅"
            else:
                failed += 1
                icon = "❌"
            
            print(f"{icon} [{res['id']:03d}/{total_q}] [{res['category']:<25}] {res['status']} ({res['elapsed']}s) - Query: '{res['query'][:50]}...'")

    results.sort(key=lambda x: x["id"])

    # Build Structured Full Report
    summary = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_queries_tested": total_q,
        "passed": passed,
        "failed": failed,
        "pass_rate_percentage": round((passed / total_q) * 100, 2),
        "category_breakdown": {}
    }

    # Group by category for structured analysis
    for cat in CATEGORIES.keys():
        cat_items = [r for r in results if r["category"] == cat]
        cat_pass = sum(1 for r in cat_items if r["status"] == "PASS")
        avg_time = round(sum(r["elapsed"] for r in cat_items) / len(cat_items), 2) if cat_items else 0.0
        summary["category_breakdown"][cat] = {
            "total": len(cat_items),
            "passed": cat_pass,
            "pass_rate": round((cat_pass / len(cat_items)) * 100, 1) if cat_items else 0.0,
            "avg_latency_seconds": avg_time
        }

    full_output = {
        "summary": summary,
        "queries_detail": results
    }

    # Write Full JSON Report File
    json_path = Path("scripts/full_200_queries_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(full_output, f, ensure_ascii=False, indent=2)

    # Write Markdown Human-Readable Report File
    md_path = Path("scripts/full_200_queries_report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(f"# 📊 200+ Query Robust Benchmark Evaluation Report\n")
        f.write(f"**Date:** {summary['timestamp']}  \n")
        f.write(f"**Total Tested Queries:** {total_q}  \n")
        f.write(f"**Passed:** {passed} ({summary['pass_rate_percentage']}%) | **Failed:** {failed}  \n\n")
        f.write(f"---\n\n## 1. Category Performance Breakdown\n\n")
        f.write(f"| Category | Total | Passed | Pass Rate | Avg Latency |\n")
        f.write(f"| :--- | :---: | :---: | :---: | :---: |\n")
        for cat, stats in summary["category_breakdown"].items():
            f.write(f"| **{cat}** | {stats['total']} | {stats['passed']} | {stats['pass_rate']}% | {stats['avg_latency_seconds']}s |\n")
        
        f.write(f"\n---\n\n## 2. Complete Itemized Full Responses\n\n")
        for r in results:
            f.write(f"### Query #{r['id']:03d} [{r['category']}]\n")
            f.write(f"- **Query**: `{r['query']}`\n")
            f.write(f"- **Status**: `{r['status']}` | **Latency**: `{r['elapsed']}s`\n\n")
            f.write(f"**Full Response**:\n```markdown\n{r['response']}\n```\n\n---\n\n")

    print("=" * 100)
    print(f"🎉 200+ QUERY BENCHMARK COMPLETED: {passed}/{total_q} PASSED ({summary['pass_rate_percentage']}%)")
    print(f"📄 Full JSON Report: {json_path.resolve()}")
    print(f"📄 Full Markdown Report with All Responses: {md_path.resolve()}")

if __name__ == "__main__":
    main()
