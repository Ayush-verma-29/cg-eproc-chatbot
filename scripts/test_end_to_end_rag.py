import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, 'backend')
from app.core.rag_engine import RAGEngine

engine = RAGEngine()

print("=" * 70)
print("TEST 1: 'i want to buy tractor'")
print("=" * 70)
ans1 = engine.evaluate_gem_budget_query("i want to buy tractor")
print(ans1)

print("\n" + "=" * 70)
print("TEST 2: 'i want to buy 2 tractors for 10 Lakhs budget'")
print("=" * 70)
ans2 = engine.evaluate_gem_budget_query("i want to buy 2 tractors for 10 Lakhs budget")
print(ans2)

print("\n" + "=" * 70)
print("TEST 3: 'i want to buy laptop'")
print("=" * 70)
ans3 = engine.evaluate_gem_budget_query("i want to buy laptop")
print(ans3)
