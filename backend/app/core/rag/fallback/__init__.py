# backend/app/core/rag/fallback/__init__.py
from app.core.rag.fallback.local_llm import LocalOllamaFallback
from app.core.rag.fallback.translation_fallback import LocalTranslationFallback

__all__ = [
    "LocalOllamaFallback",
    "LocalTranslationFallback",
]
