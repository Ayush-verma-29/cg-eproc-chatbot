# backend/app/core/rag/fallback/translation_fallback.py
from typing import Optional
try:
    from langchain_ollama import OllamaLLM as Ollama
except ImportError:
    try:
        from langchain_community.llms import Ollama
    except ImportError:
        Ollama = None
from app.core.config import settings

class LocalTranslationFallback:
    """
    Fallback translation helper using local Ollama model when online translation APIs fail.
    """
    @staticmethod
    def translate_query(text: str, target_lang: str = "en") -> Optional[str]:
        if Ollama is None:
            return text
        try:
            translator = Ollama(
                base_url=settings.OLLAMA_BASE_URL,
                model=settings.TRANSLATION_MODEL,
                temperature=0,
                timeout=30
            )
            prompt = f"Translate the following text into clear {target_lang}:\n\nText: {text}\n\nTranslation:"
            res = translator.invoke(prompt).strip()
            return res if res else text
        except Exception as e:
            print(f"[Fallback Warning] Local translation failed: {e}")
            return text
