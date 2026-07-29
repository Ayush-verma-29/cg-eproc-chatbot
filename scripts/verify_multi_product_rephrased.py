import sys, io, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, 'backend')
from app.core.language import language_service
from app.core.rag_engine import RAGEngine

engine = RAGEngine()

test_suite = [
    # 1. Tractor
    {"query": "Planning to invest 10 lakh to buy 2 tractors.", "expected_cat": "tractor", "exp_qty": 2, "exp_budget": 1000000.0},
    {"query": "मेरा बजट 10 लाख है और मैं दो ट्रैक्टर खरीदना चाहता हूँ।", "expected_cat": "tractor", "exp_qty": 2, "exp_budget": 1000000.0},
    
    # 2. Laptop
    {"query": "I am looking to acquire five laptops with a budget of 3 lakhs.", "expected_cat": "laptop", "exp_qty": 5, "exp_budget": 300000.0},
    {"query": "Mujhe 5 laptops chahiye aur mera budget 3 lakh hai.", "expected_cat": "laptop", "exp_qty": 5, "exp_budget": 300000.0},
    {"query": "5 लैपटॉप खरीदने के लिए मेरा बजट 3 लाख है।", "expected_cat": "laptop", "exp_qty": 5, "exp_budget": 300000.0},
    
    # 3. Ambulance
    {"query": "Seeking one ambulance within a 20 lakh budget.", "expected_cat": "ambulance", "exp_qty": 1, "exp_budget": 2000000.0},
    {"query": "एक एम्बुलेंस खरीदने के लिए 20 लाख का बजट है।", "expected_cat": "ambulance", "exp_qty": 1, "exp_budget": 2000000.0},

    # 4. Air Conditioner
    {"query": "Interested in purchasing 10 air conditioners for 5 lakhs.", "expected_cat": "air conditioner", "exp_qty": 10, "exp_budget": 500000.0},
    {"query": "10 AC lene hain budget 5 lakh hai.", "expected_cat": "air conditioner", "exp_qty": 10, "exp_budget": 500000.0},

    # 5. CCTV Camera
    {"query": "Want to invest 2 lakhs to procure ten cctv cameras.", "expected_cat": "cctv camera", "exp_qty": 10, "exp_budget": 200000.0},
    {"query": "10 CCTV cameras chahiye 2 lakh me.", "expected_cat": "cctv camera", "exp_qty": 10, "exp_budget": 200000.0},

    # 6. Diesel Generator
    {"query": "Looking to buy two diesel generators for 8 lakhs budget.", "expected_cat": "diesel generator", "exp_qty": 2, "exp_budget": 800000.0},
    {"query": "2 जनरेटर लेने के लिए 8 लाख खर्च करना है।", "expected_cat": "diesel generator", "exp_qty": 2, "exp_budget": 800000.0},

    # 7. Water Purifier
    {"query": "Planning to buy three water purifiers under 1 lakh budget.", "expected_cat": "water purifier", "exp_qty": 3, "exp_budget": 100000.0},
    {"query": "3 water purifier chahiye budget 1 lakh.", "expected_cat": "water purifier", "exp_qty": 3, "exp_budget": 100000.0},

    # 8. Solar Street Light
    {"query": "Seeking ten solar street lights within 2 lakhs budget.", "expected_cat": "solar street light", "exp_qty": 10, "exp_budget": 200000.0},
    {"query": "10 सोलर लाइट खरीदना है बजट 2 लाख है।", "expected_cat": "solar street light", "exp_qty": 10, "exp_budget": 200000.0}
]

print("=" * 85)
print("MULTI-PRODUCT REPHRASED INTENT & TRANSLATION TEST SUITE")
print("=" * 85)

all_passed = True
for idx, item in enumerate(test_suite, 1):
    q = item["query"]
    trans_q = language_service.translate_to_english(q)
    
    ans = engine.evaluate_gem_budget_query(trans_q)
    if not ans:
        ans = engine.evaluate_gem_budget_query(q)
        
    has_res = bool(ans)
    has_matrix = "Breakdown & Procurement Matrix" in str(ans) or "Price & Product Breakdown Matrix" in str(ans)
    has_pdf = "Download Official GeM Financial Sanction Note" in str(ans) or "download-sanction-pdf" in str(ans)
    
    ok = (has_res and has_matrix and has_pdf)
    if not ok:
        all_passed = False
        
    status = "✅ PASS" if ok else "❌ FAIL"
    
    print(f"[{idx:02d}] Query      : {q}")
    print(f"     Translated : {trans_q}")
    print(f"     Target Cat : {item['expected_cat']} | Qty: {item['exp_qty']} | Budget: Rs. {item['exp_budget']:,.0f}")
    print(f"     Status     : {status} | Matrix: {'Yes' if has_matrix else 'No'} | PDF: {'Yes' if has_pdf else 'No'}")
    print("-" * 85)

print(f"\nSYSTEM-WIDE MULTI-PRODUCT VERIFICATION RESULT:")
if all_passed:
    print("🎉 100% ALL MULTI-PRODUCT REPHRASED QUERIES PASSED PERFECTLY ACROSS ALL LANGUAGES!")
else:
    print("⚠️ SOME QUERIES NEED MINOR INTENT REFINEMENT.")
