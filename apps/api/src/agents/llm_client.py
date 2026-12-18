"""Unified structured-output LLM client (Gemini / OpenAI) with graceful fallback."""

import json
import logging
from typing import TypeVar

import httpx
from pydantic import BaseModel

from config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def call_structured_llm(
    *,
    system_prompt: str,
    user_prompt: str,
    schema_cls: type[T],
) -> T | None:
    """
    Invoke the configured LLM provider and validate the JSON response against `schema_cls`.
    Returns None when provider is 'heuristic', API key is unset, or external call fails,
    allowing callers to fall back deterministically.
    """
    provider = settings.llm_provider.lower().strip()
    api_key = settings.llm_api_key
    if provider == "heuristic" or not api_key:
        return None

    schema_hint = json.dumps(schema_cls.model_json_schema(), indent=2)
    full_user_prompt = (
        f"{user_prompt}\n\n"
        f"Return ONLY valid JSON conforming strictly to this JSON Schema:\n{schema_hint}"
    )

    try:
        if provider == "gemini":
            model = settings.llm_model or "gemini-2.5-flash"
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": full_user_prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            }
            resp = httpx.post(url, params={"key": api_key}, json=payload, timeout=30.0)
            resp.raise_for_status()
            data = resp.json()
            raw_json = data["candidates"][0]["content"]["parts"][0]["text"]
            return schema_cls.model_validate_json(raw_json)

        if provider == "openai":
            model = settings.llm_model or "gpt-4o-mini"
            url = "https://api.openai.com/v1/chat/completions"
            payload = {
                "model": model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": full_user_prompt},
                ],
            }
            resp = httpx.post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
                timeout=30.0,
            )
            resp.raise_for_status()
            raw_json = resp.json()["choices"][0]["message"]["content"]
            return schema_cls.model_validate_json(raw_json)

    except Exception as exc:
        logger.warning("LLM provider '%s' failed (%s); falling back to deterministic engine.", provider, exc)

    return None
