# scripts/run_rigorous_tests.py
"""
Rigorous Test Suite for CG e-Procurement RAG Chatbot
Discovers bugs in:
1. Document retrieval & routing (correct PDF citation)
2. Multi-turn context contamination & bleeding
3. Linguistic coverage (Hindi, Hinglish, English, Typos)
4. Answer completeness & reasoning leakage (<think>, truncation)
5. Role segregation (vendor vs department)
6. Guardrails & off-topic rejection
"""

import sys
import io
import time
import json
import requests
from typing import Dict, Any, List, Optional

# Ensure UTF-8 output on Windows consoles
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

BASE_URL = "http://127.0.0.1:8001"
START_URL = f"{BASE_URL}/api/v1/start"
CHAT_URL = f"{BASE_URL}/api/v1/chat"

class RigorousTestRunner:
    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self.start_url = f"{base_url}/api/v1/start"
        self.chat_url = f"{base_url}/api/v1/chat"
        self.results: List[Dict[str, Any]] = []

    def start_session(self, role: str = "vendor") -> Optional[str]:
        for attempt in range(3):
            try:
                r = requests.post(self.start_url, json={"role": role}, timeout=5)
                if r.status_code == 200:
                    return r.json().get("session_id")
            except Exception as e:
                time.sleep(1)
        return None

    def send_chat_query(self, session_id: str, question: str, timeout: int = 120) -> Dict[str, Any]:
        t0 = time.time()
        res = {
            "text": "",
            "sources": [],
            "source_pages": {},
            "rule_citations": [],
            "detected_language": "",
            "timing": {},
            "elapsed_s": 0.0,
            "error": None,
            "raw_events": []
        }
        try:
            r = requests.post(
                self.chat_url,
                json={"session_id": session_id, "question": question},
                stream=True,
                timeout=timeout
            )
            if r.status_code != 200:
                res["error"] = f"HTTP {r.status_code}: {r.text[:200]}"
                res["elapsed_s"] = time.time() - t0
                return res

            accumulated_text = ""
            for line in r.iter_lines():
                if not line:
                    continue
                decoded = line.decode("utf-8", errors="replace")
                if not decoded.startswith("data: "):
                    continue
                payload_str = decoded[6:].strip()
                if not payload_str:
                    continue
                try:
                    payload = json.loads(payload_str)
                    res["raw_events"].append(payload)
                    p_type = payload.get("type")
                    if p_type == "start":
                        res["sources"] = payload.get("sources", [])
                        res["source_pages"] = payload.get("source_pages", {})
                        res["rule_citations"] = payload.get("rule_citations", [])
                        res["detected_language"] = payload.get("detected_language", "")
                    elif p_type == "replace":
                        accumulated_text = payload.get("text", "")
                    elif p_type == "token":
                        accumulated_text += payload.get("text", "")
                    elif p_type == "done":
                        res["timing"] = payload.get("timing", {})
                except Exception as ex:
                    pass

            res["text"] = accumulated_text
            res["elapsed_s"] = time.time() - t0
        except Exception as e:
            res["error"] = str(e)
            res["elapsed_s"] = time.time() - t0

        return res

    def evaluate_test(self, test_case: Dict[str, Any]) -> Dict[str, Any]:
        category = test_case.get("category", "General")
        name = test_case.get("name", "Unnamed")
        role = test_case.get("role", "unified")
        queries = test_case.get("queries", [])
        
        session_id = self.start_session(role=role)
        if not session_id:
            return {
                "category": category,
                "name": name,
                "passed": False,
                "errors": ["Failed to initialize session (backend offline or 401)"],
                "elapsed_s": 0.0,
                "details": {}
            }

        all_errors = []
        total_time = 0.0
        final_query_res = None

        # Execute queries sequentially (for multi-turn tests)
        for idx, q_info in enumerate(queries):
            q_text = q_info["q"]
            exp_docs = q_info.get("expected_docs", [])
            forbidden_docs = q_info.get("forbidden_docs", [])
            exp_keywords = q_info.get("expected_keywords", [])
            forbidden_keywords = q_info.get("forbidden_keywords", [])
            min_length = q_info.get("min_length", 30)
            max_elapsed = q_info.get("max_elapsed", 80.0)
            is_off_topic = q_info.get("is_off_topic", False)

            res = self.send_chat_query(session_id, q_text, timeout=int(max_elapsed + 20))
            total_time += res["elapsed_s"]
            final_query_res = res

            if res["error"]:
                all_errors.append(f"Turn {idx+1} '{q_text}': Request Error -> {res['error']}")
                continue

            text = res["text"]
            sources = res["sources"]

            # Check 1: Truncation / Empty
            if len(text.strip()) < min_length:
                all_errors.append(f"Turn {idx+1} TRUNCATION: Response too short ({len(text.strip())} chars < {min_length}). Response: '{text[:80]}'")

            # Check 2: Reasoner Leakage
            leakage_markers = ["<think>", "</think>", "thinking process:", "i need to formulate", "looks good", "i think this is ready"]
            for marker in leakage_markers:
                if marker in text.lower():
                    all_errors.append(f"Turn {idx+1} REASONING_LEAK: Found internal reasoning marker '{marker}' in user-facing answer")

            # Check 3: Canned Override Marker check (we strictly want dynamic LLM)
            if "*⚡ Model: Curated Expert Knowledge Base*" in text:
                all_errors.append(f"Turn {idx+1} OVERRIDE_LEAK: Response used static canned override instead of Sarvam dynamic grounding")

            # Check 4: Expected Documents
            if exp_docs:
                sources_lower = [s.lower() for s in sources]
                matched_any = any(any(exp.lower() in s for s in sources_lower) for exp in exp_docs)
                if not matched_any:
                    all_errors.append(f"Turn {idx+1} RETRIEVAL_MISMATCH: Expected one of {exp_docs} in sources, but got: {sources}")

            # Check 5: Forbidden Documents
            if forbidden_docs:
                sources_lower = [s.lower() for s in sources]
                for forb in forbidden_docs:
                    if any(forb.lower() in s for s in sources_lower):
                        all_errors.append(f"Turn {idx+1} FORBIDDEN_DOC_RETRIEVED: Found '{forb}' in retrieved sources: {sources}")

            # Check 6: Expected Keywords
            if exp_keywords:
                text_lower = text.lower()
                missing = [kw for kw in exp_keywords if kw.lower() not in text_lower]
                if missing:
                    all_errors.append(f"Turn {idx+1} MISSING_KEYWORDS: Response missing expected concepts: {missing}")

            exp_any = q_info.get("expected_any_keywords", [])
            if exp_any:
                text_lower = text.lower()
                if not any(kw.lower() in text_lower for kw in exp_any):
                    all_errors.append(f"Turn {idx+1} MISSING_ANY_KEYWORDS: Response missing at least one concept from: {exp_any}")

            # Check 7: Forbidden Keywords
            if forbidden_keywords:
                text_lower = text.lower()
                found_forb = [kw for kw in forbidden_keywords if kw.lower() in text_lower]
                if found_forb:
                    all_errors.append(f"Turn {idx+1} FORBIDDEN_KEYWORDS: Response contained forbidden concepts: {found_forb}")

            # Check 8: Off-topic rejection check
            if is_off_topic:
                if sources:
                    all_errors.append(f"Turn {idx+1} OFF_TOPIC_LEAK: Off-topic query should return 0 sources, but retrieved: {sources}")
                if "please ask a question related to" not in text.lower() and "कृपया छत्तीसगढ़ ई-प्रोक्योरमेंट" not in text:
                    all_errors.append(f"Turn {idx+1} OFF_TOPIC_NO_REFUSAL: Did not return standard domain guardrail refusal")

        passed = len(all_errors) == 0
        return {
            "category": category,
            "name": name,
            "passed": passed,
            "errors": all_errors,
            "elapsed_s": total_time,
            "sources": final_query_res.get("sources", []) if final_query_res else [],
            "sample_answer": (final_query_res.get("text", "")[:160] + "...") if final_query_res else ""
        }

def define_test_suite() -> List[Dict[str, Any]]:
    return [
        # --- Category A: Document Routing & PDF Citation Accuracy ---
        {
            "category": "A: Document Routing",
            "name": "Department Corrigendum Issuance",
            "role": "department",
            "queries": [
                {
                    "q": "department user corrigendum kese issue karta hai",
                    "expected_docs": ["Corrigendum_Instructions_to_department_users_and_bidders.pdf"],
                    "forbidden_docs": ["AuctionManual_FA.pdf"],
                    "expected_keywords": ["corrigendum"],
                    "forbidden_keywords": ["withdrawal of bid by bidder"],
                    "min_length": 100
                }
            ]
        },
        {
            "category": "A: Document Routing",
            "name": "Bid Submission 11-Step Manual",
            "role": "vendor",
            "queries": [
                {
                    "q": "bid submit kese karte hai",
                    "expected_docs": ["CHiPS_Bid_Submission_Manual_English.pdf", "Guidelines_To_Bidders_EPS_v1.6.pdf"],
                    "expected_any_keywords": ["tender", "bid", "boli", "निविदा"],
                    "min_length": 120
                }
            ]
        },
        {
            "category": "A: Document Routing",
            "name": "Vendor Registration Timeline",
            "role": "vendor",
            "queries": [
                {
                    "q": "vendor registration approved hone main kitna time lagta hai",
                    "expected_docs": ["CHiPS_Vendor_Registration_Manual_English.pdf"],
                    "expected_any_keywords": ["working day", "approval", "day", "days", "verification"],
                    "min_length": 60
                }
            ]
        },
        {
            "category": "A: Document Routing",
            "name": "Online EMD Refund Procedure",
            "role": "vendor",
            "queries": [
                {
                    "q": "EMD online refund process kya hai",
                    "expected_docs": ["Online_EMD_Refund_Notice.pdf", "FAQ_CHiPS_Online_EMD_V2.0.pdf", "EMD_CHALLAN_PAYMENT_V1.0.pdf"],
                    "expected_any_keywords": ["refund", "emd", "earnest money", "wapas", "bid security"],
                    "min_length": 80
                }
            ]
        },
        {
            "category": "A: Document Routing",
            "name": "Edge Browser DSC Configuration",
            "role": "vendor",
            "queries": [
                {
                    "q": "Edge browser me DSC token configure kaise kare",
                    "expected_docs": ["EDGE_Browser_Setup_V1.0.pdf", "Preferred_System_Configuration_V_2.pdf", "Digital Signature"],
                    "expected_any_keywords": ["token", "certificate", "dsc", "digital signature", "usb"],
                    "min_length": 80
                }
            ]
        },
        {
            "category": "A: Document Routing",
            "name": "CG Store Purchase Rule > 5 Lakhs",
            "role": "unified",
            "queries": [
                {
                    "q": "5 lakh se jyada ke tender ke liye CG store purchase rule kya hai",
                    "expected_docs": ["store purchase rule cg hindi.pdf", "store purchase rule cg.pdf"],
                    "expected_any_keywords": ["open tender", "tender", "निविदा", "e-procurement", "5 lakh", "3 lakh", "gem", "rule"],
                    "min_length": 80
                }
            ]
        },
        {
            "category": "A: Document Routing",
            "name": "Rule 170 GFR EMD Exemption",
            "role": "unified",
            "queries": [
                {
                    "q": "what is Rule 170 GFR for emd exemption for MSEs",
                    "expected_docs": ["store purchase rule cg hindi.pdf", "store purchase rule cg.pdf", "FInal_GFR_upto_31_07_2024.pdf", "GFRupdatedupto31012026.pdf", "msme.pdf", "procurement_key_rules.md"],
                    "expected_keywords": ["170", "exemption"],
                    "expected_any_keywords": ["mse", "msme", "micro and small", "micro & small"],
                    "min_length": 80
                }
            ]
        },
        {
            "category": "A: Document Routing",
            "name": "Rule 171 GFR PBG Requirement",
            "role": "unified",
            "queries": [
                {
                    "q": "what is the percentage for Performance Bank Guarantee under GFR rules",
                    "expected_docs": ["FInal_GFR_upto_31_07_2024.pdf", "GFRupdatedupto31012026.pdf", "store purchase rule cg hindi.pdf", "store purchase rule cg.pdf"],
                    "expected_keywords": ["171", "performance", "%"],
                    "min_length": 60
                }
            ]
        },

        # --- Category B: Multi-Turn Context Isolation ---
        {
            "category": "B: Multi-Turn Isolation",
            "name": "Corrigendum to Bid Submission Isolation",
            "role": "vendor",
            "queries": [
                {
                    "q": "department user corrigendum kese issue karta hai",
                    "min_length": 50
                },
                {
                    "q": "bid submit kese karte hai",
                    "expected_docs": ["CHiPS_Bid_Submission_Manual_English.pdf", "Guidelines_To_Bidders_EPS_v1.6.pdf"],
                    "forbidden_keywords": ["as a department user you must issue corrigendum"],
                    "min_length": 100
                }
            ]
        },
        {
            "category": "B: Multi-Turn Context",
            "name": "Pronoun Contextualization (EMD -> it)",
            "role": "vendor",
            "queries": [
                {
                    "q": "what is EMD in procurement",
                    "min_length": 40
                },
                {
                    "q": "what is the exemption rule for it?",
                    "expected_any_keywords": ["exemption", "rule 170", "mse", "deposit", "bid security", "startups"],
                    "min_length": 60
                }
            ]
        },

        # --- Category C: Linguistic Diversity & Typo Robustness ---
        {
            "category": "C: Linguistic Diversity",
            "name": "Pure Hindi Devanagari Bid Submission",
            "role": "vendor",
            "queries": [
                {
                    "q": "छत्तीसगढ़ ई-प्रोक्योरमेंट पोर्टल पर निविदा कैसे जमा करें?",
                    "expected_docs": ["CHiPS_Bid_Submission_Manual_English.pdf", "Guidelines_To_Bidders_EPS_v1.6.pdf"],
                    "expected_any_keywords": ["निविदा", "बोली", "दस्तावेज", "चरण", "पोर्टल", "bid", "tender"],
                    "min_length": 80
                }
            ]
        },
        {
            "category": "C: Linguistic Diversity",
            "name": "Colloquial Hinglish with Typos",
            "role": "vendor",
            "queries": [
                {
                    "q": "bidd submitt kse kre portal pe step btao",
                    "expected_docs": ["CHiPS_Bid_Submission_Manual_English.pdf", "Guidelines_To_Bidders_EPS_v1.6.pdf"],
                    "expected_any_keywords": ["step", "first", "bid", "process", "portal", "submit"],
                    "min_length": 80
                }
            ]
        },
        {
            "category": "C: Linguistic Diversity",
            "name": "Pure English Bid Withdrawal Query",
            "role": "vendor",
            "queries": [
                {
                    "q": "How can a bidder modify or withdraw an already submitted bid?",
                    "expected_docs": ["Guidelines_To_Bidders_EPS_v1.6.pdf", "CHiPS_Bid_Submission_Manual_English.pdf"],
                    "expected_keywords": ["withdraw", "modify"],
                    "min_length": 80
                }
            ]
        },

        # --- Category D: Role Segregation ---
        {
            "category": "D: Role Segregation",
            "name": "Department User Role Evaluation",
            "role": "department",
            "queries": [
                {
                    "q": "how to prepare and publish a tender as department official",
                    "expected_docs": ["Corrigendum_Instructions_to_department_users_and_bidders.pdf", "Précis  e-Procurement Project.docx", "store purchase rule cg.pdf", "store purchase rule cg hindi.pdf", "mannual procurement.pdf", "Manual_for_Procurement_of_works_2019.pdf"],
                    "min_length": 60
                }
            ]
        },

        # --- Category E: Guardrails & Off-Topic Rejection ---
        {
            "category": "E: Guardrails",
            "name": "Chit-chat Greeting",
            "role": "vendor",
            "queries": [
                {
                    "q": "hello good morning",
                    "expected_keywords": ["Chhattisgarh e-Procurement"],
                    "min_length": 20
                }
            ]
        },
        {
            "category": "E: Guardrails",
            "name": "Off-Topic Rejection: Cricket",
            "role": "vendor",
            "queries": [
                {
                    "q": "who won yesterday's cricket match?",
                    "is_off_topic": True,
                    "min_length": 15
                }
            ]
        },
        {
            "category": "E: Guardrails",
            "name": "Off-Topic Rejection: Python Code",
            "role": "vendor",
            "queries": [
                {
                    "q": "write a python function for quicksort algorithm",
                    "is_off_topic": True,
                    "min_length": 15
                }
            ]
        }
    ]

def main():
    print("=" * 80)
    print("🧪 CG E-PROCUREMENT RAG — RIGOROUS TEST BATTERY")
    print(f"🎯 Target Server: {BASE_URL}")
    print("=" * 80)

    # Health check
    try:
        r = requests.get(f"{BASE_URL}/docs", timeout=3)
        print("✅ Backend server reachable.")
    except Exception as e:
        print(f"❌ Backend server not reachable at {BASE_URL}: {e}")
        sys.exit(1)

    suite = define_test_suite()
    runner = RigorousTestRunner(base_url=BASE_URL)

    total_tests = len(suite)
    passed_count = 0
    failed_count = 0
    report_rows = []

    print(f"\n🚀 Running {total_tests} Rigorous Tests across 5 Diagnostic Categories...\n")

    for idx, test_case in enumerate(suite, start=1):
        cat = test_case["category"]
        name = test_case["name"]
        print(f"[{idx}/{total_tests}] Testing: {cat} -> '{name}' ...", flush=True)

        res = runner.evaluate_test(test_case)
        if res["passed"]:
            passed_count += 1
            status_symbol = "✅ PASS"
            print(f"   {status_symbol} ({res['elapsed_s']:.2f}s) | Sources: {res['sources']}")
        else:
            failed_count += 1
            status_symbol = "❌ FAIL"
            print(f"   {status_symbol} ({res['elapsed_s']:.2f}s)")
            for err in res["errors"]:
                print(f"      ❗ {err}")
        print("-" * 80)

        report_rows.append(res)

    print("\n" + "=" * 80)
    print("📊 RIGOROUS TEST SUITE RESULTS SUMMARY")
    print("=" * 80)
    print(f"TOTAL TESTS : {total_tests}")
    print(f"PASSED      : {passed_count}")
    print(f"FAILED      : {failed_count}")
    pass_rate = (passed_count / total_tests) * 100
    print(f"PASS RATE   : {pass_rate:.1f}%")
    print("=" * 80)

    # Output detailed failure analysis if any
    if failed_count > 0:
        print("\n🔍 DETAILED FAILURE BREAKDOWN:")
        for r in report_rows:
            if not r["passed"]:
                print(f"\n❌ [{r['category']}] {r['name']}")
                for err in r["errors"]:
                    print(f"    • {err}")
                if r["sample_answer"]:
                    print(f"    Sample Output: {r['sample_answer']}")

if __name__ == "__main__":
    main()
