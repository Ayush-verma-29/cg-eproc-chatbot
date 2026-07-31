# backend/app/core/rag_engine.py
"""
RAG Engine module re-exporting all symbols from modular app.core.rag package.
Maintains 100% backward compatibility with all imports across the codebase.
"""
from app.core.rag import (
    RAGEngine,
    get_rag_engine,
    SarvamLLM,
    RAGRetrieval,
    STOPWORDS,
    TOPIC_KEYWORDS,
    TOPIC_BOOSTS,
    COMMON_QUERY_NORMALIZATIONS,
    _GREETING_PATTERNS,
    _DOMAIN_KEYWORDS,
    clean_truncate,
    find_page_number_in_pdf,
    extract_page_numbers,
    is_vendor_source,
    get_override_answer,
)

__all__ = [
    "RAGEngine",
    "get_rag_engine",
    "SarvamLLM",
    "RAGRetrieval",
    "STOPWORDS",
    "TOPIC_KEYWORDS",
    "TOPIC_BOOSTS",
    "COMMON_QUERY_NORMALIZATIONS",
    "_GREETING_PATTERNS",
    "_DOMAIN_KEYWORDS",
    "clean_truncate",
    "find_page_number_in_pdf",
    "extract_page_numbers",
    "is_vendor_source",
    "get_override_answer",
]