# backend/app/core/rag/fallback/local_llm.py
import requests
import json
from typing import Generator, Optional
from app.core.config import settings

try:
    from langchain_ollama import OllamaLLM as Ollama
except ImportError:
    try:
        from langchain_community.llms import Ollama
    except ImportError:
        Ollama = None

class LocalOllamaFallback:
    """
    Fallback LLM service using local Ollama model (cg-procurement-chatbot).
    Invoked automatically when Sarvam 105 cloud API is unreachable.
    """
    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None):
        self.base_url = base_url or settings.OLLAMA_BASE_URL
        self.model = model or settings.FALLBACK_LLM_MODEL
        self._llm = None

    def _get_llm(self):
        if self._llm is None and Ollama is not None:
            try:
                self._llm = Ollama(
                    base_url=self.base_url,
                    model=self.model,
                    temperature=0.0
                )
            except Exception as e:
                print(f"[Fallback Warning] Failed to initialize local Ollama fallback: {e}")
                self._llm = None
        return self._llm

    def invoke(self, prompt: str) -> str:
        llm = self._get_llm()
        if llm:
            try:
                return llm.invoke(prompt)
            except Exception as e:
                return f"[Fallback Error] Local model execution failed: {e}"
        return "[Fallback Error] Local model service unavailable."

    def stream(self, prompt: str) -> Generator[str, None, None]:
        llm = self._get_llm()
        if llm:
            try:
                for chunk in llm.stream(prompt):
                    yield chunk
                yield "\n\n---\n*💻 Model: Local Ollama Fallback*"
                return
            except Exception as e:
                yield f"\n\n*(Local fallback execution error: {e})*"
                return
        yield "\n\n*(Note: Primary cloud AI and local fallback services are currently unavailable.)*"
