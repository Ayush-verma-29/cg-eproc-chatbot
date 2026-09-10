# backend/app/core/rag/utils.py
import re
import os
import json
from typing import Optional, Dict, List, Tuple
from app.core.config import settings
from app.core.language import language_service

# ---------------------------------------------------------------------------
# Override entries: loaded lazily from overrides.json (single-process cache)
# ---------------------------------------------------------------------------
_OVERRIDES_CACHE: Optional[List[Dict]] = None
_OVERRIDES_PATH = settings.DATA_DIR / "overrides.json"
_last_matched_override: Dict = {}  # Stores the full matched override entry for language variant access


def _load_overrides() -> List[Dict]:
    """Load override entries from overrides.json. Cached after first call."""
    global _OVERRIDES_CACHE
    if _OVERRIDES_CACHE is not None:
        return _OVERRIDES_CACHE
    try:
        with open(_OVERRIDES_PATH, encoding="utf-8") as f:
            _OVERRIDES_CACHE = json.load(f)
        print(f"[Overrides] Loaded {len(_OVERRIDES_CACHE)} entries from {_OVERRIDES_PATH}")
    except FileNotFoundError:
        print(f"[Overrides] WARNING: {_OVERRIDES_PATH} not found — override matching disabled.")
        _OVERRIDES_CACHE = []
    except json.JSONDecodeError as exc:
        print(f"[Overrides] ERROR: Failed to parse overrides.json — {exc}")
        _OVERRIDES_CACHE = []
    return _OVERRIDES_CACHE


def _match_override_entry(q_clean: str, q_eng: str, entry: Dict) -> bool:
    """Return True if the query matches this override entry's keyword rules."""
    # Exact phrase match (highest priority)
    for phrase in entry.get("match_exact", []):
        if q_clean == phrase or q_eng == phrase:
            return True

    match_rules = entry.get("match", {})
    any_of: List[str] = match_rules.get("any_of", [])
    require_any: List[str] = match_rules.get("require_any", [])

    if not any_of:
        return False

    # At least one keyword from any_of must appear
    if not any(kw in q_clean or kw in q_eng for kw in any_of):
        return False

    # If require_any is non-empty, at least one of those must also appear
    if require_any:
        if not any(kw in q_clean or kw in q_eng for kw in require_any):
            return False

    return True

def clean_truncate(text: str, max_chars: int = 2500) -> str:
    """Truncate text at natural sentence or paragraph boundaries up to max_chars"""
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
        
    truncated = text[:max_chars]
    para_idx = truncated.rfind("\n\n")
    if para_idx > max_chars - 500:
        return truncated[:para_idx].strip()
        
    sentence_endings = [". ", "। ", ".\n", "।\n", "\n"]
    best_idx = -1
    for ending in sentence_endings:
        idx = truncated.rfind(ending)
        if idx > max_chars - 500:
            best_idx = max(best_idx, idx + len(ending) - 1)
            
    if best_idx != -1:
        return truncated[:best_idx + 1].strip()
        
    return truncated.strip()

def _clean_no_rule_noise(text: str) -> str:
    if not text:
        return ""
    lines = text.splitlines()
    cleaned = [ln for ln in lines if not re.match(r'^\s*No\s+rule\s+number\s+explicitly\s+stated\b', ln, re.IGNORECASE)]
    return "\n".join(cleaned).strip()

def find_page_number_in_pdf(pdf_path: str, chunk_content: str) -> Optional[int]:
    if not os.path.exists(pdf_path):
        return None
    snippet = re.sub(r'[^a-zA-Z0-9\u0900-\u097F]', '', chunk_content).lower()
    if len(snippet) < 30:
        return None
    snippet_slice = snippet[:80]
    try:
        import fitz
        doc = fitz.open(pdf_path)
        for page_num in range(len(doc)):
            page_text_clean = re.sub(r'[^a-zA-Z0-9\u0900-\u097F]', '', doc[page_num].get_text()).lower()
            if snippet_slice in page_text_clean:
                doc.close()
                return page_num + 1
        doc.close()
    except Exception:
        pass
    return None

def extract_page_numbers(chunk: Dict) -> set:
    pages = set()
    content = chunk.get("content", "")
    meta = chunk.get("metadata", {}) or {}
    orig_hi = meta.get("original_hindi", "")
    
    regex_page = re.compile(r'---\s*[Pp]age\s*(\d+)(?:\s+[^\n]*?)?\s*---')
    
    for text in [content, orig_hi]:
        if text:
            pgs = regex_page.findall(text)
            for p in pgs:
                try:
                    pages.add(int(p))
                except ValueError:
                    pass
                
    if not pages:
        pg = meta.get("page")
        if pg is not None:
            try:
                pages.add(int(pg))
            except ValueError:
                pass
        else:
            file_path = meta.get("file_path")
            if file_path:
                found_pg = find_page_number_in_pdf(file_path, content)
                if found_pg is not None:
                    pages.add(found_pg)
    return pages


# ---------------------------------------------------------------------------
# Meta-query detection — "explain again", "check again", "why", "elaborate"
# These are follow-up queries that reference a *previous* answer and should
# bypass override/cache checks, going straight to the LLM with history.
# ---------------------------------------------------------------------------
_META_QUERY_PATTERNS = re.compile(
    r"""
    \b(
        # "again" variants
        again | dobara | phir\s*se | ek\s*baar\s*aur |
        # "explain / elaborate"
        explain | elaborate | detail | details | describe | describe\s*it |
        samjhao | samjha | bataao | aur\s*batao | aur\s*detail |
        # "check / verify / confirm"
        check\s*again | verify | confirm | double\s*check | recheck |
        # "why / reasoning"
        why | kyu | kyun | reason | reasoning | because | kaise | how\s*so |
        # "previous / last / that"
        previous | pehle\s*wala | last\s*response | uss\s*mein |
        that\s*answer | your\s*answer | jo\s*tune\s*bataya | jo\s*aapne\s*bataya |
        # "not clear / confused"
        not\s*clear | unclear | confusing | samajh\s*nahi | समझ\s*नहीं |
        # "more / tell more"
        tell\s*me\s*more | more\s*info | more\s*details | aur\s*bhi |
        # "correct / wrong"
        wrong | incorrect | galat | sahi\s*hai\s*kya | is\s*it\s*correct |
        # "summarize / recap"
        summarize | recap | short\s*mein | summary
    )\b
    """,
    re.VERBOSE | re.IGNORECASE,
)

def is_followup_meta_query(question: str, has_history: bool = False) -> bool:
    """
    Return True if the question is a meta-query referencing a previous response
    (e.g. 'explain again', 'check again', 'why did you say that', 'elaborate').

    Only returns True when there is actual conversation history — otherwise
    "explain" on its own would wrongly skip normal processing.
    """
    if not has_history or not question or not question.strip():
        return False
    q = question.strip().lower()
    # Short queries that are clearly meta ("again", "dobara", "why?", "explain")
    words = re.findall(r"[\w]+", q)
    if len(words) <= 6 and _META_QUERY_PATTERNS.search(q):
        return True
    # Longer queries that START with a meta word (e.g. "explain the EMD part again")
    if words and _META_QUERY_PATTERNS.match(words[0]):
        return True
    return False


def is_vendor_source(src: str, vector_store_manager=None) -> bool:

    """Determine if a source filename belongs to the vendor category."""
    if (settings.VENDOR_PDF_DIR / src).exists():
        return True
    if src.lower().endswith('.pdf'):
        base = os.path.splitext(src)[0]
        for ext in ['.docx', '.DOCX', '.txt', '.TXT']:
            if (settings.VENDOR_PDF_DIR / (base + ext)).exists():
                return True
    if vector_store_manager is not None:
        try:
            vendor_coll = vector_store_manager.get_vendor_store()._collection
            possible_sources = [src]
            if src.lower().endswith('.pdf'):
                base = os.path.splitext(src)[0]
                possible_sources.extend([base + '.docx', base + '.DOCX', base + '.txt', base + '.TXT'])
            vendor_data = vendor_coll.get(where={"source": {"$in": possible_sources}}, limit=1, include=["metadatas"])
            if vendor_data and vendor_data.get("ids"):
                return True
        except Exception:
            pass
    return False

def get_override_details(
    query: str,
    role: str = "vendor",
    token_sim_fn=None,
) -> Optional[Tuple[str, List[str], Dict[str, List[int]], List[str]]]:
    """
    Check if query matches a curated override entry loaded from overrides.json.

    Returns:
        (answer, sources, source_pages, rule_citations) if matched, else None.
        Also stores the full matched entry in _last_matched_override module variable
        so callers can access answer_hinglish / answer_hindi fields.
    """
    global _last_matched_override
    _last_matched_override = {}

    try:
        from app.services.admin_config_service import admin_config_service
        config = admin_config_service.get_config()
        if not config.get("hallucination_corrections_enabled", True):
            return None
    except Exception:
        pass

    q_clean = query.strip().lower()
    if language_service.detect_language(query) == "hi":
        q_eng = language_service.translate_to_english(query).strip().lower()
    else:
        q_eng = q_clean

    # -----------------------------------------------------------------------
    # Internal Tech Stack / Identity Guard (kept inline — not a curated FAQ)
    # -----------------------------------------------------------------------
    _TECH_GUARD_KW = [
        "tech stack", "technology stack", "architecture", "what model",
        "which model", "llm model", "sarvam", "ollama", "qdrant", "fastapi",
        "python", "backend code", "internal api", "api status", "api active",
        "api is active",
    ]
    if any(kw in q_clean for kw in _TECH_GUARD_KW):
        ans = (
            "I am the official Chhattisgarh e-Procurement Assistant. I am designed "
            "specifically to assist vendors, contractors, and government officials with "
            "portal registration, Digital Signature Certificates (DSC), tender bidding, "
            "EMD guidelines, GFR 2017 rules, and GeM procurement procedures on "
            "eproc.cgstate.gov.in."
        )
        return (ans, [], {}, [])

    # -----------------------------------------------------------------------
    # JSON-driven override matching
    # -----------------------------------------------------------------------
    for entry in _load_overrides():
        if _match_override_entry(q_clean, q_eng, entry):
            _last_matched_override = entry  # Store full entry for language variant access
            return (
                entry["answer"],
                entry.get("sources", []),
                entry.get("source_pages", {}),
                entry.get("rule_citations", []),
            )

    return None


def get_last_matched_override() -> dict:
    """Return the full dict of the most recently matched override entry."""
    return _last_matched_override


def get_override_context_for_llm(query: str, role: str = "vendor") -> Optional[str]:
    """
    Return a structured reference context block for the LLM if the query
    matches a curated override entry.

    The returned string is designed to be injected into the LLM system prompt
    as a grounding seed so the LLM can adapt tone / language while staying
    factually accurate to the verified answer.

    Returns None if no override matches.
    """
    details = get_override_details(query, role)
    if details is None:
        return None

    answer, sources, source_pages, rule_citations = details

    lines = [
        "[VERIFIED REFERENCE — use this as the factual basis for your answer]",
        "",
        answer,
        "",
    ]
    if rule_citations:
        lines.append(f"Applicable Rules: {', '.join(rule_citations)}")
    if sources:
        lines.append(f"Source Documents: {', '.join(sources)}")

    return "\n".join(lines)

def get_override_answer(query: str, role: str = "vendor", token_sim_fn=None) -> Optional[str]:
    details = get_override_details(query, role, token_sim_fn)
    return details[0] if details else None

def is_conversational_followup(contextualized_query: str, conversation_history: Optional[List[Dict]] = None) -> bool:
    """Check if query matches a conversational pattern when history exists."""
    if not conversation_history:
        return False
    from app.core.rag.constants import _CONVERSATIONAL_PATTERNS
    return bool(_CONVERSATIONAL_PATTERNS.search(contextualized_query))

def is_threshold_query(query: str) -> bool:
    """Check if query is asking about monetary thresholds or comparing procurement rules."""
    if not query:
        return False
    q_lower = query.lower()
    threshold_keywords = [
        "threshold", "limited tender", "open tender", "single tender",
        "rule 4.3.2", "rule 4.3.3", "rule 149", "monetary", "lakh",
        "purchase above", "limit", "comparison table", "table"
    ]
    return any(kw in q_lower for kw in threshold_keywords)

def is_off_topic(question: str) -> bool:
    if not question:
        return False
    q_lower = question.lower()
    off_topic_patterns = [
        r"\b(?:joke|jokes|chutkula)\b",
        r"\b(?:cricket|ipl|football|hockey|tennis|badminton|fifa|match score)\b",
        r"\b(?:python|javascript|java|c\+\+|typescript|golang|rust|html|css|sql)\b",
        r"\b(?:binary search|quicksort|mergesort|algorithm|leetcode|fibonacci|recursion)\b",
        r"\b(?:recipe|cooking|weather|movie|cinema|song|lyrics|horoscope|astrology)\b",
        r"\b(?:write code|programming|coding|function for|script for)\b",
    ]
    from app.core.rag.constants import _DOMAIN_KEYWORDS
    if any(re.search(p, q_lower) for p in off_topic_patterns):
        if not _DOMAIN_KEYWORDS.search(q_lower):
            return True
    return False

def get_off_topic_response(question: str, detected_lang: str) -> str:
    try:
        from app.services.admin_config_service import admin_config_service
        config = admin_config_service.get_config()
        refusals = config.get("domain_refusal_messages", {})
        if detected_lang == "hi" and refusals.get("hi"):
            return refusals["hi"]
        elif refusals.get("en"):
            return refusals["en"]
    except Exception:
        pass

    if detected_lang == "hi":
        return "कृपया ई-प्रोक्योरमेंट से संबंधित कोई प्रश्न पूछें।\nउदाहरण: *'वेंडर पंजीकरण कैसे करें?'* या *'EMD की दर क्या है?'*"
    return "Please ask a question related to the Chhattisgarh e-Procurement Portal.\nExample: *'How do I register as a vendor?'* or *'What is the EMD rate?'*"

def is_greeting_or_chitchat(question: str) -> bool:
    if not question or not question.strip():
        return True
    q_stripped = question.strip().lower()
    
    from app.core.rag.constants import _GREETING_PATTERNS, _DOMAIN_KEYWORDS
    
    words = re.findall(r'[\w]+', q_stripped)
    if not words:
        return True

    if len(words) <= 6 and any(k in q_stripped for k in ["hello", "hi", "hii", "hey", "namaste", "namaskar", "good morning", "good afternoon"]):
        return True

    if _DOMAIN_KEYWORDS.search(q_stripped):
        return False
        
    if _GREETING_PATTERNS.match(q_stripped):
        return True
        
    chitchat_phrases = [
        "hi", "hii", "hiii", "hello", "hey", "helo", "hai", "namaste", "namaskar",
        "good morning", "good afternoon", "good evening", "good day",
        "how are you", "who are you", "what are you", "what can you do", "help",
        "thank you", "thanks", "dhanyawad", "shukriya", "bye", "goodbye",
        "who made you", "what is your name", "tell me about yourself"
    ]
    
    words = re.findall(r'[\w]+', q_stripped)
    if not words:
        return True
        
    if len(words) <= 5:
        for p in chitchat_phrases:
            if p in q_stripped:
                return True

    return False

def get_greeting_response(question: str, detected_lang: str) -> str:
    q_lower = question.strip().lower()
    is_hindi = detected_lang in ["hi", "hi-Latn"] or any("\u0900" <= c <= "\u097F" for c in question)
    
    if any(k in q_lower for k in ["thank", "thx", "dhanyawad", "shukriya", "धन्यवाद", "शुक्रिया"]):
        if is_hindi:
            return "आपका स्वागत है! यदि आपके पास छत्तीसगढ़ ई-प्रोक्योरमेंट पोर्टल, निविदाओं या नियमों से संबंधित कोई अन्य प्रश्न हैं, तो कृपया निसंकोच पूछें।"
        return "You're welcome! Feel free to ask if you have any more questions about the Chhattisgarh e-Procurement Portal, tenders, or purchase rules."
        
    if any(k in q_lower for k in ["bye", "goodbye", "alvida", "अलविदा", "विदा"]):
        if is_hindi:
            return "अलविदा! यदि आपको भविष्य में सहायता की आवश्यकता हो तो पुनः संपर्क करें। आपका दिन शुभ हो!"
        return "Goodbye! Have a great day ahead. Feel free to return if you need any procurement assistance on the Chhattisgarh e-Procurement Portal."
        
    if any(k in q_lower for k in ["who are you", "what can you do", "who made you", "what is your name", "आप कौन", "क्या कर सकते"]):
        if is_hindi:
            return "मैं छत्तीसगढ़ ई-प्रोक्योरमेंट पोर्टल का अधिकृत AI सहायक हूँ। मैं छत्तीसगढ़ भंडार क्रय नियम (Store Purchase Rules), GFR / GeM गाइडलाइंस, निविदा जमा करने की प्रक्रिया, EMD व सिक्योरिटी डिपॉजिट नियम और विक्रेता पंजीकरण में आपकी सहायता कर सकता हूँ।"
        return "I am the official AI Assistant for the Chhattisgarh e-Procurement Portal. I can assist you with Chhattisgarh Store Purchase Rules, GFR 2017 / GeM portal guidelines, tender submission workflows, EMD & performance security rules, and vendor registration steps."

    if is_hindi:
        return "नमस्कार! मैं छत्तीसगढ़ ई-प्रोक्योरमेंट पोर्टल सहायक हूँ। मैं निविदाओं, विक्रेता पंजीकरण, EMD नियमों या छत्तीसगढ़ प्रोक्योरमेंट गाइडलाइंस संबंधी जानकारी में आपकी क्या सहायता कर सकता हूँ?"
    return "Hello! Welcome to the Chhattisgarh e-Procurement Portal Assistant. How can I help you today with procurement rules, tender submissions, EMD guidelines, or vendor registration in Chhattisgarh?"

