import requests
import json

BASE_URL = "http://127.0.0.1:8001/api/v1"

test_cases = [
    # ── PILLAR 1: Vendor Manuals ──────────────────────────────────────────────
    {
        "pillar": "1. Vendor Manual (CHiPS Manuals)",
        "query": "bid submission process in e-procurement portal",
        "expected_kw": ["CHiPS_Bid_Submission_Manual_English.pdf", "quotation", "price", "step"],
    },
    {
        "pillar": "1. Vendor Manual (CHiPS Manuals)",
        "query": "how to map renewed dsc on portal profile",
        "expected_kw": ["dsc", "profile", "register", "certificate"],
    },

    # ── PILLAR 2: Government Rules Manual ──────────────────────────────────────
    {
        "pillar": "2. Government Rules Manual (CG SPR & GFR)",
        "query": "what rule related to security bid",
        "expected_kw": ["Rule 4.7", "EMD", "Store Purchase", "1%"],
    },
    {
        "pillar": "2. Government Rules Manual (CG SPR & GFR)",
        "query": "rule 170 in gfr",
        "expected_kw": ["170", "EMD", "Bid Security"],
    },

    # ── PILLAR 3: GeM Budget Engine ───────────────────────────────────────────
    {
        "pillar": "3. GeM Budget Engine (Catalog Matrix & Math)",
        "query": "10 laptops for 2 Lakhs budget",
        "expected_kw": ["GeM", "Matrix", "L1", "Sanction", "Budget"],
    },
    {
        "pillar": "3. GeM Budget Engine (Catalog Matrix & Math)",
        "query": "5 office chairs for 40000 rupees",
        "expected_kw": ["GeM", "Matrix", "L1", "Budget"],
    },
]

def run_tests():
    results = []
    for idx, tc in enumerate(test_cases, 1):
        print(f"--- Test #{idx}: [{tc['pillar']}] ---")
        print(f"Query: \"{tc['query']}\"")
        
        # Start fresh session for each test
        resp = requests.post(f"{BASE_URL}/start", json={"role": "unified"})
        if resp.status_code != 200:
            print(f"Failed to start session: {resp.text}")
            continue
        session_id = resp.json()["session_id"]
        
        chat_resp = requests.post(f"{BASE_URL}/chat", json={"question": tc["query"], "session_id": session_id})
        raw_text = chat_resp.text
        
        full_text = ""
        sources = []
        rule_citations = []
        for line in raw_text.splitlines():
            if line.startswith("data: "):
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    data_obj = json.loads(data_str)
                    if data_obj.get("type") == "start":
                        sources = data_obj.get("sources", [])
                        rule_citations = data_obj.get("rule_citations", [])
                    elif data_obj.get("type") == "token":
                        full_text += data_obj.get("text", "")
                except Exception:
                    pass

        passed = any(kw.lower() in full_text.lower() or any(kw.lower() in s.lower() for s in sources) for kw in tc["expected_kw"])
        status = "PASSED [OK]" if passed else "FAILED [ERR]"
        
        print(f"Status: {status}")
        print(f"Sources: {[str(s).encode('ascii', 'ignore').decode() for s in sources[:3]]}")
        print(f"Citations: {[str(c).encode('ascii', 'ignore').decode() for c in rule_citations[:3]]}")
        print(f"Snippet: {full_text[:180].replace(chr(10), ' ').encode('ascii', 'ignore').decode()}...\n")
        
        results.append({
            "num": idx,
            "pillar": tc["pillar"],
            "query": tc["query"],
            "status": status,
            "sources": sources,
            "citations": rule_citations,
            "snippet": full_text[:200]
        })

    print("==================================================")
    print("SUMMARY OF THREE-PILLAR VERIFICATION")
    print("==================================================")
    for r in results:
        print(f"Test #{r['num']} [{r['status']}]: {r['query']}")

if __name__ == "__main__":
    run_tests()
