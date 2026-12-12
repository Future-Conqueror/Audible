"""Simple helper to call Groq, Gemini, Ollama, or translate text to Hindi/Gujarati."""

import time
from typing import Optional
import httpx

from app.core.config import get_settings
from app.core.logging_config import logger

settings = get_settings()
_translation_cache = {}


class LLMResponse:
    def __init__(self, text: str, provider: str, model: str, tokens_used: int, estimated_cost_usd: float):
        self.text = text
        self.provider = provider
        self.model = model
        self.tokens_used = tokens_used
        self.estimated_cost_usd = estimated_cost_usd


def translate_text(text: str, target_lang: str) -> str:
    """Translate text into Hindi ('hi') or Gujarati ('gu') when needed."""
    if not text or target_lang not in ("hi", "gu"):
        return text

    cache_key = (target_lang, text)
    if cache_key in _translation_cache:
        return _translation_cache[cache_key]

    try:
        resp = httpx.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": target_lang, "dt": "t", "q": text[:1800]},
            timeout=6.0,
        )
        if resp.status_code == 200:
            data = resp.json()
            parts = [item[0] for item in data[0] if item and item[0]]
            translated = "".join(parts).strip()
            if translated:
                _translation_cache[cache_key] = translated
                return translated
    except Exception as err:
        logger.debug("Translation skipped (%s): %s", target_lang, err)

    return text


def _discover_groq_model(api_key: str, failed_model: str = "") -> Optional[str]:
    """Query Groq /models to pick an active chat model if the configured model returns 404."""
    try:
        r = httpx.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10.0,
        )
        if r.status_code != 200:
            return None
        ids = [
            m.get("id", "")
            for m in r.json().get("data", [])
            if m.get("active", True) and m.get("id") and m.get("id") != failed_model
        ]
        chat_ids = [
            mid for mid in ids
            if not any(bad in mid.lower() for bad in ("whisper", "guard", "tts", "playai", "embed", "prompt-guard"))
        ]
        if not chat_ids:
            return None
        for pref in ("llama-3.3", "llama-3.1-8b", "llama-3.1", "llama-4", "qwen", "openai/gpt-oss-20b"):
            for cid in chat_ids:
                if pref in cid.lower():
                    return cid
        return chat_ids[0]
    except Exception:
        return None


def call_llm(
    prompt: str,
    system_prompt: str = "",
    max_tokens: int = 1200,
    temperature: float = 0.4,
    json_mode: bool = False,
) -> Optional[LLMResponse]:
    """Call external LLM if an API key is configured, otherwise return None to use local mode."""
    provider = settings.LLM_PROVIDER.lower()

    if provider == "groq" and settings.GROQ_API_KEY:
        model_id = settings.GROQ_MODEL
        for attempt in range(3):
            try:
                payload = {
                    "model": model_id,
                    "messages": [
                        {"role": "system", "content": system_prompt or "You are a helpful AI assistant."},
                        {"role": "user", "content": prompt},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                }
                if json_mode:
                    payload["response_format"] = {"type": "json_object"}
                if "gpt-oss" in model_id.lower():
                    payload["reasoning_effort"] = "low"
                resp = httpx.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json=payload,
                    timeout=35.0,
                )
                if resp.status_code in (400, 404) and attempt < 2:
                    if json_mode and resp.status_code == 400:
                        # Retry without strict response_format if a specific model rejects json_object
                        json_mode = False
                        continue
                    alt = _discover_groq_model(settings.GROQ_API_KEY, failed_model=model_id)
                    if alt:
                        logger.info("Groq model '%s' unavailable (%s); switched to '%s'", model_id, resp.status_code, alt)
                        settings.GROQ_MODEL = alt
                        model_id = alt
                        continue
                if resp.status_code in (429, 503) and attempt < 2:
                    time.sleep(1.5)
                    continue
                resp.raise_for_status()
                data = resp.json()
                content = (data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                if not content and attempt < 2:
                    alt = _discover_groq_model(settings.GROQ_API_KEY, failed_model=model_id)
                    if alt:
                        logger.info("Groq model '%s' returned empty content; switching to '%s'", model_id, alt)
                        settings.GROQ_MODEL = alt
                        model_id = alt
                        continue
                tokens = int(data.get("usage", {}).get("total_tokens", 400))
                return LLMResponse(
                    text=content,
                    provider="groq",
                    model=model_id,
                    tokens_used=tokens,
                    estimated_cost_usd=round(tokens * 0.0000006, 6),
                )
            except Exception as err:
                logger.warning("Groq call failed (%s), using local mode: %s", model_id, err)
                break

    if provider == "gemini" and settings.GEMINI_API_KEY:
        try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            )
            full_prompt = f"{system_prompt}\n\n{prompt}".strip()
            resp = httpx.post(
                url,
                json={
                    "contents": [{"parts": [{"text": full_prompt}]}],
                    "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
                },
                timeout=35.0,
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            tokens = len(full_prompt.split()) + len(text.split())
            return LLMResponse(
                text=text,
                provider="gemini",
                model=settings.GEMINI_MODEL,
                tokens_used=tokens,
                estimated_cost_usd=round(tokens * 0.0000004, 6),
            )
        except Exception as err:
            logger.warning("Gemini call failed, using local mode: %s", err)

    if provider == "ollama":
        try:
            resp = httpx.post(
                f"{settings.OLLAMA_BASE_URL}/api/generate",
                json={"model": settings.OLLAMA_MODEL, "prompt": f"{system_prompt}\n\n{prompt}", "stream": False},
                timeout=30.0,
            )
            resp.raise_for_status()
            text = resp.json().get("response", "")
            if text:
                tokens = len(prompt.split()) + len(text.split())
                return LLMResponse(text=text, provider="ollama", model=settings.OLLAMA_MODEL, tokens_used=tokens, estimated_cost_usd=0.0)
        except Exception as err:
            logger.warning("Ollama call failed, using local mode: %s", err)

    return None
