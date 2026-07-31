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
    STOPWORDS, _GREETING_PATTERNS, _DOMAIN_KEYWORDS
)

class RAGRetrieval:
    def __init__(self, vector_store_manager, known_sources: List[str]):
        self.vector_store_manager = vector_store_manager
        self.known_sources = known_sources
        self._last_query_budget_rupees = None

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
        if "tender" in q_lower or "limit" in q_lower or "threshold" in q_lower or "rule 4" in q_lower or "4.3" in q_lower or "bhandar" in q_lower or "store purchase" in q_lower:
            queries.append("Rule 4.3.2 Limited Tender Rule 4.3.3 Open Tender Chhattisgarh Store Purchase Rules")
            queries.append("Rule 4.3.2 50000 300000 3 lakh Limited Tender Rule 4.3.3 above 3 lakh Open Tender")
        if "emd" in query_topics or "earnest money" in q_lower:
            queries.append("EMD Earnest Money Deposit rate exemption Rule 170 CG Store Purchase Rules")
        return list(dict.fromkeys(queries))

    def infer_preferred_source(self, query: str) -> Optional[str]:
        if not self.known_sources:
            return None
        q_lower = query.lower()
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
        topic_boosts: Optional[Dict] = None,
        query_lang: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> float:
        score = 0.0
        doc_lower = doc_text.lower()
        meta = metadata or {}

        all_query = (query_lower + " " + (original_query or "")).lower()
        if "emd" in all_query or "earnest" in all_query or "bid security" in all_query:
            if "store purchase rule cg" in source.lower() or "chhattisgarh" in doc_lower or "bhandar" in doc_lower:
                if any(kw in doc_lower for kw in ["earnest money", "emd", "bid security", "security deposit", "बयाना"]):
                    score += 65.0
            elif "gfr" in source.lower() or "general financial rules" in source.lower():
                if "rule 170" in doc_lower or "rule 171" in doc_lower:
                    score += 55.0

        if "limited tender" in all_query or "4.3.2" in all_query:
            if "4.3.2" in doc_lower or ("limited" in doc_lower and "tender" in doc_lower):
                score += 50.0

        if "open tender" in all_query or "4.3.3" in all_query:
            if "4.3.3" in doc_lower or ("open" in doc_lower and "tender" in doc_lower):
                score += 50.0

        q_rules = self.extract_query_rule_numbers(all_query)
        if q_rules:
            c_rules = self.extract_rule_numbers(doc_text)
            for qr in q_rules:
                if any(qr == cr or cr.startswith(qr + ".") or qr.startswith(cr + ".") for cr in c_rules):
                    score += 45.0

        if topic_boosts:
            for top, bst in topic_boosts.items():
                if top in TOPIC_KEYWORDS:
                    kw_list = TOPIC_KEYWORDS[top]
                    if any(k in doc_lower for k in kw_list):
                        score += (bst * 0.8)

        # Baseline word match boost
        q_tokens = [t for t in re.findall(r'\w+', query_lower) if len(t) > 2 and t not in STOPWORDS]
        matched_tokens = sum(1 for t in q_tokens if t in doc_lower)
        if q_tokens:
            score += (matched_tokens / len(q_tokens)) * 20.0

        return score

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
        has_budget_intent = any(kw in q_lower for kw in [
            "procure", "purchase", "buy", "buying", "budget", "costing", "lakh", "crore", "rupees", "₹", "rs"
        ])
        if not has_budget_intent:
            return None
        cats = gem_catalog_db.detect_categories(query)
        budget = self.parse_budget_from_query(query)
        if not cats and budget is None:
            return None
        lines = []
        lines.append("### 📊 GeM Procurement & Delegation of Financial Powers (DFP) Feasibility Analysis (GeM L1 Price & Product Breakdown Matrix)\n")
        if budget is not None:
            lines.append(f"**Query Estimated Budget:** ₹{budget:,.2f}\n")
            delegation = gem_catalog_db.get_dfp_approval_authority(budget)
            lines.append("#### 🏛️ Delegation of Financial Powers (DFP) Sanction Authority:")
            lines.append(f"- **Required Sanction Level:** {delegation.get('authority', 'N/A')}")
            lines.append(f"- **Max Monetary Delegation:** {delegation.get('description', 'N/A')}")
            lines.append(f"- **Applicable Procedure:** {delegation.get('process_required', 'N/A')}\n")
        if cats:
            lines.append("#### 📦 Recommended GeM Catalog Categories & Procurement Parameters:")
            for cat in cats[:5]:
                cat_info = gem_catalog_db.check_catalog_availability(cat)
                if cat_info:
                    lines.append(f"- **Category Name:** `{cat.title()}`")
                    lines.append(f"  - **L1 Direct Purchase Limit:** Up to ₹25,000")
                    lines.append(f"  - **L1 Comparison / RA Threshold:** ₹25,000 to ₹5,00,000")
                    lines.append(f"  - **Mandatory Custom Bid Threshold:** Above ₹5,00,000\n")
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

        lines.append("\n*Note: Procurement on GeM is mandatory under GFR Rule 149 and Rule 3.1.1 of CG Store Purchase Rules. Sanction approvals must be obtained prior to issuing purchase orders.*")
        return "\n".join(lines)

    def expand_chunks_context(self, chunks: List[Dict], limit: int = 30) -> List[Dict]:
        return chunks[:limit]

    def get_matching_corrections_as_chunks(self, query_lower: str, original_query: Optional[str] = None) -> List[Dict]:
        results = []
        try:
            from app.services.admin_config_service import admin_config_service
            config = admin_config_service.get_config()
            corrections = config.get("hallucination_corrections", [])
            q_clean = query_lower.strip()
            q_eng = (original_query or query_lower).strip().lower()
            for corr in corrections:
                c_q = corr.get("query", "").strip().lower()
                c_a = corr.get("answer", "").strip()
                if not c_q or not c_a:
                    continue
                score = self.token_similarity(q_eng, c_q)
                if score >= 0.35 or any(k in q_clean for k in c_q.split() if len(k) > 3):
                    results.append({
                        "content": f"[VERIFIED STORE PURCHASE RULE CORRECTION]\nQuestion: {c_q}\nVerified Rule: {c_a}",
                        "source": "admin_config_hallucination_corrections",
                        "metadata": {"source": "admin_config_hallucination_corrections", "score": 95.0},
                        "score": 95.0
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
        all_results = []
        all_results.extend(self.get_matching_corrections_as_chunks(query_lower, original_query))

        query_topics = self.infer_query_topics(query_lower)
        search_queries = self.build_search_queries(query, query_topics)

        # Retrieve vector documents using VectorStoreManager
        stores_to_search = []
        if role in ["vendor", "unified"]:
            stores_to_search.append(("vendor", self.vector_store_manager.get_vendor_store()))
        if role in ["government_officer", "unified"]:
            stores_to_search.append(("govt", self.vector_store_manager.get_govt_store()))

        for store_name, store in stores_to_search:
            for sq in search_queries:
                try:
                    docs = store.similarity_search_with_score(sq, k=k)
                    for doc, vector_score in docs:
                        c_text = doc.page_content
                        meta = doc.metadata or {}
                        src = meta.get("source", "Unknown")
                        custom_score = self.score_chunk(
                            c_text, query_lower, src,
                            original_query=original_query,
                            topic_boosts=TOPIC_BOOSTS,
                            query_lang=query_lang,
                            metadata=meta
                        )
                        combined_score = (vector_score * 0.4) + custom_score
                        all_results.append({
                            "content": c_text,
                            "source": src,
                            "metadata": meta,
                            "score": combined_score
                        })
                except Exception as e:
                    print(f"Error querying vector store ({store_name}): {e}")

        # Filter by rules if explicit rule requested
        filtered_results = self.filter_chunks_by_rules(all_results, query_lower, original_query)
        filtered_results.sort(key=lambda x: x.get("score", 0.0), reverse=True)

        top_k = filtered_results[:k]
        return self.expand_chunks_context(top_k, limit=k * 3)
