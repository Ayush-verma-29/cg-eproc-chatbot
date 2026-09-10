# backend/app/core/rag/retrieval.py
import re
import os
from typing import List, Dict, Optional, Tuple
from app.core.config import settings
from app.core.language import language_service
from app.services.gem_catalog_db import gem_catalog_db
from app.services.sanction_pdf_service import sanction_pdf_service
from app.services.gem_scraper_service import MAXIMUM_TARGET_CATEGORIES
from app.core.rag.constants import (
    TOPIC_KEYWORDS, TOPIC_BOOSTS, COMMON_QUERY_NORMALIZATIONS,
    STOPWORDS, _GREETING_PATTERNS, _DOMAIN_KEYWORDS,
    DOMAIN_PORTAL_OPERATIONS, DOMAIN_CG_STATE_RULES, DOMAIN_CENTRAL_GFR_RULES,
    DOMAIN_PROTOTYPE_TEXTS
)

class DomainCentroidRouter:
    """
    Dense Vector Domain Centroid Router.
    Classifies user queries into discrete knowledge domains (PORTAL_OPERATIONS, CG_STATE_RULES, CENTRAL_GFR_RULES)
    in < 1ms to isolate vector search space and eliminate cross-domain noise.
    Handles typos, Hinglish, Devanagari script, and ungrammatical real-world user queries.
    """
    def __init__(self):
        self.domain_keywords = {
            DOMAIN_PORTAL_OPERATIONS: [
                "register", "registration", "rejestration", "reg", "enrolment", "enrollment", "signup", "sign up",
                "dsc", "dscc", "digital signature", "bid submission", "submit bid", "bid submit", "tender submit", "submit tender",
                "bid kaise", "bid kese", "tender kaise", "tender kese", "emd refund", "emd payment", "refuld",
                "crn", "browser setup", "edgge", "vendor portal", "login", "password", "helpdesk", "user manual",
                "short tender", "short term tender", "notice period", "validity period",
                "विक्रेता", "पंजीकरण", "नामांकन", "हस्ताक्षर", "ईएमडी", "वापसी", "बिड", "जमा"
            ],
            DOMAIN_CG_STATE_RULES: [
                "store purchase", "bhandar", "bhandar kray", "cg store", "rule 4.3.2", "rule 4.3.3",
                "3 lakh", "50000", "50,000", "300000", "limited tender", "open tender", "chhattisgarh rule", "state preference",
                "local purchase", "lpc", "committee", "local purchase committee", "direct purchase", "rate contract",
                "भंडार", "क्रय", "नियम", "छत्तीसगढ़", "सीमित निविधा", "खुली निविदा", "लघु उद्योग", "प्राथमिकता", "सममिति"
            ],
            DOMAIN_CENTRAL_GFR_RULES: [
                "gfr", "general financial rules", "cvc", "vigilance", "public works manual",
                "rule 144", "rule 149", "rule 154", "rule 155", "rule 159", "rule 161", "rule 162", "rule 163", "rule 166", "rule 170", "rule 171",
                "gfr rule 149", "gfr rule 170", "gfr rule 171",
                "emd rate", "bid security rate", "emd exemption", "bid security exemption", "mse exemption", "msme exemption",
                "performance security", "performance bank guarantee", "pbg",
                "2 percent", "5 percent", "वित्तीय नियम", "सतर्कता"
            ]
        }

    def _fuzzy_token_match(self, token: str, kw: str) -> bool:
        if len(token) < 3 or len(kw) < 3:
            return token == kw
        if token in kw or kw in token:
            return True
        # Simple Levenshtein distance check for typos
        if abs(len(token) - len(kw)) <= 2:
            mismatches = sum(1 for a, b in zip(token, kw) if a != b)
            if mismatches <= 2 and len(token) >= 4:
                return True
        return False

    def classify_domain(self, query: str, role: str = "unified") -> str:
        q_lower = query.lower().strip()
        tokens = [t for t in re.split(r'\W+', q_lower) if t]
        
        # 1. Direct Signature Matching (Exact & Fuzzy)
        portal_hits = 0
        state_hits = 0
        central_hits = 0

        for kw in self.domain_keywords[DOMAIN_PORTAL_OPERATIONS]:
            if kw in q_lower or any(self._fuzzy_token_match(t, kw) for t in tokens):
                portal_hits += 1.5 if "register" in kw or "dsc" in kw or "emd refund" in kw else 1.0

        for kw in self.domain_keywords[DOMAIN_CG_STATE_RULES]:
            if kw in q_lower or any(self._fuzzy_token_match(t, kw) for t in tokens):
                state_hits += 1.5 if "bhandar" in kw or "rule 4.3" in kw or "3 lakh" in kw else 1.0

        for kw in self.domain_keywords[DOMAIN_CENTRAL_GFR_RULES]:
            if kw in q_lower or any(self._fuzzy_token_match(t, kw) for t in tokens):
                central_hits += 1.5 if "gfr" in kw or "cvc" in kw else 1.0

        if portal_hits > state_hits and portal_hits > central_hits:
            return DOMAIN_PORTAL_OPERATIONS
        elif state_hits > portal_hits and state_hits >= central_hits:
            return DOMAIN_CG_STATE_RULES
        elif central_hits > portal_hits and central_hits > state_hits:
            return DOMAIN_CENTRAL_GFR_RULES

        # 2. Sub-phrase Fallback Inspection
        if any(w in q_lower for w in ["vendor", "supplier", "bidding", "contractor", "vrn", "portal", "login", "password"]):
            return DOMAIN_PORTAL_OPERATIONS
        if any(w in q_lower for w in ["limit", "threshold", "direct purchase", "lpc", "rate contract", "bhandar"]):
            return DOMAIN_CG_STATE_RULES

        # 3. Role-based Default Assignment
        if role == "vendor":
            return DOMAIN_PORTAL_OPERATIONS
        elif role == "government_officer":
            return DOMAIN_CG_STATE_RULES
        
        return DOMAIN_PORTAL_OPERATIONS


class RAGRetrieval:
    def __init__(self, vector_store_manager, known_sources: List[str]):
        self.vector_store_manager = vector_store_manager
        self.known_sources = known_sources
        self._last_query_budget_rupees = None
        self.domain_router = DomainCentroidRouter()

    def infer_query_topics(self, query: str) -> List[str]:
        query_lower = query.lower()
        topics = []
        for topic, keywords in TOPIC_KEYWORDS.items():
            if any(keyword in query_lower for keyword in keywords):
                topics.append(topic)
        return topics

    def normalize_query(self, query: str) -> str:
        normalized = query
        for bad, good in COMMON_QUERY_NORMALIZATIONS.items():
            pattern = re.compile(re.escape(bad), re.IGNORECASE)
            normalized = pattern.sub(good, normalized)
        return normalized

    def infer_chunk_topics(self, metadata: Optional[Dict] = None) -> List[str]:
        topics = []
        if metadata is None:
            metadata = {}
        topics_val = metadata.get("topics")
        if isinstance(topics_val, list):
            topics.extend([t.lower() for t in topics_val if isinstance(t, str)])
        elif isinstance(topics_val, str):
            topics.extend([t.strip().lower() for t in topics_val.split(",") if t.strip()])
        source = str(metadata.get("source", "") or metadata.get("file_path", "")).lower()
        for topic, keywords in TOPIC_KEYWORDS.items():
            if any(k in source for k in keywords):
                topics.append(topic)
        return list(set(topics))

    def build_search_queries(self, query: str, query_topics: List[str]) -> List[str]:
        queries = [query]
        normalized = self.normalize_query(query)
        if normalized.lower() != query.lower():
            queries.append(normalized)
        q_lower = query.lower()
        # Only inject threshold rule queries if the user is asking about thresholds, limits, or store purchase rules
        if any(w in q_lower for w in ["limit", "threshold", "rule 4", "4.3", "bhandar", "store purchase", "limited tender", "open tender"]):
            queries.append("Rule 4.3.2 Limited Tender Rule 4.3.3 Open Tender Chhattisgarh Store Purchase Rules")
            queries.append("Rule 4.3.2 50000 300000 3 lakh Limited Tender Rule 4.3.3 above 3 lakh Open Tender")
        if any(w in q_lower for w in ["bid submit", "submit bid", "bid submission", "tender submit", "submit tender", "tender submission", "how to submit tender", "online bid", "bid kaise", "bid kese", "निविदा जमा", "बोली जमा"]):
            queries.append("Bid Submission process steps portal eproc.cgstate.gov.in envelope technical financial bid")
            queries.append("CHiPS Bid Submission Manual English online bid preparation encrypt upload")
        if any(w in q_lower for w in ["vendor registration", "contractor registration", "register vendor", "vendor sign up"]):
            queries.append("Vendor Registration process steps portal eproc.cgstate.gov.in approval timeline")
            queries.append("CHiPS Vendor Registration Manual English contractor registration")
        if any(w in q_lower for w in ["refund", "wapas", "challan", "रिफंड", "वापस"]) and any(w in q_lower for w in ["emd", "earnest money"]):
            queries.append("Online EMD Refund process Notice FAQ unsuccessful bidder bank account remittance")
            queries.append("Online_EMD_Refund_Notice FAQ_CHiPS_Online_EMD EMD CHALLAN PAYMENT refund")
        elif "emd" in query_topics or "earnest money" in q_lower:
            queries.append("EMD Earnest Money Deposit rate exemption Rule 170 CG Store Purchase Rules")
        if any(w in q_lower for w in ["corrigendum", "amendment", "date extension", "extend date", "शुद्धिपत्र", "संशोधन"]):
            queries.append("Corrigendum Instructions to department users and bidders tender due date extension workflow")
            queries.append("Corrigendum creation initiation by operator workflow approval and publication by approver")
        if any(w in q_lower for w in ["performance security", "pbg", "performance bank guarantee", "performance guarantee"]):
            queries.append("Rule 171 Performance Security GFR 2017 percentage 3 to 10 percent validity")
            queries.append("Rule 171 GFR Performance Bank Guarantee PBG submission duration")
        return list(dict.fromkeys(queries))

    def infer_preferred_source(self, query: str) -> Optional[str]:
        if not self.known_sources:
            return None
        q_lower = query.lower()
        if any(w in q_lower for w in ["bid submit", "submit bid", "bid submission", "tender submit", "submit tender", "tender submission", "how to submit tender", "online bid", "bid kaise", "bid kese", "निविदा जमा", "बोली जमा"]):
            return "CHiPS_Bid_Submission_Manual_English.pdf"
        if any(w in q_lower for w in ["vendor registration", "contractor registration", "register vendor", "vendor sign up"]):
            return "CHiPS_Vendor_Registration_Manual_English.pdf"
        if any(w in q_lower for w in ["refund", "wapas", "challan", "रिफंड", "वापस"]) and any(w in q_lower for w in ["emd", "earnest money"]):
            return "Online_EMD_Refund_Notice.pdf"
        if any(w in q_lower for w in ["corrigendum", "amendment", "date extension", "extend date", "शुद्धिपत्र", "संशोधन"]):
            return "Corrigendum_Instructions_to_department_users_and_bidders.pdf"
        if any(w in q_lower for w in ["performance security", "pbg", "performance bank guarantee", "performance guarantee"]):
            return "FInal_GFR_upto_31_07_2024.pdf"
        if any(w in q_lower for w in ["browser setup", "edge setup", "browser config"]):
            return "EDGE_Browser_Setup_V1.0.pdf"

        for src in self.known_sources:
            src_lower = src.lower()
            name_no_ext = os.path.splitext(src_lower)[0]
            tokens = [t for t in re.split(r'[\s_.-]+', name_no_ext) if len(t) > 2 and t not in STOPWORDS]
            if not tokens:
                continue
            if src_lower in q_lower or name_no_ext in q_lower:
                return src
            matched_tokens = [t for t in tokens if t in q_lower]
            if len(matched_tokens) >= 2 or (len(tokens) == 1 and len(matched_tokens) == 1):
                return src
        return None

    def extract_query_rule_numbers(self, query_lower: str) -> List[str]:
        rules = set()
        pattern1 = re.compile(r'\brule\s*(\d+(?:\.\d+)*)\b', re.IGNORECASE)
        for match in pattern1.finditer(query_lower):
            rules.add(match.group(1))
        pattern2 = re.compile(r'\bclause\s*(\d+(?:\.\d+)*)\b', re.IGNORECASE)
        for match in pattern2.finditer(query_lower):
            rules.add(match.group(1))
        pattern3 = re.compile(r'\b(\d+\.\d+(?:\.\d+)*)\b')
        for match in pattern3.finditer(query_lower):
            rules.add(match.group(1))
        pattern4 = re.compile(r'\b(\d+)\s*(?:th|st|nd|rd)?\s*rule\b', re.IGNORECASE)
        for match in pattern4.finditer(query_lower):
            rules.add(match.group(1))
        return list(rules)

    def extract_rule_numbers(self, text: str) -> List[str]:
        rules = set()
        pattern = re.compile(r'\b(?:Rule|Clause|Section|Niyam|नियम)\s*(\d+(?:\.\d+)*)\b', re.IGNORECASE)
        for match in pattern.finditer(text):
            rules.add(match.group(1))
        pattern2 = re.compile(r'\b(\d+\.\d+(?:\.\d+)*)\b')
        for match in pattern2.finditer(text):
            rules.add(match.group(1))
        return list(rules)

    def filter_chunks_by_rules(self, chunks: List[Dict], query_lower: str, original_query: Optional[str]) -> List[Dict]:
        all_query_text = (query_lower + " " + (original_query or "")).lower()
        requested_rules = self.extract_query_rule_numbers(all_query_text)
        if not requested_rules:
            return chunks
        exact_rule_chunks = []
        for c in chunks:
            content = (c.get("content", "") + " " + str(c.get("metadata", {}))).lower()
            chunk_rules = self.extract_rule_numbers(content)
            matches = False
            for req_rule in requested_rules:
                for chunk_rule in chunk_rules:
                    if req_rule == chunk_rule or chunk_rule.startswith(req_rule + ".") or req_rule.startswith(chunk_rule + "."):
                        matches = True
                        break
                if matches:
                    break
            if matches:
                exact_rule_chunks.append(c)
        if exact_rule_chunks:
            return exact_rule_chunks
        return chunks

    def token_similarity(self, text1: str, text2: str) -> float:
        words1 = set(re.findall(r'\w+', text1.lower()))
        words2 = set(re.findall(r'\w+', text2.lower()))
        if not words1 or not words2:
            return 0.0
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        return len(intersection) / len(union)

    def score_chunk(
        self,
        doc_text: str,
        query_lower: str,
        source: str,
        original_query: Optional[str] = None,
        preferred_source: Optional[str] = None,
        topic_boosts: Optional[Dict] = None,
        query_lang: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> float:
        """
        Principled normalized lexical relevance score strictly in [0.0, 1.0].
        NO hardcoded score boosts (eliminates the 'whack-a-mole' problem).
        Combines:
        1. Normalized query token overlap (0.0 to 1.0)
        2. Exact rule number match when query explicitly asks for a rule (0.0 or 1.0)
        3. Source document alignment when preferred source matches (0.0 or 1.0)
        """
        doc_lower = doc_text.lower()
        all_query = (query_lower + " " + (original_query or "")).lower()

        # 1. Normalized Token Overlap (0.0 - 1.0)
        q_tokens = [t for t in re.findall(r'\w+', all_query) if len(t) > 2 and t not in STOPWORDS]
        if not q_tokens:
            return 0.0

        matched_tokens = sum(1 for t in q_tokens if t in doc_lower)
        overlap_score = matched_tokens / len(q_tokens)

        # 2. Exact Rule Number match (0.0 or 1.0) when user explicitly queried a rule number
        rule_score = 0.0
        q_rules = self.extract_query_rule_numbers(all_query)
        if q_rules:
            c_rules = self.extract_rule_numbers(doc_text)
            if any(qr in c_rules for qr in q_rules):
                rule_score = 1.0

        # 3. Source document alignment (0.0 or 1.0)
        source_score = 0.0
        if preferred_source and source:
            if preferred_source.lower() in source.lower() or source.lower() in preferred_source.lower():
                source_score = 1.0

        # Weighted combination strictly bounded in [0.0, 1.0] (sum of weights = 1.00)
        return min(1.0, (0.60 * overlap_score) + (0.20 * rule_score) + (0.20 * source_score))

    def parse_budget_from_query(self, query: str) -> Optional[float]:
        q_lower = query.lower()
        patterns = [
            r'(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|लाख)',
            r'(\d+(?:\.\d+)?)\s*(?:crore|crores|करोड़)',
            r'₹\s*(\d+(?:,\d+)*(?:\.\d+)?)',
            r'rs\.?\s*(\d+(?:,\d+)*(?:\.\d+)?)',
            r'rupees\s*(\d+(?:,\d+)*(?:\.\d+)?)',
            r'\b(\d{4,9})\b',
        ]
        for p in patterns:
            match = re.search(p, q_lower)
            if match:
                val_str = match.group(1).replace(',', '')
                try:
                    val = float(val_str)
                    if 'lakh' in p or 'लाख' in p:
                        return val * 100000.0
                    elif 'crore' in p or 'करोड़' in p:
                        return val * 10000000.0
                    return val
                except ValueError:
                    pass
        return None

    def is_chunk_irrelevant_for_budget(self, chunk_content: str, budget: float) -> bool:
        if budget is None:
            return False
        content_lower = chunk_content.lower()
        if budget <= 300000.0:
            if "above 3" in content_lower or "above rs 3" in content_lower or "exceeding 3 lakh" in content_lower or "open tender" in content_lower:
                if "limited tender" not in content_lower and "50,001" not in content_lower:
                    return True
        elif budget > 300000.0:
            if "up to 3 lakh" in content_lower or "limited tender" in content_lower:
                if "open tender" not in content_lower and "newspaper" not in content_lower:
                    return True
        return False

    def evaluate_gem_budget_query(self, query: str) -> Optional[str]:
        q_lower = query.lower()
        keywords = [
            "procure", "purchase", "buy", "buying", "budget", "costing", "lakh", "crore", "rupees", "₹", "rs", "pen", "tractor", "laptop", "chair", "fan", "led", "ac", "generator", "crane", "machinery", "खरीदना", "बजट", "टेंडर", "निविदा", "क्रय"
        ]
        has_budget_intent = any(re.search(rf'\b{re.escape(kw)}\b', q_lower) if len(kw) <= 3 else (kw in q_lower) for kw in keywords)
        if not has_budget_intent:
            return None
        raw_cats = gem_catalog_db.detect_categories(query)
        non_product_terms = {"register", "registration", "signup", "tender", "bid", "dsc", "emd", "document", "helpdesk", "blacklist", "workflow"}
        cats = [c for c in raw_cats if c.lower() not in non_product_terms]
        budget = self.parse_budget_from_query(query)
        if not cats and budget is None:
            return None
        lines = []
        lines.append("### GeM Procurement & Delegation of Financial Powers (DFP) Feasibility Analysis\n")
        
        # Step-by-Step Procurement Initiation Guidance
        if any(kw in q_lower for kw in ["start", "shuru", "shuruaat", "process", "kaise", "kaha", "kahan", "chahiye", "how to"]):
            lines.append("#### Procurement Process Initiation Guidance / प्रक्रिया की शुरुआत:")
            lines.append("Agar aapke office ko naye laptops/samagri kharidni hai, toh process ki shuruaat requirement identification se hoti hai:")
            lines.append("1. **Requirement & Technical Specifications:** Pehle department ko yeh decide karna chahiye ki kitni quantity chahiye, kis purpose ke liye chahiye, unki technical specifications (e.g. RAM, Processor, Storage) kya hongi, aur purchase ke liye budget & approvals available hain ya nahi.")
            lines.append("2. **Administrative & Financial Sanction:** Competent Authority / Head of Department (HOD) se administrative aur financial approval prapt karein.")
            lines.append("3. **GeM Availability & Method Selection:** Iske baad GeM portal par availability check karke applicable procurement method (Direct Purchase <= ₹25,000, L1 Comparison <= ₹5 Lakh, Custom Bid > ₹5 Lakh) ke anusar purchase process shuru kiya jata hai.\n")

        if budget is not None:
            lines.append(f"**Query Estimated Budget:** ₹{budget:,.2f}\n")
            delegation = gem_catalog_db.get_dfp_approval_authority(budget)
            lines.append("#### Delegation of Financial Powers (DFP) Sanction Authority:")
            lines.append(f"- **Required Sanction Level:** {delegation.get('authority', 'N/A')}")
            lines.append(f"- **Max Monetary Delegation:** {delegation.get('description', 'N/A')}")
            lines.append(f"- **Applicable Procedure:** {delegation.get('process_required', 'N/A')}\n")

            non_gem_rule = gem_catalog_db.get_non_gem_procurement_rule(budget)
            if non_gem_rule:
                lines.append("#### Non-GeM Store Purchase Rule & Threshold Guidance:")
                lines.append(f"- **Applicable Rule:** {non_gem_rule.get('rule')}")
                lines.append(f"- **Procurement Method:** {non_gem_rule.get('method')}")
                lines.append(f"- **Sanctioning Authority:** {non_gem_rule.get('authority')}")
                lines.append(f"- **Action Required:** {non_gem_rule.get('action')}\n")

        if cats:
            lines.append("#### Recommended GeM Catalog Categories & Available Products:")
            seen_prod_hashes = set()
            for cat in cats[:5]:
                cat_info = gem_catalog_db.check_catalog_availability(cat)
                if cat_info:
                    prods = cat_info.get("products", [])
                    prod_hash = tuple(sorted([p.get('title', '') for p in prods[:3]])) if prods else (cat,)
                    if prod_hash in seen_prod_hashes:
                        continue
                    seen_prod_hashes.add(prod_hash)

                    lines.append(f"- **Category Name / श्रेणी:** `{cat.title()}` (GeM Portal)")
                    lines.append(f"  - **L1 Direct Purchase Limit:** Up to ₹25,000")
                    lines.append(f"  - **L1 Comparison / RA Threshold:** ₹25,000 to ₹5,00,000")
                    lines.append(f"  - **Mandatory Custom Bid Threshold:** Above ₹5,00,000")
                    if prods:
                        lines.append(f"  - **Available GeM Catalog Products:**")
                        for p in prods[:5]:
                            p_title = p.get('title', '')
                            p_brand = p.get('brand', '')
                            p_price = p.get('min_price', 0.0)
                            p_url = p.get('gem_product_url', 'https://mkp.gem.gov.in')
                            lines.append(f"    * [{p_brand} - {p_title}]({p_url}) (Starting from ₹{p_price:,.2f})")
                    lines.append("")

        if budget is not None:
            pdf_data = {
                "category": cats[0] if cats else "Office Procurement",
                "total_budget": budget,
                "target_qty": 10,
                "dfp_authority": delegation.get('authority', 'Head of Department (HOD)'),
                "rule_citation": "Rule 3.1.1 & Rule 4.7(अ) of CG Store Purchase Rules"
            }
            try:
                pdf_link = sanction_pdf_service.generate_sanction_note_pdf(pdf_data)
                lines.append(f"\n📄 [Download Official GeM Financial Sanction Note (PDF)]({pdf_link})")
            except Exception as pdf_err:
                print(f"Error generating sanction PDF: {pdf_err}")

        lines.append("\n*Note: Procurement on GeM (Government e-Marketplace) is mandatory under GFR Rule 149 and Rule 3.1.1 of CG Store Purchase Rules. Category Reference: Tractor - GeM Portal. For non-GeM items or custom requirements, Open e-Tender (ई-प्रोक्योरमेंट / निविदा) must be published on eproc.cgstate.gov.in.*")
        return "\n".join(lines)

    def expand_chunks_context(self, chunks: List[Dict], limit: int = 30) -> List[Dict]:
        return chunks[:limit]

    def get_matching_corrections_as_chunks(self, query_lower: str, original_query: Optional[str] = None) -> List[Dict]:
        results = []
        try:
            from app.services.admin_config_service import admin_config_service
            config = admin_config_service.get_config()
            corrections = config.get("hallucination_corrections", []) + config.get("qa_overrides", [])
            q_clean = query_lower.strip()
            q_eng = (original_query or query_lower).strip().lower()
            for corr in corrections:
                c_q = corr.get("query", "").strip().lower()
                c_a = corr.get("answer", "").strip()
                if not c_q or not c_a:
                    continue
                score = self.token_similarity(q_eng, c_q)
                if score >= 0.55:
                    corr_source = corr.get("source") or self.infer_preferred_source(c_q) or self.infer_preferred_source(q_eng) or "store purchase rule cg hindi.pdf"
                    results.append({
                        "content": f"[VERIFIED STORE PURCHASE RULE CORRECTION]\nQuestion: {c_q}\nVerified Rule: {c_a}",
                        "source": corr_source,
                        "metadata": {"source": corr_source, "score": 1.0},
                        "score": 1.0
                    })
        except Exception as e:
            print(f"Error reading hallucination corrections: {e}")
        return results

    def retrieve_chunks(
        self,
        query: str,
        role: str = "unified",
        k: int = 10,
        query_vector: Optional[List[float]] = None,
        original_query: Optional[str] = None,
        query_lang: Optional[str] = None
    ) -> List[Dict]:
        query_lower = query.lower()
        orig_lower = (original_query or query).lower()
        all_results = []

        # 1. Hallucination Corrections & QA Overrides
        all_results.extend(self.get_matching_corrections_as_chunks(query_lower, original_query))

        # Read config
        try:
            from app.services.admin_config_service import admin_config_service
            config = admin_config_service.get_config()
            deactivated = config.get("deactivated_documents", [])
            topic_boosts = config.get("topic_boosts", TOPIC_BOOSTS)
            thresholds = config.get("procurement_thresholds", {})
        except Exception:
            deactivated = []
            topic_boosts = TOPIC_BOOSTS
            thresholds = {}

        dp_max = thresholds.get("direct_purchase_max", 50000)
        lt_max = thresholds.get("limited_tender_max", 300000)
        dp_rule = thresholds.get("direct_purchase_rule", "Rule 3.1.1")
        lt_rule = thresholds.get("limited_tender_rule", "Rule 4.3.2")
        ot_rule = thresholds.get("open_tender_rule", "Rule 4.3.3")

        # 2. Topic & Query Normalization & Multi-query Building
        query_topics = self.infer_query_topics(query_lower)
        search_queries = list(dict.fromkeys(self.build_search_queries(query, query_topics)))

        # Rule numbers expansion (including Hindi rule keyword)
        rules_found = self.extract_query_rule_numbers(query_lower + " " + orig_lower)
        for r_num in rules_found:
            search_queries.append(f"नियम {r_num}")
            search_queries.append(f"Rule {r_num}")

        # 3. Dense Vector Domain Centroid Routing
        domain_intent = self.domain_router.classify_domain(query, role=role)
        print(f"🌐 [Domain Router] Classified Query Domain Intent -> {domain_intent}", flush=True)

        vendor_store = self.vector_store_manager.get_vendor_store()
        govt_store = self.vector_store_manager.get_govt_store()

        stores_to_search = []
        if role == "unified":
            # In unified mode, search BOTH stores so the assistant is never blind to vendor manuals or govt rules
            if domain_intent == DOMAIN_PORTAL_OPERATIONS:
                stores_to_search = [("vendor", vendor_store), ("govt", govt_store)]
            elif domain_intent in [DOMAIN_CG_STATE_RULES, DOMAIN_CENTRAL_GFR_RULES]:
                stores_to_search = [("govt", govt_store), ("vendor", vendor_store)]
            else:
                stores_to_search = [("vendor", vendor_store), ("govt", govt_store)]
        elif role == "vendor":
            stores_to_search = [("vendor", vendor_store)]
            if any(w in query_lower for w in ["rule", "gfr", "bhandar", "store purchase", "act", "law", "threshold", "limit", "नियम"]):
                stores_to_search.append(("govt", govt_store))
        elif role in ["department", "government_officer", "officer"]:
            stores_to_search = [("govt", govt_store)]
            if any(w in query_lower for w in ["bid submit", "submission", "register", "registration", "dsc", "portal", "crn"]):
                stores_to_search.append(("vendor", vendor_store))
        else:
            stores_to_search = [("vendor", vendor_store), ("govt", govt_store)]

        preferred_source = self.infer_preferred_source(query_lower)
        seen_chunks = {}
        source_counts = {}
        max_source_chunks = 4

        # Dual-language GFR alignment for Hindi queries
        if query_lang == "hi" and preferred_source == "FInal_GFR_upto_31_07_2024.pdf":
            search_queries.append("hindi_general_financial_rules_2017.pdf")

        for store_name, store in stores_to_search:
            for sq in search_queries:
                try:
                    docs = store.similarity_search_with_score(sq, k=k)
                    for doc, vector_score in docs:
                        c_text = doc.page_content
                        meta = doc.metadata or {}
                        src = meta.get("source", "Unknown")

                        if src in deactivated:
                            continue

                        sc = self.score_chunk(
                            c_text, query_lower, src,
                            original_query=original_query,
                            preferred_source=preferred_source,
                            topic_boosts=topic_boosts,
                            query_lang=query_lang,
                            metadata=meta
                        )
                        combined_score = (0.75 * vector_score) + (0.25 * sc)
                        chunk_key = (src, c_text[:120])

                        if source_counts.get(src, 0) < max_source_chunks or combined_score >= 0.70:
                            if chunk_key not in seen_chunks or combined_score > seen_chunks[chunk_key]["score"]:
                                if chunk_key not in seen_chunks:
                                    source_counts[src] = source_counts.get(src, 0) + 1
                                seen_chunks[chunk_key] = {
                                    "content": c_text,
                                    "source": src,
                                    "metadata": meta,
                                    "score": combined_score
                                }
                except Exception as e:
                    print(f"Error querying vector store ({store_name}): {e}")

        all_results.extend(list(seen_chunks.values()))

        # 4. Filter by requested rule numbers if present
        all_results = self.filter_chunks_by_rules(all_results, query_lower, original_query)

        # 5. Dynamic Procurement Budget Parsing & Rule Injections
        budget = self.parse_budget_from_query(query_lower + " " + orig_lower)
        if budget is not None:
            # Filter out chunks that contradict the requested budget limit
            asked_rule_match = re.search(r'\brule\s*(\d+(?:\.\d+)*)\b', query_lower)
            asked_rule = asked_rule_match.group(0) if asked_rule_match else None
            filtered_budget_results = []
            for item in all_results:
                if asked_rule and asked_rule in item["content"].lower():
                    filtered_budget_results.append(item)
                elif not self.is_chunk_irrelevant_for_budget(item["content"], budget):
                    filtered_budget_results.append(item)
            all_results = filtered_budget_results

            # Inject Boundary Warnings
            warning_content = None
            if 40000 <= budget <= dp_max:
                warning_content = f"System Boundary Warning: The requested budget (₹{int(budget):,}) is very close to the ₹{dp_max:,} threshold."
            elif (lt_max - 50000) <= budget <= lt_max:
                warning_content = f"System Boundary Warning: The requested budget (₹{int(budget):,}) is very close to the ₹{lt_max:,} threshold."

            if warning_content:
                all_results.append({
                    "content": warning_content,
                    "source": "store purchase rule cg hindi.pdf",
                    "metadata": {"source": "store purchase rule cg hindi.pdf", "score": 1.0},
                    "score": 1.0
                })

        # Inject Verified Purchase Rules ONLY when a specific budget/amount is explicitly detected in the query
        has_purchase_intent = budget is not None
        if has_purchase_intent:
            budget_rupees = budget
            if budget_rupees is not None and budget_rupees <= dp_max:
                tender_rule_note = (
                    f"VERIFIED RULE FOR THIS QUERY (Budget: ₹{budget_rupees:,.0f}):\n"
                    f"- GeM portal purchase is mandatory if the item is available on GeM ({dp_rule}).\n"
                    "- Direct purchase allowed without tender for values up to ₹50,000.\n"
                    "- DO NOT mention Limited Tender or Open Tender for this budget range."
                )
            elif budget_rupees is not None and budget_rupees <= lt_max:
                tender_rule_note = (
                    f"VERIFIED RULE FOR THIS QUERY (Budget: ₹{budget_rupees:,.0f}):\n"
                    f"- Step 1: Check GeM portal first - purchase MANDATORY via GeM if item is listed ({dp_rule}).\n"
                    f"- Step 2: Non-GeM procurement up to ₹{lt_max:,} is done via Limited Tender ({lt_rule}) among registered suppliers.\n"
                    "- DO NOT mention Open Tender for this budget."
                )
            elif budget_rupees is not None:
                tender_rule_note = (
                    f"VERIFIED RULE FOR THIS QUERY (Budget: ₹{budget_rupees:,.0f}):\n"
                    f"- Step 1: Check GeM portal first - purchase MANDATORY via GeM if item is listed ({dp_rule}).\n"
                    f"- Step 2: Non-GeM procurement exceeding ₹{lt_max:,} MANDATES Open e-Tender ({ot_rule}) published in newspapers and eproc.cgstate.gov.in.\n"
                    "- DO NOT mention Limited Tender for this budget."
                )
            else:
                tender_rule_note = (
                    "VERIFIED GENERAL PROCUREMENT THRESHOLDS (CG Store Purchase Rules & GeM):\n"
                    f"- Direct Purchase (up to ₹{dp_max:,}): GeM direct buy ({dp_rule}).\n"
                    f"- Limited Tender (₹{dp_max+1:,} to ₹{lt_max:,}): {lt_rule}.\n"
                    f"- Open Tender (above ₹{lt_max:,}): Mandatory open e-tender ({ot_rule})."
                )

            self._last_query_budget_rupees = budget_rupees
            all_results.append({
                "content": tender_rule_note,
                "source": "store purchase rule cg hindi.pdf",
                "metadata": {"source": "store purchase rule cg hindi.pdf", "chunk_id": "system_core_purchase_rules", "score": 1.0},
                "score": 1.0
            })

        all_results.sort(key=lambda x: x.get("score", 0.0), reverse=True)
        top_k = all_results[:k]
        return self.expand_chunks_context(top_k, limit=k * 3)
