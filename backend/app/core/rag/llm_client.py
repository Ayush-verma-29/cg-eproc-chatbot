# backend/app/core/rag/llm_client.py
import requests
import json
import re
from typing import Generator, Optional
from app.core.config import settings
from app.core.rag.fallback import LocalOllamaFallback

# Markers that indicate the start of the final answer in reasoning content
_ANSWER_MARKERS = [
    "**Final Answer:**", "Final Answer:", "**Answer:**", "Answer:",
    "**Final output:**", "Final output:", "**Output:**", "Output:",
    "**Response:**", "Response:",
]

# Markers that indicate we're still in chain-of-thought reasoning — skip these
_COT_SECTION_MARKERS = [
    "Let me ", "I need to ", "I will ", "First, ", "Step 1", "Step 2", "Step 3",
    "Let's ", "I'll ", "Now I", "To answer", "The user", "This is a",
    "Analyze", "Breakdown", "Deconstruct", "Identify the",
]


def _extract_final_answer(reasoning: str) -> str:
    """
    Extract the actual final answer from sarvam-105b reasoning_content.
    The model always reasons first, then gives a final answer.
    We find the last clean answer block after known answer markers.
    """
    if not reasoning:
        return ""

    # Try known answer markers (last occurrence wins)
    best = ""
    for marker in _ANSWER_MARKERS:
        if marker in reasoning:
            # Take everything after the last occurrence of this marker
            after = reasoning.split(marker)[-1].strip()
            # Keep only the first clean paragraph (stop at double newline)
            first_para = after.split("\n\n")[0].strip()
            if first_para and len(first_para) > len(best):
                best = first_para

    if best and len(best) > 10:
        return best

    # Fallback: take the last non-empty paragraph (most reasoning ends at the bottom with the answer)
    paragraphs = [p.strip() for p in reasoning.split("\n\n") if p.strip()]
    for para in reversed(paragraphs):
        # Skip paragraphs that are clearly CoT reasoning
        if not any(para.startswith(m) for m in _COT_SECTION_MARKERS):
            if len(para) > 15:
                return para

    return reasoning  # absolute fallback


def _stream_extract_answer_from_reasoning(full_reasoning: str) -> str:
    """
    After full reasoning is accumulated from streaming,
    extract the final answer section.
    """
    return _extract_final_answer(full_reasoning)


_SARVAM_SYSTEM_PROMPT = {
    "role": "system",
    "content": "You are an expert e-Procurement AI assistant for Chhattisgarh. Provide direct, accurate, and structured answers in clear bullet points. Keep internal reasoning concise."
}

class SarvamLLM:
    """
    Primary LLM Client interfacing with Sarvam 105 (sarvam-105b) API.

    IMPORTANT: sarvam-105b is a reasoning model. It ALWAYS returns its output
    in `reasoning_content`, NOT in `content` (which is always null/empty).
    All response handling must read from `reasoning_content` and extract
    the final answer section using _extract_final_answer().

    Supports synchronous invoke and streaming token responses.
    Delegates to LocalOllamaFallback if Sarvam cloud API is unreachable.
    """
    def __init__(self, api_key: str, api_url: str, model: str, fallback_llm: Optional[LocalOllamaFallback] = None):
        self.api_key = api_key
        self.api_url = api_url
        self.model = model
        self.temperature = 0.0
        self.fallback_llm = fallback_llm or LocalOllamaFallback()

    def invoke(self, prompt: str) -> str:
        if not getattr(settings, "SARVAM_ENABLED", True):
            print("[Sarvam API] Disabled via configuration — routing directly to local fallback", flush=True)
            return self.fallback_llm.invoke(prompt)

        payload = {
            "model": self.model,
            "messages": [
                _SARVAM_SYSTEM_PROMPT,
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 2048,
            "temperature": self.temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "api-subscription-key": self.api_key,
            "Content-Type": "application/json"
        }
        timeout_tuple = (getattr(settings, "SARVAM_CONNECT_TIMEOUT", 10.0), getattr(settings, "SARVAM_READ_TIMEOUT", 60.0))
        try:
            resp = requests.post(self.api_url, headers=headers, json=payload, timeout=timeout_tuple)
            if resp.status_code == 200:
                data = resp.json()
                msg = data["choices"][0]["message"]
                # sarvam-105b: content is always null, answer is in reasoning_content
                content = (msg.get("content") or "").strip()
                reasoning = (msg.get("reasoning_content") or "").strip()
                if content and len(content) > 10:
                    return content
                elif reasoning:
                    return _extract_final_answer(reasoning)
            print(f"[Warning] [Sarvam API] HTTP Error {resp.status_code}: {resp.text[:100]} — routing to local fallback")
            return self.fallback_llm.invoke(prompt)
        except Exception as e:
            print(f"[Warning] [Sarvam API Connection Error]: {e} — routing to local fallback")
            return self.fallback_llm.invoke(prompt)

    def stream(self, prompt: str) -> Generator[str, None, None]:
        if not getattr(settings, "SARVAM_ENABLED", True):
            print("[Sarvam API] Disabled via configuration — streaming directly from local fallback", flush=True)
            for chunk in self.fallback_llm.stream(prompt):
                yield chunk
            return

        payload = {
            "model": self.model,
            "messages": [
                _SARVAM_SYSTEM_PROMPT,
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 2048,
            "temperature": self.temperature,
            "stream": True
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "api-subscription-key": self.api_key,
            "Content-Type": "application/json"
        }
        timeout_tuple = (getattr(settings, "SARVAM_CONNECT_TIMEOUT", 10.0), getattr(settings, "SARVAM_READ_TIMEOUT", 60.0))
        try:
            resp = requests.post(self.api_url, headers=headers, json=payload, stream=True, timeout=timeout_tuple)
            if resp.status_code == 200:
                # sarvam-105b streams reasoning_content tokens during thinking,
                # then content tokens for the final answer.
                # We accumulate reasoning and only stream content tokens.
                # If no content tokens ever come, we extract from accumulated reasoning.
                accumulated_reasoning = []
                accumulated_content = []
                got_content_tokens = False

                for line in resp.iter_lines():
                    if not line:
                        continue
                    decoded = line.decode("utf-8").strip()
                    if not decoded.startswith("data: "):
                        continue
                    data_str = decoded[6:]
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk_json = json.loads(data_str)
                        choices = chunk_json.get("choices", [])
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})

                        # Content token = final answer being streamed
                        tok = (delta.get("content") or "")
                        # Reasoning token = chain-of-thought (silently accumulate)
                        reasoning_tok = (delta.get("reasoning_content") or "")

                        if tok:
                            got_content_tokens = True
                            accumulated_content.append(tok)
                            yield tok
                        elif reasoning_tok:
                            accumulated_reasoning.append(reasoning_tok)

                    except Exception:
                        continue

                # If model produced NO content tokens (pure reasoning model behavior),
                # extract the final answer from accumulated reasoning and yield it
                if not got_content_tokens and accumulated_reasoning:
                    full_reasoning = "".join(accumulated_reasoning)
                    final_answer = _extract_final_answer(full_reasoning)
                    print(f"   [Sarvam] Reasoning-only response — extracted {len(final_answer)} chars from {len(full_reasoning)} chars CoT", flush=True)
                    if final_answer:
                        yield final_answer
                    else:
                        # True last resort: yield the raw reasoning (engine will clean it)
                        yield full_reasoning

                yield "\n\n---\n*⚡ Model: Sarvam-105B Cloud AI*"
                return

            print(f"[Warning] [Sarvam API] HTTP Error {resp.status_code} or empty stream — routing to local fallback")
            for chunk in self.fallback_llm.stream(prompt):
                yield chunk

        except Exception as e:
            print(f"[Warning] [Sarvam API Connection Error]: {e} — routing to local fallback", flush=True)
            for chunk in self.fallback_llm.stream(prompt):
                yield chunk
