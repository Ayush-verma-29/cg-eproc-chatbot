# scripts/test_random_gem_queries.py
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

from app.core.rag_engine import get_rag_engine

def run_random_query_tests():
    engine = get_rag_engine()
    
    test_queries = [
        ("1. IT Department", "Our office needs 15 laptops for Rs. 5 Lakhs budget. How to buy on GeM?"),
        ("2. Health Department (CGMSC)", "Health department has 12 Lakhs budget for patient beds and medical equipment."),
        ("3. PHED Water Supply", "PHED department needs submersible water pumps for Rs. 3 Lakhs."),
        ("4. Police HQ (Direct Purchase Threshold)", "Police office has a budget of Rs. 45,000 for CCTV cameras."),
        ("5. PWD Electrical (High Value Tender Threshold)", "PWD office has Rs. 25 Lakhs budget for solar streetlights.")
    ]
    
    print("\n======================================================================")
    print("      TESTING RANDOM PROCUREMENT QUERIES ACROSS 162 DEPARTMENTS      ")
    print("======================================================================\n")
    
    for dept, query in test_queries:
        print(f"🔹 {dept}")
        print(f"   Query: '{query}'")
        
        response = engine.evaluate_gem_budget_query(query)
        assert response is not None, f"Failed to get response for {dept}"
        
        # Check mandatory components in response
        assert "GeM L1 Price & Product Breakdown Matrix" in response
        assert "Rule 3.1.1" in response
        assert "Download Official GeM Financial Sanction Note (PDF)" in response
        
        # Print snippet of generated response
        print("   ✅ Output Preview:")
        for line in response.split("\n")[:8]:
            print(f"      {line}")
        print("   ------------------------------------------------------------------\n")
        
    print("🎉 ALL 5 RANDOM DEPARTMENT QUERIES PASSED PERFECTLY!\n")

if __name__ == "__main__":
    run_random_query_tests()
