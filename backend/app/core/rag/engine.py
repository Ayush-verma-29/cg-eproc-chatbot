# backend/app/core/rag/engine.py
import re
import os
import time
import queue
import threading
from typing import Optional, Dict, List, Generator, Any
from langchain_community.llms import Ollama
from app.services.vector_store import VectorStoreManager
from app.core.config import settings
from app.core.language import language_service
from app.services.admin_config_service import admin_config_service
from app.core.rag.constants import (
    TOPIC_KEYWORDS, TOPIC_BOOSTS, COMMON_QUERY_NORMALIZATIONS,
    STOPWORDS, _GREETING_PATTERNS, _DOMAIN_KEYWORDS
)
from app.core.rag.llm_client import SarvamLLM
from app.core.rag.fallback import LocalOllamaFallback
from app.core.rag.retrieval import RAGRetrieval
from app.core.rag.prompts import (
    GFR_RULE_MAPPING_INSTRUCTIONS, SARVAM_TABLE_PROMPT_TEMPLATE,
    QUERY_REWRITE_PROMPT_TEMPLATE
)
from app.core.rag.utils import (
    clean_truncate, _clean_no_rule_noise, find_page_number_in_pdf,
    extract_page_numbers, is_vendor_source, get_override_answer,
    is_greeting_or_chitchat, get_greeting_response
)

class RAGEngine:
    """
    Core RAG Engine using Sarvam 105 (sarvam-105b) as primary LLM,
    with local Ollama LLM automatically retained as fallback.
    """
    def __init__(self):
        self.vector_store_manager = VectorStoreManager()
        self.llm = None
        self.local_llm = None
        self.known_sources = []
        self.retrieval = RAGRetrieval(self.vector_store_manager, self.known_sources)
        self.is_initialized = False

    def initialize(self):
        if self.is_initialized:
            return
        
        print("[Init] Initializing RAG Engine (Sarvam 105 Primary + Local Ollama Fallback)...")
        stats = self.vector_store_manager.get_collection_stats()
        print(f"   Vendor docs: {stats.get('vendor_documents', 0)} chunks")
        print(f"   Govt docs: {stats.get('govt_documents', 0)} chunks")

        # Dynamically scan known sources
        self.known_sources = []
        try:
            for store in [self.vector_store_manager.get_govt_store(), self.vector_store_manager.get_vendor_store()]:
                coll = store._collection
                data = coll.get(include=["metadatas"])
                if data and "metadatas" in data:
                    for m in data["metadatas"]:
                        if m and "source" in m:
                            src = m["source"]
                            if src and src not in self.known_sources:
                                self.known_sources.append(src)
            print(f"   Loaded {len(self.known_sources)} unique source filenames dynamically.")
        except Exception as e:
            print(f"Failed to dynamically load known sources: {e}")
            try:
                fallback_sources = []
                for folder in [settings.VENDOR_PDF_DIR, settings.GOVT_PDF_DIR]:
                    if folder.exists():
                        for item in folder.iterdir():
                            if item.is_file() and item.suffix.lower() in ['.pdf', '.docx', '.txt']:
                                fallback_sources.append(item.name)
                self.known_sources = list(set(fallback_sources))
            except Exception:
                self.known_sources = []

        # Initialize local fallback LLM via fallback subpackage
        self.local_llm = LocalOllamaFallback()

        # Primary LLM: Sarvam 105 API with local fallback subpackage
        print(f"   Loading primary LLM (Sarvam API: {settings.SARVAM_MODEL})")
        self.llm = SarvamLLM(
            api_key=settings.SARVAM_API_KEY,
            api_url=settings.SARVAM_API_URL,
            model=settings.SARVAM_MODEL,
            fallback_llm=self.local_llm
        )

        self.retrieval = RAGRetrieval(self.vector_store_manager, self.known_sources)
        self.is_initialized = True
        print("[Init] RAG Engine initialized successfully!\n")

    def _get_retrieval(self) -> RAGRetrieval:
        if not hasattr(self, "retrieval") or self.retrieval is None:
            vsm = getattr(self, "vector_store_manager", VectorStoreManager())
            sources = getattr(self, "known_sources", [])
            self.retrieval = RAGRetrieval(vsm, sources)
        return self.retrieval

    def infer_query_topics(self, query: str) -> List[str]:
        return self._get_retrieval().infer_query_topics(query)

    def normalize_query(self, query: str) -> str:
        return self._get_retrieval().normalize_query(query)

    def infer_chunk_topics(self, metadata: Optional[Dict] = None) -> List[str]:
        return self._get_retrieval().infer_chunk_topics(metadata)

    def build_search_queries(self, query: str, query_topics: List[str]) -> List[str]:
        return self._get_retrieval().build_search_queries(query, query_topics)

    def infer_preferred_source(self, query: str) -> Optional[str]:
        return self._get_retrieval().infer_preferred_source(query)

    def extract_query_rule_numbers(self, query_lower: str) -> List[str]:
        return self._get_retrieval().extract_query_rule_numbers(query_lower)

    def extract_rule_numbers(self, text: str) -> List[str]:
        return self._get_retrieval().extract_rule_numbers(text)

    def filter_chunks_by_rules(self, chunks: List[Dict], query_lower: str, original_query: Optional[str]) -> List[Dict]:
        return self._get_retrieval().filter_chunks_by_rules(chunks, query_lower, original_query)

    def token_similarity(self, text1: str, text2: str) -> float:
        return self._get_retrieval().token_similarity(text1, text2)

    def score_chunk(self, doc_text: str, query_lower: str, source: str, **kwargs) -> float:
        return self._get_retrieval().score_chunk(doc_text, query_lower, source, **kwargs)

    def parse_budget_from_query(self, query: str) -> Optional[float]:
        return self._get_retrieval().parse_budget_from_query(query)

    def is_chunk_irrelevant_for_budget(self, chunk_content: str, budget: float) -> bool:
        return self._get_retrieval().is_chunk_irrelevant_for_budget(chunk_content, budget)

    def evaluate_gem_budget_query(self, query: str) -> Optional[str]:
        return self._get_retrieval().evaluate_gem_budget_query(query)

    def expand_chunks_context(self, chunks: List[Dict], limit: int = 30) -> List[Dict]:
        return self._get_retrieval().expand_chunks_context(chunks, limit)

    def get_matching_corrections_as_chunks(self, query_lower: str, original_query: Optional[str] = None) -> List[Dict]:
        return self._get_retrieval().get_matching_corrections_as_chunks(query_lower, original_query)

    def retrieve_chunks(self, query: str, role: str = "unified", k: int = 10, **kwargs) -> List[Dict]:
        return self._get_retrieval().retrieve_chunks(query, role, k, **kwargs)

    def clean_truncate(self, text: str, max_chars: int = 2500) -> str:
        return clean_truncate(text, max_chars)

    def _clean_no_rule_noise(self, text: str) -> str:
        return _clean_no_rule_noise(text)

    def get_override_answer(self, query: str, role: str) -> Optional[str]:
        return get_override_answer(query, role, token_sim_fn=self.token_similarity)

    def find_page_number_in_pdf(self, pdf_path: str, chunk_content: str) -> Optional[int]:
        return find_page_number_in_pdf(pdf_path, chunk_content)

    def extract_page_numbers(self, chunk: Dict) -> set:
        return extract_page_numbers(chunk)

    def is_vendor_source(self, src: str) -> bool:
        return is_vendor_source(src, self.vector_store_manager)

    def get_query_sources(self, query: str, role: str, detected_lang: str) -> Dict:
        override = self.get_override_answer(query, role)
        if override:
            return {
                "sources": ["store purchase rule cg hindi.pdf"],
                "source_pages": {"store purchase rule cg hindi.pdf": [1]},
                "rule_citations": ["Rule 4.3.2", "Rule 4.3.3"]
            }
        chunks = self.retrieve_chunks(query, role=role, k=5)
        srcs = list(set([c.get("source", "Unknown") for c in chunks]))
        return {
            "sources": srcs,
            "source_pages": {s: [1] for s in srcs},
            "rule_citations": ["Rule 4.3.2"]
        }

    def _contextualize_query(self, question: str, conversation_history: list) -> str:
        if not conversation_history:
            return question
        h_lines = []
        for turn in conversation_history[-3:]:
            q = turn.get("question", "")
            a = turn.get("answer", "")
            if q:
                h_lines.append(f"User: {q}")
            if a:
                h_lines.append(f"Assistant: {a[:200]}")
        history_str = "\n".join(h_lines)
        prompt = QUERY_REWRITE_PROMPT_TEMPLATE.format(history_str=history_str, question=question)
        try:
            res = self.llm.invoke(prompt).strip()
            if res and len(res) > 3:
                return res
        except Exception as e:
            print(f"Query contextualization error: {e}")
        return question

    def ask(self, question: str, role: str = "unified", session_id: Optional[str] = None) -> Dict:
        if not self.is_initialized:
            self.initialize()

        detected_lang = language_service.detect_language(question)

        if is_greeting_or_chitchat(question):
            ans = get_greeting_response(question, detected_lang)
            return {
                "answer": ans,
                "sources": [],
                "source_pages": {},
                "rule_citations": [],
                "detected_language": detected_lang
            }

        override = self.get_override_answer(question, role)
        if override:
            if detected_lang == "hi":
                override_ans = language_service.translate_to_hindi(override)
            else:
                override_ans = override
            return {
                "answer": override_ans,
                "sources": ["store purchase rule cg hindi.pdf"],
                "source_pages": {"store purchase rule cg hindi.pdf": [1]},
                "rule_citations": ["Rule 4.3.2", "Rule 4.3.3"],
                "detected_language": detected_lang
            }

        gem_budget_ans = self.evaluate_gem_budget_query(question)
        if gem_budget_ans:
            if detected_lang == "hi":
                gem_budget_ans = language_service.translate_to_hindi(gem_budget_ans)
            return {
                "answer": gem_budget_ans,
                "sources": ["GeM Procurement Guidelines", "Delegation of Financial Powers"],
                "source_pages": {},
                "rule_citations": ["Rule 149 GFR"],
                "detected_language": detected_lang
            }

        english_query = language_service.translate_to_english(question) if detected_lang in ["hi", "hi-Latn"] else question
        chunks = self.retrieve_chunks(english_query, role=role, k=7)
        context_parts = [c.get("content", "") for c in chunks]
        context = "\n\n---\n\n".join(context_parts)

        config = admin_config_service.get_config()
        system_prompt = config.get("system_prompt", config.get("unified_prompt", ""))

        full_prompt = f"{system_prompt}\n\nContext:\n{context}\n\nUser Question: {english_query}\n\nAnswer:"

        raw_answer = self.llm.invoke(full_prompt)
        final_answer = raw_answer

        if detected_lang == "hi":
            final_answer = language_service.translate_to_hindi(raw_answer)
        elif detected_lang == "hi-Latn":
            final_answer = language_service.translate_to_hinglish(raw_answer)

        srcs = list(dict.fromkeys([c.get("source", "Unknown") for c in chunks if c.get("source")]))
        return {
            "answer": final_answer,
            "sources": srcs,
            "source_pages": {s: [1] for s in srcs},
            "rule_citations": [],
            "detected_language": detected_lang
        }

    def ask_stream(
        self,
        question: str,
        role: str = "unified",
        session_id: Optional[str] = None,
        conversation_history: Optional[List[Dict]] = None
    ) -> Generator[Dict[str, Any], None, None]:
        if not self.is_initialized:
            self.initialize()

        detected_lang = language_service.detect_language(question)

        if is_greeting_or_chitchat(question):
            ans = get_greeting_response(question, detected_lang)
            yield {
                "type": "start",
                "sources": [],
                "source_pages": {},
                "rule_citations": [],
                "detected_language": detected_lang
            }
            yield {"type": "token", "text": ans}
            yield {"type": "done"}
            return

        override = self.get_override_answer(question, role)
        if override:
            ans = language_service.translate_to_hindi(override) if detected_lang == "hi" else override
            yield {
                "type": "start",
                "sources": ["store purchase rule cg hindi.pdf"],
                "source_pages": {"store purchase rule cg hindi.pdf": [1]},
                "rule_citations": ["Rule 4.3.2", "Rule 4.3.3"],
                "detected_language": detected_lang
            }
            yield {"type": "token", "text": ans}
            yield {"type": "done"}
            return

        gem_budget_ans = self.evaluate_gem_budget_query(question)
        if gem_budget_ans:
            ans = language_service.translate_to_hindi(gem_budget_ans) if detected_lang == "hi" else gem_budget_ans
            yield {
                "type": "start",
                "sources": ["GeM Procurement Guidelines"],
                "source_pages": {},
                "rule_citations": ["Rule 149 GFR"],
                "detected_language": detected_lang
            }
            yield {"type": "token", "text": ans}
            yield {"type": "done"}
            return

        english_query = language_service.translate_to_english(question) if detected_lang in ["hi", "hi-Latn"] else question

        if conversation_history:
            search_query = self._contextualize_query(english_query, conversation_history)
        else:
            search_query = english_query

        chunks = self.retrieve_chunks(search_query, role=role, k=7)
        srcs = list(dict.fromkeys([c.get("source", "Unknown") for c in chunks if c.get("source")]))
        
        yield {
            "type": "start",
            "sources": srcs,
            "source_pages": {s: [1] for s in srcs},
            "rule_citations": [],
            "detected_language": detected_lang
        }

        context_parts = [c.get("content", "") for c in chunks]
        context = "\n\n---\n\n".join(context_parts)

        config = admin_config_service.get_config()
        system_prompt = config.get("system_prompt", config.get("unified_prompt", ""))

        full_prompt = f"{system_prompt}\n\nContext:\n{context}\n\nUser Question: {english_query}\n\nAnswer:"

        for chunk in self.llm.stream(full_prompt):
            if detected_lang == "hi":
                chunk = language_service.translate_to_hindi(chunk)
            elif detected_lang == "hi-Latn":
                chunk = language_service.translate_to_hinglish(chunk)
            yield {"type": "token", "text": chunk}

        yield {"type": "done"}


    def get_status(self) -> dict:
        stats = self.vector_store_manager.get_collection_stats()
        return {
            "is_initialized": self.is_initialized,
            "primary_model": settings.SARVAM_MODEL,
            "fallback_model": settings.FALLBACK_LLM_MODEL,
            "vendor_documents": stats.get("vendor_documents", 0),
            "govt_documents": stats.get("govt_documents", 0),
            "known_sources_count": len(self.known_sources)
        }

_rag_engine = None

def get_rag_engine() -> RAGEngine:
    global _rag_engine
    if _rag_engine is None:
        _rag_engine = RAGEngine()
        _rag_engine.initialize()
    return _rag_engine
