import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, 'backend')
from app.core.language import language_service
from app.core.rag_engine import RAGEngine

engine = RAGEngine()

variations = [
    # English Variations
    "I am looking to buy two tractors with a budget of 10 lakhs.",
    "My budget is 10 lakhs, and I want to purchase two tractors.",
    "I wish to acquire two tractors, keeping my budget at 10 lakhs.",
    "Looking to buy a pair of tractors for a total of 10 lakhs.",
    "I want to invest 10 lakhs to buy two tractors.",
    "Planning to purchase two tractors within a 10 lakh budget.",
    "Seeking two tractors, and my budget for both is 10 lakhs.",
    "I am interested in buying two tractors without exceeding a 10 lakh budget.",

    # Hindi Devanagari Variations
    "मेरा बजट 10 लाख है और मैं दो ट्रैक्टर खरीदना चाहता हूँ।",
    "मैं 10 लाख की सीमा में दो ट्रैक्टर खरीदना चाहता हूँ।",
    "मैं 10 लाख के बजट में दो ट्रैक्टर लेना चाहता हूँ।",
    "दो ट्रैक्टर खरीदने के लिए मेरा बजट 10 लाख है।",
    "10 लाख खर्च करके मैं दो ट्रैक्टर खरीदना चाहता हूँ।",

    # Hinglish & Casual Variations
    "Mera budget 10 lakh hai aur main 2 tractors kharidna chahta hoon.",
    "Main 10 lakh ke budget mein 2 tractors lena chahta hoon.",
    "Looking to buy 2 tractors within 10 lakh budget.",
    "I want to buy 2 tractors with a budget of 10 lakh.",
    "Planning to invest 10 lakh to buy 2 tractors.",
    "Mujhe 2 tractors chahiye aur mera budget 10 lakh hai.",
    "Seeking 2 tractors under a 10 lakh budget."
]

print("=" * 80)
print("TESTING ALL 20 REPHRASED QUERY VARIATIONS")
print("=" * 80)

for idx, q in enumerate(variations, 1):
    lang = language_service.detect_language(q)
    trans_q = language_service.translate_to_english(q)
    
    ans = engine.evaluate_gem_budget_query(trans_q)
    if not ans:
        ans = engine.evaluate_gem_budget_query(q)
        
    has_tractor = "Tractor" in str(ans) or "tractor" in str(ans)
    has_matrix = "Breakdown & Procurement Matrix" in str(ans) or "Price & Product Breakdown Matrix" in str(ans)
    has_pdf = "Download Official GeM Financial Sanction Note" in str(ans) or "download-sanction-pdf" in str(ans)
    
    status = "✅ PASS" if (has_tractor and ans) else "❌ FAIL"
    
    print(f"[{idx:02d}] Query    : {q}")
    print(f"     Trans (en): {trans_q}")
    print(f"     Lang      : {lang}")
    print(f"     Status    : {status} | Matrix: {'Yes' if has_matrix else 'No'} | PDF Note: {'Yes' if has_pdf else 'No'}")
    if not ans:
        print("     Reason    : Returned None (Procurement intent not caught)")
    print("-" * 80)
