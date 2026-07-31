# backend/app/core/rag/llm_client.py
import requests
import json
from typing import Generator, Optional
from app.core.rag.fallback import LocalOllamaFallback

class SarvamLLM:
    """
    Primary LLM Client interfacing with Sarvam 105 (sarvam-105b) API.
    Supports synchronous invoke and streaming token responses.
    Delegates to LocalOllamaFallback subpackage if Sarvam cloud API is unreachable.
    """
    def __init__(self, api_key: str, api_url: str, model: str, fallback_llm: Optional[LocalOllamaFallback] = None):
        self.api_key = api_key
        self.api_url = api_url
        self.model = model
        self.temperature = 0.0
        self.fallback_llm = fallback_llm or LocalOllamaFallback()

    def invoke(self, prompt: str) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 4096,
            "temperature": self.temperature,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        try:
            resp = requests.post(self.api_url, headers=headers, json=payload, timeout=60)
            if resp.status_code == 200:
                data = resp.json()
                msg = data["choices"][0]["message"]
                content = msg.get("content", "")
                reasoning = msg.get("reasoning_content", "")
                if content:
                    return content.strip()
                elif reasoning:
                    return reasoning.strip()
            print(f"[Warning] [Sarvam API] HTTP Error {resp.status_code}: {resp.text} — routing to local fallback")
            return self.fallback_llm.invoke(prompt)
        except Exception as e:
            print(f"[Warning] [Sarvam API Connection Error]: {e} — routing to local fallback")
            return self.fallback_llm.invoke(prompt)

    def stream(self, prompt: str) -> Generator[str, None, None]:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 4096,
            "temperature": self.temperature,
            "stream": True
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        try:
            resp = requests.post(self.api_url, headers=headers, json=payload, stream=True, timeout=60)
            if resp.status_code == 200:
                got_tokens = False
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
                        tok = choices[0].get("delta", {}).get("content", "")
                        if tok:
                            got_tokens = True
                            yield tok
                    except Exception:
                        continue
                if got_tokens:
                    return
            print(f"[Warning] [Sarvam API] HTTP Error {resp.status_code} or empty stream — routing to local fallback")
            for chunk in self.fallback_llm.stream(prompt):
                yield chunk
        except Exception as e:
            print(f"[Warning] [Sarvam API Connection Error]: {e} — routing to local fallback")
            for chunk in self.fallback_llm.stream(prompt):
                yield chunk
