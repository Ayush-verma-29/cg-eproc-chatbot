# backend/app/core/rag/__init__.py
from app.core.rag.constants import (
    STOPWORDS, TOPIC_KEYWORDS, TOPIC_BOOSTS,
    COMMON_QUERY_NORMALIZATIONS, _GREETING_PATTERNS, _DOMAIN_KEYWORDS
)
from app.core.rag.llm_client import SarvamLLM
from app.core.rag.retrieval import RAGRetrieval
from app.core.rag.prompts import (
    GFR_RULE_MAPPING_INSTRUCTIONS, SARVAM_TABLE_PROMPT_TEMPLATE,
    QUERY_REWRITE_PROMPT_TEMPLATE
)
from app.core.rag.utils import (
    clean_truncate, _clean_no_rule_noise, find_page_number_in_pdf,
    extract_page_numbers, is_vendor_source, get_override_answer,
    get_override_details, get_override_context_for_llm,
    is_followup_meta_query, get_last_matched_override
)
from app.core.rag.engine import RAGEngine, get_rag_engine

__all__ = [
    "STOPWORDS",
    "TOPIC_KEYWORDS",
    "TOPIC_BOOSTS",
    "COMMON_QUERY_NORMALIZATIONS",
    "_GREETING_PATTERNS",
    "_DOMAIN_KEYWORDS",
    "SarvamLLM",
    "RAGRetrieval",
    "RAGEngine",
    "get_rag_engine",
    "clean_truncate",
    "find_page_number_in_pdf",
    "extract_page_numbers",
    "is_vendor_source",
    "get_override_answer",
    "get_override_details",
    "get_last_matched_override",
    "get_override_context_for_llm",
    "is_followup_meta_query",
]
