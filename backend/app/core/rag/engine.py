# backend/app/core/rag/engine.py
import sys
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

import re
import os
import time
import queue
import threading
from typing import Optional, Dict, List, Generator, Any
try:
    from langchain_ollama import OllamaLLM as Ollama
except ImportError:
    try:
        from langchain_community.llms import Ollama
    except ImportError:
        Ollama = None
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
    get_override_details, get_last_matched_override, get_override_context_for_llm,
    is_greeting_or_chitchat, get_greeting_response,
    is_off_topic, get_off_topic_response,
    is_followup_meta_query, is_conversational_followup, is_threshold_query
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
        self._query_cache = {}

    def initialize(self):
        if self.is_initialized:
            return
        
        self._query_cache.clear()
        
        print("[Init] Initializing RAG Engine (Sarvam 105 Primary + Local Ollama Fallback)...")
        stats = self.vector_store_manager.get_collection_stats()
        print(f"   Vendor docs: {stats.get('vendor_documents', 0)} chunks")
        print(f"   Govt docs: {stats.get('govt_documents', 0)} chunks")

        # Dynamically scan known sources from configured document directories
        self.known_sources = []
        try:
            for folder in [settings.VENDOR_PDF_DIR, settings.GOVT_PDF_DIR]:
                if folder and folder.exists():
                    for item in folder.iterdir():
                        if item.is_file() and item.suffix.lower() in ['.pdf', '.docx', '.txt']:
                            if item.name not in self.known_sources:
                                self.known_sources.append(item.name)
            print(f"   Loaded {len(self.known_sources)} unique source filenames dynamically.")
        except Exception as e:
            print(f"Failed to load known sources: {e}")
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

    def get_override_details(self, query: str, role: str) -> Optional[tuple]:
        return get_override_details(query, role, token_sim_fn=self.token_similarity)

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

    def _needs_contextualization(self, question: str) -> bool:
        if not question or not question.strip():
            return False
        q = question.lower().strip()
        words = q.split()
        if len(words) <= 2:
            return True
        pronouns = [
            r"\bit\b", r"\bthis\b", r"\bthat\b", r"\bthese\b", r"\bthose\b", r"\bthey\b", r"\bthem\b",
            r"\bits\b", r"\btheir\b", r"\bsame\b", r"\babove\b", r"\bmentioned\b", r"\bprevious\b",
            r"\bagain\b", r"\balso\b", r"\btoo\b", r"\busme\b", r"\biska\b", r"\biski\b", r"\biske\b",
            r"\bunka\b", r"\bunki\b", r"\bunke\b", r"\buski\b", r"\bwoh\b", r"\byeh\b", r"\biss\b",
            r"\buss\b", r"\baur\b", r"\bdobara\b", r"\bphir\b", r"\bpehle\b", r"\baur batao\b"
        ]
        if any(re.search(p, q) for p in pronouns):
            return True
        return False

    def _contextualize_query(self, question: str, conversation_history: list) -> str:
        if not conversation_history or not self._needs_contextualization(question):
            return question

        # Fast deterministic pronoun resolution from previous turn
        last_turn = conversation_history[-1]
        prev_q = (last_turn.get("question") or "").lower()
        prev_entity = None

        if any(k in prev_q for k in ["emd", "earnest money", "deposit"]):
            prev_entity = "EMD"
        elif any(k in prev_q for k in ["pbg", "performance security", "bank guarantee"]):
            prev_entity = "Performance Security PBG"
        elif any(k in prev_q for k in ["corrigendum", "amendment"]):
            prev_entity = "corrigendum"
        elif any(k in prev_q for k in ["dsc", "digital signature"]):
            prev_entity = "DSC"
        elif any(k in prev_q for k in ["vendor registration", "contractor registration"]):
            prev_entity = "vendor registration"
        elif any(k in prev_q for k in ["bid submit", "submit bid", "bid submission", "tender submit"]):
            prev_entity = "bid submission"

        if prev_entity:
            pronoun_pattern = re.compile(r'\b(it|this|that|these|those|iska|iski|iske|usme|uss|iss|yeh|woh)\b', re.IGNORECASE)
            rewritten = pronoun_pattern.sub(prev_entity, question).strip()
            if rewritten.lower() != question.lower():
                print(f"🔄 [Fast Contextualize] Rewrote '{question}' -> '{rewritten}' using entity '{prev_entity}'", flush=True)
                return rewritten
            else:
                rewritten = f"{question} regarding {prev_entity}"
                print(f"🔄 [Fast Contextualize] Appended entity '{question}' -> '{rewritten}'", flush=True)
                return rewritten

        # Fallback to LLM rewrite if no direct entity matched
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

        # --- Override bypass (disabled per user instruction) ---
        override_details = None
        if override_details:
            override_text, ovr_srcs, ovr_sp, ovr_rc = override_details
            final_answer = self._clean_no_rule_noise(override_text.strip())
            if detected_lang == "hi":
                final_answer = language_service.translate_to_hindi(final_answer)
            elif detected_lang == "hi-Latn":
                final_answer = language_service.translate_to_hinglish(final_answer)
            return {
                "answer": final_answer,
                "sources": ovr_srcs,
                "source_pages": ovr_sp,
                "rule_citations": ovr_rc,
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

        srcs = list(dict.fromkeys([c.get("source", "Unknown") for c in chunks if c.get("source") and c.get("source") not in ("Unknown", "admin_config_hallucination_corrections")]))
        return {
            "answer": final_answer,
            "sources": srcs,
            "source_pages": {s: [1] for s in srcs},
            "rule_citations": [],
            "detected_language": detected_lang
        }

    def build_source_refs(self, sources: List[str], source_pages: Dict[str, List[int]]) -> List[Dict[str, Any]]:
        refs = []
        for src in sources:
            if not src or src in ("Unknown", "admin_config_hallucination_corrections"):
                continue
            pgs = source_pages.get(src, [1])
            is_vendor = self.is_vendor_source(src)
            cat = "vendor" if is_vendor else "govt"
            refs.append({
                "file": src,
                "pages": pgs if pgs else [1],
                "url": f"/docs/{cat}/{src}",
                "category": cat
            })
        return refs

    def ask_stream(
        self,
        question: str,
        role: str = "unified",
        session_id: Optional[str] = None,
        conversation_history: Optional[List[Dict]] = None
    ) -> Generator[Dict[str, Any], None, None]:
        if not self.is_initialized:
            self.initialize()

        t_total_start = time.time()
        _timings = {}

        # --- Stage 1: Language Detection & Input Translation ---
        t_stage1_start = time.time()
        detected_lang = language_service.detect_language(question)

        print(f"\n{'═'*70}", flush=True)
        print(f"📥 QUERY  : {question[:120]}", flush=True)
        print(f"🌐 LANG   : {detected_lang}  |  ROLE: {role}  |  SESSION: {session_id or 'none'}", flush=True)

        config = admin_config_service.get_config()
        min_score = config.get("engine_params", {}).get("min_relevance_score", 0.20)
        if min_score > 1.0:
            min_score = 0.20

        # Check if current question is a follow-up answer to our buying intent question
        is_follow_up_reply = False
        if conversation_history:
            last_turn = conversation_history[-1]
            last_ans = last_turn.get("answer", "")
            if "To provide the correct step-by-step procurement roadmap" in last_ans or "सही खरीद रोडमैप और दिशानिर्देश प्रदान करने के लिए" in last_ans:
                prev_q = last_turn.get("question", "")
                question = f"{prev_q} {question}"
                print(f"🔄 Merged follow-up reply: '{question}'")
                is_follow_up_reply = True

        if detected_lang in ["hi", "hi-Latn"]:
            english_query = language_service.translate_to_english(question)
            print(f"🔤 TRANSLATED → {english_query[:120]}", flush=True)
        else:
            english_query = question
        t_stage1_dur = time.time() - t_stage1_start
        _timings["1_lang_detect"] = t_stage1_dur

        if not is_follow_up_reply and is_greeting_or_chitchat(question):
            ans = get_greeting_response(question, detected_lang)
            yield {
                "type": "start",
                "sources": [],
                "source_pages": {},
                "source_refs": [],
                "rule_citations": [],
                "detected_language": detected_lang
            }
            yield {"type": "token", "text": ans}
            yield {"type": "done"}
            print(f"⏱️  [Timing] Chit-chat / Greeting handled in {time.time() - t_total_start:.3f}s")
            return

        # Stage 2: Query Contextualization / Rewriting
        t_stage2_start = time.time()
        if conversation_history:
            search_query = self._contextualize_query(english_query, conversation_history)
        else:
            search_query = english_query
        t_stage2_dur = time.time() - t_stage2_start
        _timings["2_contextualize"] = t_stage2_dur

        # Intent Guard on Contextualized Query (bypassed for conversational follow-ups)
        is_conversational_follow = is_conversational_followup(search_query, conversation_history)
        if not (is_follow_up_reply or is_conversational_follow) and is_off_topic(search_query):
            ans = get_off_topic_response(search_query, detected_lang)
            yield {
                "type": "start",
                "sources": [],
                "source_pages": {},
                "source_refs": [],
                "rule_citations": [],
                "detected_language": detected_lang
            }
            yield {"type": "token", "text": ans}
            yield {"type": "done"}
            print(f"⏱️  [Timing] Off-topic query handled in {time.time() - t_total_start:.3f}s")
            return

        # --- Meta follow-up: "explain again", "check again", "why", "elaborate" ---
        if is_followup_meta_query(question, has_history=bool(conversation_history)):
            print(f"   [Meta-Query] Detected follow-up meta query: '{question[:60]}'")
            yield {
                "type": "start",
                "sources": [],
                "source_pages": {},
                "source_refs": [],
                "rule_citations": [],
                "detected_language": detected_lang
            }

            h_lines = []
            for turn in (conversation_history or [])[-5:]:
                if turn.get("question"):
                    h_lines.append(f"User: {turn['question']}")
                if turn.get("answer"):
                    h_lines.append(f"Assistant: {turn['answer'][:800]}")
            history_block = "\n".join(h_lines)

            lang_instr = "Respond in Hindi (Devanagari script)." if detected_lang == "hi" else ("Respond in Hinglish (Roman script)." if detected_lang == "hi-Latn" else "Respond in English.")
            system_prompt = config.get("system_prompt", config.get("unified_prompt", ""))

            meta_prompt = (
                f"{system_prompt}\n\n"
                f"Language Instruction: {lang_instr}\n\n"
                f"The user is asking a follow-up question about a previous answer. "
                f"Use the conversation history below to understand what they are referring to, "
                f"and respond accurately and thoroughly.\n\n"
                f"Conversation History:\n{history_block}\n\n"
                f"Follow-up Question: {english_query}\n\n"
                f"Answer:"
            )

            for chunk in self.llm.stream(meta_prompt):
                yield {"type": "token", "text": chunk}

            yield {"type": "done"}
            return

        # --- Stage 3: Vector Store Retrieval (Overrides disabled per user requirement) ---
        t_stage3_start = time.time()

        # Overrides disabled: All queries are answered dynamically by Sarvam LLM grounded in retrieved reference documents
        override_details = None
        if override_details:
            override_text, ovr_srcs, ovr_sp, ovr_rc = override_details
            matched_entry = get_last_matched_override()
            print(f"✅ Override matched: '{matched_entry.get('id', '?')}' — serving pre-curated answer", flush=True)
            s_refs = self.build_source_refs(ovr_srcs, ovr_sp)
            yield {
                "type": "start",
                "sources": ovr_srcs,
                "source_pages": ovr_sp,
                "source_refs": s_refs,
                "rule_citations": ovr_rc,
                "detected_language": detected_lang
            }

            # Use pre-translated override if available (instant response)
            if detected_lang == "hi" and matched_entry.get("answer_hindi"):
                clean_ans = matched_entry["answer_hindi"]
                print(f"📖 Using pre-translated answer_hindi", flush=True)
            elif detected_lang == "hi-Latn" and matched_entry.get("answer_hinglish"):
                clean_ans = matched_entry["answer_hinglish"]
                print(f"📖 Using pre-translated answer_hinglish", flush=True)
            elif detected_lang == "hi":
                clean_ans = language_service.translate_to_hindi(override_text)
            elif detected_lang == "hi-Latn":
                clean_ans = language_service.translate_to_hinglish(override_text)
            else:
                clean_ans = override_text

            clean_ans += "\n\n---\n*⚡ Model: Curated Expert Knowledge Base*"

            t_override_dur = time.time() - t_total_start
            print(f"⚡ Override served in {t_override_dur:.3f}s", flush=True)
            yield {"type": "token", "text": clean_ans}
            yield {"type": "done", "timing": {
                "stage_1_lang_detection_s": round(t_stage1_dur, 3),
                "override_served_s": round(t_override_dur, 3),
                "total_pipeline_latency_s": round(t_override_dur, 3)
            }}
            return

        chunks = self.retrieve_chunks(search_query, role=role, k=7, original_query=question, query_lang=detected_lang)
        t_stage3_dur = time.time() - t_stage3_start
        _timings["3_vector_retrieval"] = t_stage3_dur

        max_score = max((c.get("score", 0.0) for c in chunks), default=0.0)
        print(f"   ℹ️ Max vector relevance score: {max_score:.2f} (min required: {min_score})")

        if not chunks or max_score < min_score:
            print(f"⚠️ Vector score low ({max_score:.2f} < {min_score}) — returning out-of-scope domain refusal.")
            no_info = get_off_topic_response(question, detected_lang)
            yield {
                "type": "start",
                "sources": [],
                "source_pages": {},
                "source_refs": [],
                "rule_citations": [],
                "detected_language": detected_lang
            }
            yield {"type": "token", "text": no_info}
            yield {"type": "done"}
            return

        srcs = list(dict.fromkeys([c.get("source", "Unknown") for c in chunks if c.get("source") and c.get("source") not in ("Unknown", "admin_config_hallucination_corrections")]))
        source_pages = {}
        for c in chunks:
            src = c.get("source", "Unknown")
            if not src or src in ("Unknown", "admin_config_hallucination_corrections"):
                continue
            pgs = list(self.extract_page_numbers(c))
            if not pgs:
                pgs = [1]
            if src not in source_pages:
                source_pages[src] = pgs
            else:
                source_pages[src] = sorted(list(set(source_pages[src] + pgs)))

        if not srcs:
            pref_src = self.infer_preferred_source(search_query) or self.infer_preferred_source(question)
            if pref_src:
                srcs = [pref_src]
                source_pages = {pref_src: [1]}
            else:
                srcs = ["CHiPS_Bid_Submission_Manual_English.pdf"] if role == "vendor" else ["store purchase rule cg hindi.pdf"]
                source_pages = {srcs[0]: [1]}

        source_refs = self.build_source_refs(srcs, source_pages)

        start_evt = {
            "type": "start",
            "sources": srcs,
            "source_pages": source_pages,
            "source_refs": source_refs,
            "rule_citations": [],
            "detected_language": detected_lang
        }
        yield start_evt

        # --- Stage 4: System Prompt & Context Assembly ---
        t_stage4_start = time.time()
        context_parts = [c.get("content", "") for c in chunks]
        context = "\n\n---\n\n".join(context_parts)

        system_prompt = config.get("system_prompt", config.get("unified_prompt", ""))

        is_detailed_requested = any(w in english_query.lower() for w in ["detail", "explain", "elaborate", "comprehensive", "deep", "description", "full", "complete", "step", "procedure", "process", "guide", "how to", "how do", "registration"])
        if is_detailed_requested:
            brevity_instruction = "- Provide a comprehensive, highly detailed response. Explain each step, criterion, and condition completely in sequential order. Do NOT summarize or omit steps for brevity."
        else:
            brevity_instruction = "- Ensure the response covers the complete procedure or all relevant rules/steps in full from beginning to end, but keep individual points concise (1-2 sentences) and avoid long paragraphs."

        formatting_instructions = f"""
**Response Format:**
- ALWAYS structure your entire response using clear point-by-point lists. DO NOT use plain paragraph blocks.
- For **step-by-step processes**: use numbered steps (1. 2. 3. ...) with clear action-oriented language.
- For sub-steps or details under a step: use indented bullet points with 3 spaces then "- " (e.g. "   - sub-detail here").
- Otherwise use bullet points (- ) to separate facts, options, rules, or details.
{brevity_instruction}
- For **page references**, place them at the end of the point like [Page 20]. Do not print page dividers.
- Use simple, active-voice sentences. Break complex policies into multiple separate simple bullet points.
- FOCUS STRICTLY on answering the requested registration steps. DO NOT append unrelated tender threshold rules, Single/Limited tender limits, or GeM portal purchase rules unless explicitly requested.
- When explaining procurement or financial policies, explicitly cite the governing Rule number (such as Rule 170 GFR, Rule 171 GFR, Rule 149 GFR, or CG Store Purchase Rules) whenever applicable. Specifically for EMD exemption for MSEs and Startups, cite Rule 170 GFR.
"""

        history_block = ""
        if conversation_history:
            h_lines = []
            for turn in conversation_history[-3:]:
                if turn.get("question"):
                    h_lines.append(f"User: {turn['question']}")
                if turn.get("answer"):
                    h_lines.append(f"Assistant: {turn['answer'][:300]}")
            if h_lines:
                history_block = "\nConversation History:\n" + "\n".join(h_lines) + "\n"

        lang_instruction = "Language Instruction: Respond in Hindi (Devanagari script).\n" if detected_lang == "hi" else ("Language Instruction: Respond in Hinglish (Roman script).\n" if detected_lang == "hi-Latn" else "Language Instruction: Respond in English.\n")

        glossary_context = (
            "Standard Procurement Acronyms & Grounding:\n"
            "- EMD: Earnest Money Deposit (अमानत राशि / बयाना राशि) — bid security submitted by bidders, typically 2% to 5% of estimated tender value. Under Rule 170 GFR (Rule 170 of General Financial Rules), Micro and Small Enterprises (MSEs) and DPIIT-recognized Startups are strictly exempt from paying EMD.\n"
            "- PBG / SD: Performance Bank Guarantee / Security Deposit (typically 3% to 5% of contract value under Rule 171 GFR).\n"
            "- DSC: Digital Signature Certificate (Class 3 DSC with USB token required for portal bidding).\n"
            "- GFR: General Financial Rules (GFR 2017).\n"
            "- GeM: Government e-Marketplace (Rule 149 GFR).\n"
            "- NIT: Notice Inviting Tender.\n"
            "- BOQ: Bill of Quantities (Financial/Price Schedule).\n"
            "- CRN: Common Registration Number / Contractor Registration Number.\n"
            "- TIA: Tender Inviting Authority.\n"
            "- L1: Lowest evaluated responsive bidder.\n"
        )

        full_prompt = (
            f"{system_prompt}\n\n"
            f"{lang_instruction}"
            f"{formatting_instructions}\n"
            f"Domain Terminology Reference:\n{glossary_context}\n"
            f"{history_block}\n"
            f"Context Documents:\n{context}\n\n"
            f"User Question: {english_query}\n\nAnswer:"
        )
        t_stage4_dur = time.time() - t_stage4_start
        _timings["4_context_assembly"] = t_stage4_dur

        # --- Stage 5: Streaming Execution with Answer Preamble Trimming ---
        t_stage5_start = time.time()
        accumulated_answer = ""
        prefix_buffer = ""
        answer_started = False

        from app.core.rag.constants import ANSWER_START_MARKERS

        for chunk in self.llm.stream(full_prompt):
            accumulated_answer += chunk

            if not answer_started:
                prefix_buffer += chunk
                buffer_lower = prefix_buffer.lower()
                for marker in ANSWER_START_MARKERS:
                    if marker.lower() in buffer_lower:
                        idx = buffer_lower.find(marker.lower())
                        if not marker.startswith("|") and marker not in ["1. ", "- ", "*"]:
                            idx += len(marker)
                            after_marker = prefix_buffer[idx:]
                            after_marker = re.sub(r'^(?:\*\*|\*|:|[ \t])+', '', after_marker)
                        else:
                            after_marker = prefix_buffer[idx:]
                        answer_started = True
                        if after_marker:
                            yield {"type": "token", "text": after_marker}
                        break
                if not answer_started and len(prefix_buffer) > 150:
                    answer_started = True
                    yield {"type": "token", "text": prefix_buffer}
            else:
                yield {"type": "token", "text": chunk}

        if not answer_started and prefix_buffer:
            yield {"type": "token", "text": prefix_buffer}

        t_stage5_dur = time.time() - t_stage5_start
        _timings["5_llm_generation"] = t_stage5_dur

        # --- Stage 6: Post-Processing & Clean Replace Event ---
        t_stage6_start = time.time()
        cleaned = self._clean_no_rule_noise(accumulated_answer)

        if cleaned and cleaned != accumulated_answer:
            yield {
                "type": "replace",
                "text": cleaned
            }
            accumulated_answer = cleaned

        if not conversation_history and accumulated_answer:
            if hasattr(self, "_query_cache"):
                cache_key = (question.strip().lower(), role)
                self._query_cache[cache_key] = (time.time(), {"start": start_evt, "text": accumulated_answer})

        t_stage6_dur = time.time() - t_stage6_start
        _timings["6_post_processing"] = t_stage6_dur

        t_total_dur = time.time() - t_total_start
        _timings["TOTAL"] = t_total_dur

        timing_payload = {
            "stage_1_lang_detection_s": round(t_stage1_dur, 3),
            "stage_2_query_rewriter_s": round(t_stage2_dur, 3),
            "stage_3_vector_retrieval_s": round(t_stage3_dur, 3),
            "stage_4_context_assembly_s": round(t_stage4_dur, 3),
            "stage_5_llm_generation_s": round(t_stage5_dur, 3),
            "stage_6_post_processing_s": round(t_stage6_dur, 3),
            "total_pipeline_latency_s": round(t_total_dur, 3)
        }

        print(f"\n================================================================================", flush=True)
        print(f"⏱️  RAG PIPELINE STAGE TIMING REPORT", flush=True)
        print(f"================================================================================", flush=True)
        print(f"⏱️  Stage 1: Language Detection & Translation  : {t_stage1_dur:.3f}s (Detected: {detected_lang})", flush=True)
        print(f"⏱️  Stage 2: Query Contextualization Rewriter   : {t_stage2_dur:.3f}s", flush=True)
        print(f"⏱️  Stage 3: Vector Store Retrieval & Sources   : {t_stage3_dur:.3f}s ({len(chunks)} chunks, {len(srcs)} files)", flush=True)
        print(f"⏱️  Stage 4: System Prompt & Context Assembly  : {t_stage4_dur:.3f}s (Prompt: {len(full_prompt)} chars)", flush=True)
        print(f"⏱️  Stage 5: LLM Execution & Token Streaming    : {t_stage5_dur:.3f}s", flush=True)
        print(f"⏱️  Stage 6: Post-Processing & Cache Update     : {t_stage6_dur:.3f}s", flush=True)
        print(f"--------------------------------------------------------------------------------", flush=True)
        print(f"🚀  TOTAL END-TO-END PIPELINE LATENCY         : {t_total_dur:.3f}s", flush=True)
        print(f"================================================================================\n", flush=True)

        yield {"type": "done", "timing": timing_payload}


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
