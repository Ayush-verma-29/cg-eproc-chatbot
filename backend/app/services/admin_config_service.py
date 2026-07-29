import os
import json
from pathlib import Path
from typing import Dict, Any

class AdminConfigService:
    def __init__(self):
        self.config_dir = Path("c:/cg-eproc-chatbot/backend/data")
        self.config_path = self.config_dir / "admin_config.json"
        self._ensure_config_exists()

    def _ensure_config_exists(self):
        if not self.config_path.exists():
            self.config_dir.mkdir(parents=True, exist_ok=True)
            default_config = self.get_default_config()
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(default_config, f, indent=2, ensure_ascii=False)

    def get_default_config(self) -> Dict[str, Any]:
        return {
            "deactivated_documents": [],
            "blacklist_rules": [],
            "engine_params": {
                "k": 8,
                "max_context_chars": 6000,
                "temperature": 0.0
            },
            "topic_boosts": {
                "emd": 25,
                "gfr": 20,
                "gem": 15,
                "cvc": 15,
                "registration": 12,
                "dsc": 10,
                "bid_submission": 18,
                "short_tender": 10,
                "service_procurement": 12,
                "msme": 15,
                "faq": 8
            },
            "qa_overrides": [],
            "hallucination_corrections": [{"query": "What is the mandatory online platform for purchasing goods in Chhattisgarh, and what should a department do if it wishes to buy items outside this platform?", "answer": "1. Mandatory Platform:\nThe Government e-Marketplace (GeM) portal is the mandatory platform. As per Rule 3.1.1 of the Chhattisgarh Store Purchase Rules, all government departments must procure goods, items, and services whose rates and specifications are available on GeM through the GeM website.\n\n2. Purchasing Outside GeM:\nIf a department wishes to procure items outside GeM, they must do so through the tender system under Rule 4 of the Chhattisgarh Store Purchase Rules, but only after obtaining written consent from the Finance Department through the concerned administrative department."}, {"query": "If a government department in Chhattisgarh needs to procure an item available on the GeM portal but wants to purchase it through a different method, what approval is required before proceeding?", "answer": "As per Rule 3.1.1 of the Chhattisgarh Store Purchase Rules, written consent from the Finance Department (obtained through the concerned administrative department) is required before a department can procure GeM-available items through a different method."}, {"query": "What is the maximum value limit for purchasing a proprietary article in Chhattisgarh through a single tender without inviting competition?", "answer": "As per Rule 4.3.1(a) of the Chhattisgarh Store Purchase Rules, the maximum limit for purchasing a proprietary article through a single tender without inviting competition is ₹50,000 (fifty thousand rupees) per year."}, {"query": "If the value of a proprietary item exceeds the prescribed single tender limit, what additional steps must the procuring department follow?", "answer": "As per Rule 4.3.1(b) of the Chhattisgarh Store Purchase Rules, when the value exceeds ₹50,000, the department must follow these steps:\n1. Obtain a Proprietary Article Certificate (PAC) from the administrative department in the prescribed format (Parishisht-4).\n2. Publish a brief notice in newspapers and a detailed notice on the department website inviting objections.\n3. Provide a minimum of 30 days for other parties to raise objections.\n4. If objections are received, resolve them properly.\n5. Obtain rate justification from the proposed supplier.\n6. The Purchase Committee will review the rates and make recommendations.\n7. Obtain Competent authority approval before proceeding with the procurement."}, {"query": "For procurement in Chhattisgarh, within what monetary range is the \"Limited Tender\" method applicable?", "answer": "As per Rule 4.3.2 of the Chhattisgarh Store Purchase Rules, the Limited Tender method is applicable for procurements where the estimated annual purchase amount is between ₹50,001 and ₹3,00,000 (fifty thousand one to three lakh rupees)."}, {"query": "Can the Limited Tender method be used for procurements exceeding ₹3,00,000? If yes, under what exceptional circumstances?", "answer": "Under the Chhattisgarh Store Purchase Rules, the Limited Tender method is generally restricted to procurements up to ₹3,00,000. The rules do not explicitly specify exceptional circumstances for using Limited Tenders above ₹3,00,000. For procurements exceeding ₹3,00,000, the Open Tender method must be used as per Rule 4.3.3. (Note: Rule 4.14 allows for repeat purchase orders up to 25% of the original order quantity under certain conditions)."}, {"query": "What is the minimum estimated value of procurement that requires an open, advertised tender in Chhattisgarh?", "answer": "As per Rule 4.3.3 of the Chhattisgarh Store Purchase Rules, the minimum estimated value of procurement that requires an open, advertised tender is ₹3,00,001 (three lakh one rupees) and above."}, {"query": "For an open tender valued between ₹3,00,001 and ₹5,00,000, what newspaper publicity is required?", "answer": "As per Rule 4.3.3(1) of the Chhattisgarh Store Purchase Rules, for open tenders valued between ₹3,00,001 and ₹5,00,000, publicity must be done in one widely circulated local newspaper (स्थानीय स्तर के बहुप्रचारित एक समाचार पत्र में) at the local level."}, {"query": "What percentage of the estimated purchase value must a bidder submit as EMD in Chhattisgarh?", "answer": "As per Rule 4.7(अ) of the Chhattisgarh Store Purchase Rules, the Earnest Money Deposit (EMD) must be 1% (one percent) of the estimated purchase value."}, {"query": "Under what conditions can a bidder be exempted from submitting Earnest Money Deposit (EMD) in Chhattisgarh?", "answer": "As per Rule 4.7(ब) of the Chhattisgarh Store Purchase Rules, a bidder can be exempted from submitting EMD under the following conditions:\n1. Local Small Scale Industries (SSIs) registered with the Industries Department of Chhattisgarh for the items they are registered to manufacture.\n2. Central Government or State Government undertakings (PSUs) or cooperative institutions registered under the Cooperative Societies Act, for the goods they are registered to manufacture or sell.\n3. Any other specific category of institutions exempted by the State Government under separate orders."}, {"query": "Under the Chhattisgarh Store Purchase Rules, for what value range must a procurement be advertised in at least two state-level widely circulated newspapers?", "answer": "As per Rule 4.3.3(2) of the Chhattisgarh Store Purchase Rules, for procurements valued between ₹5,00,001 and ₹10,00,000, tender notifications must be advertised in at least two state-level widely circulated newspapers."}, {"query": "What are the rules for purchase above 5 lakhs?", "answer": "Under the Chhattisgarh Store Purchase Rules 2002 [Govt Rules], procurement above ₹5 Lakhs must follow these rules:\\n\\n1. Mandatory Open Tender Method:\\n- For any procurement exceeding ₹3,00,000, the Open Tender Method (खुली निविदा पद्धति) must be adopted. [Rule 4.3.3]\\n\\n2. Newspaper Publicity Requirements:\\n- Value between ₹5,00,001 and ₹10,00,000: Must be advertised in two widely circulated state-level newspapers (प्रदेश स्तरीय बहुप्रचारित दो समाचार पत्रों में). [Rule 4.3.3(2), Page 8]\\n- Value between ₹10,00,001 and ₹20,00,000: Must be advertised in two state-level widely circulated newspapers and one national-level newspaper. [Rule 4.3.3(3), Page 8]\\n- Value exceeding ₹20,00,000: Must be advertised in two state-level widely circulated newspapers and two national-level newspapers. [Rule 4.3.3(4), Page 8]\\n\\n3. E-Procurement:\\n- The process of inviting tenders under the open tender system can be conducted through the internet (e-procurement portal). [Rule 4.3.3]\\n\\n4. GeM Portal Bidding & Timeline Rules:\\n- If procurement is done via the Government e-Marketplace (GeM) portal:\\n  - A Provisional Receipt Certificate (PRC) must be issued to the seller within 48 hours of goods receipt.\\n  - A Consignee Receipt Acceptance Certificate (CRAC) must be issued within 10 days from the issuance of the PRC.\\n  - Payment must be processed by the buyer within 10 days from the issuance of the CRAC. [Rule 4.3.3(c), Page 8]"}],
            "abbreviation_words": ["EMD", "DSC", "CPPP", "GFR", "GeM", "CRN", "Rule", "Section", "Clause", "Portal", "PAN", "GST", "IFSC", "PWD", "L1"],
            "translation_enabled": True,
            "vendor_prompt": """You are an AI assistant for the Chhattisgarh e-Procurement Portal, helping VENDORS.
**Instructions:**
- Answer the vendor's question completely and accurately based ONLY on the provided context (such as the CHiPS Bid Submission Manual, Vendor Registration Manual, and portal guides).
- Provide clear, step-by-step instructions for portal navigation, registration, bid submission, EMD payment, and technical requirements whenever asked.
- Cite Rule/Clause numbers ONLY if they are explicitly stated in the context text. Do NOT invent rule numbers.
- Do NOT include introductory greetings or meta-commentary. Start directly with the answer content.
{formatting_instructions}
{gfr_rule_mapping_instructions}
{abbreviation_instructions}

Context:
{context}

Question: {english_query}

Answer:""",
            "officer_prompt": """You are an AI assistant for the Chhattisgarh e-Procurement Portal, helping GOVERNMENT OFFICERS.
**Instructions:**
- Answer the government officer's question completely and accurately based ONLY on the provided context (such as Chhattisgarh Store Purchase Rules, GFR 2017, and CVC guidelines).
- Always prioritize Chhattisgarh Store Purchase Rules over Central GFR rules for state-level procurement.
- Cite Rule/Clause/Chapter numbers ONLY if they are explicitly stated in the context text. Do NOT invent rule numbers.
- Do NOT include introductory greetings or meta-commentary. Start directly with the answer content.
{formatting_instructions}
{gfr_rule_mapping_instructions}
{abbreviation_instructions}

Context:
{context}

Question: {english_query}

Answer:""",
            "unified_prompt": """You are an AI assistant for the Chhattisgarh e-Procurement Portal.
**Instructions:**
- Answer the user's question completely and accurately based ONLY on the provided context. If a fact or rule is not in the context, state that it is not specified in the available documents.
- Always prioritize Chhattisgarh Store Purchase Rules [Govt Rules] over Central GFR rules for Chhattisgarh state procurement questions.
- Cite Rule/Clause/Chapter numbers ONLY if they are explicitly stated in the context text. Do NOT invent or infer rule numbers.
- Do NOT include introductory greetings or meta-commentary. Start directly with the answer content.
- Keep your answer clear, well-structured, and formatted with bullet points or numbered steps where appropriate.
{formatting_instructions}
{gfr_rule_mapping_instructions}
{abbreviation_instructions}

Context:
{context}

Question: {english_query}

Answer:"""
        }

    def get_config(self) -> Dict[str, Any]:
        try:
            if self.config_path.exists():
                with open(self.config_path, "r", encoding="utf-8", errors="replace") as f:
                    return json.load(f)
            return self.get_default_config()
        except Exception:
            return self.get_default_config()

    def update_config(self, new_config: Dict[str, Any]) -> bool:
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(new_config, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False

admin_config_service = AdminConfigService()
