# backend/app/core/rag/utils.py
import re
import os
from typing import Optional, Dict, List
from app.core.config import settings
from app.core.language import language_service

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

def get_override_answer(query: str, role: str, token_sim_fn=None) -> Optional[str]:
    try:
        from app.services.admin_config_service import admin_config_service
        config = admin_config_service.get_config()
        
        q_clean = query.strip().lower()
        
        if language_service.detect_language(query) == "hi":
            q_eng = language_service.translate_to_english(query).strip().lower()
            print(f"   [Info] Translated Hindi query to English for override matching: {q_eng}")
        else:
            q_eng = q_clean
            
        if role == "vendor":
            for qa in config.get("qa_overrides", []):
                q_override = qa.get("query", "").strip().lower()
                if q_override == q_clean or q_override == q_eng:
                    print(f"[Override Match] Exact match in QA overrides for: '{q_override}'")
                    return qa.get("answer")
                
        for hc in config.get("hallucination_corrections", []):
            q_hc = hc.get("query", "").strip().lower()
            if q_hc == q_clean or q_hc == q_eng:
                print(f"[Override Match] Exact match in hallucination corrections for: '{q_hc}'")
                return hc.get("answer")
                
        if token_sim_fn is not None:
            if role == "vendor":
                best_qa_match = None
                best_qa_score = 0.0
                for qa in config.get("qa_overrides", []):
                    q_override = qa.get("query", "").strip().lower()
                    score = token_sim_fn(q_eng, q_override)
                    if score > best_qa_score:
                        best_qa_score = score
                        best_qa_match = qa.get("answer")
                if best_qa_score >= 0.65:
                    print(f"[Override Match] Fuzzy match in QA overrides ({best_qa_score:.2f}) — returning canned response.")
                    return best_qa_match
                    
            best_hc_match = None
            best_hc_score = 0.0
            for hc in config.get("hallucination_corrections", []):
                q_hc = hc.get("query", "").strip().lower()
                score = token_sim_fn(q_eng, q_hc)
                if score > best_hc_score:
                    best_hc_score = score
                    best_hc_match = hc.get("answer")
            if best_hc_score >= 0.65:
                print(f"[Override Match] Fuzzy match in hallucination corrections ({best_hc_score:.2f}) — returning canned response.")
                return best_hc_match
            
    except Exception as e:
        print(f"Error in get_override_answer: {e}")
    return None

def is_greeting_or_chitchat(question: str) -> bool:
    if not question or not question.strip():
        return True
    q_stripped = question.strip().lower()
    
    from app.core.rag.constants import _GREETING_PATTERNS, _DOMAIN_KEYWORDS
    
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
            return "आपका स्वागत है! यदि आपके पास छत्तीसगढ़ ई-प्रोक्योरमेंट, निविदाओं या नियमों से संबंधित कोई अन्य प्रश्न हैं, तो कृपया निसंकोच पूछें।"
        return "You're welcome! Feel free to ask if you have any more questions about Chhattisgarh e-Procurement, tenders, or purchase rules."
        
    if any(k in q_lower for k in ["bye", "goodbye", "alvida", "अलविदा", "विदा"]):
        if is_hindi:
            return "अलविदा! यदि आपको भविष्य में सहायता की आवश्यकता हो तो पुनः संपर्क करें। आपका दिन शुभ हो!"
        return "Goodbye! Have a great day ahead. Feel free to return if you need any procurement assistance."
        
    if any(k in q_lower for k in ["who are you", "what can you do", "who made you", "what is your name", "आप कौन", "क्या कर सकते"]):
        if is_hindi:
            return "मैं छत्तीसगढ़ ई-प्रोक्योरमेंट का अधिकृत AI सहायक हूँ। मैं छत्तीसगढ़ भंडार क्रय नियम (Store Purchase Rules), GFR / GeM गाइडलाइंस, निविदा जमा करने की प्रक्रिया, EMD व सिक्योरिटी डिपॉजिट नियम और विक्रेता पंजीकरण में आपकी सहायता कर सकता हूँ।"
        return "I am the official CG e-Procurement AI Assistant. I can assist you with Chhattisgarh Store Purchase Rules, GFR 2017 / GeM portal guidelines, tender submission workflows, EMD & performance security rules, and vendor registration steps."

    if is_hindi:
        return "नमस्कार! मैं छत्तीसगढ़ ई-प्रोक्योरमेंट सहायक हूँ। मैं निविदाओं, विक्रेता पंजीकरण, EMD नियमों या छत्तीसगढ़ प्रोक्योरमेंट गाइडलाइंस संबंधी जानकारी में आपकी क्या सहायता कर सकता हूँ?"
    return "Hello! Welcome to the CG e-Procurement Assistant. How can I help you today with procurement rules, tender submissions, EMD guidelines, or vendor registration in Chhattisgarh?"

