"""Unified structured-output LLM client (Gemini / OpenAI) with validation, retry, and graceful fallback."""

import json
import logging
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def llm_mode() -> dict[str, str | bool]:
    """Report which agent mode is active, so the UI and /health can show it honestly."""
    provider = settings.llm_provider.lower().strip()
    enabled = provider in ("gemini", "openai") and bool(settings.llm_api_key)
    return {
        "provider": provider if enabled else "heuristic",
        "model": (settings.llm_model or "") if enabled else "deterministic-fallback",
        "ai_enabled": enabled,
    }


def _call_provider(provider: str, api_key: str, system_prompt: str, user_prompt: str) -> str:
    timeout = float(settings.llm_timeout_seconds)
    if provider == "gemini":
        model = settings.llm_model or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        resp = httpx.post(url, params={"key": api_key}, json=payload, timeout=timeout)
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"]

    if provider == "openai":
        model = settings.llm_model or "gpt-4o-mini"
        payload = {
            "model": model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    raise ValueError(f"Unsupported LLM provider '{provider}'")


def call_structured_llm(
    *,
    system_prompt: str,
    user_prompt: str,
    schema_cls: type[T],
) -> T | None:
    """
    Invoke the configured LLM provider and validate the JSON response against `schema_cls`.
    Returns None when provider is 'heuristic', API key is unset, or the call keeps failing,
    allowing callers to fall back deterministically.

    Retries once on invalid JSON / schema mismatch and on 429/5xx responses. Timeouts are NOT
    retried, so a slow provider can never double the wait in a user-facing request.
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

    attempts = max(1, settings.llm_max_attempts)
    for attempt in range(1, attempts + 1):
        try:
            raw_json = _call_provider(provider, api_key, system_prompt, full_user_prompt)
            return schema_cls.model_validate_json(raw_json)
        except httpx.TimeoutException as exc:
            logger.warning("LLM provider '%s' timed out (%s); using deterministic fallback.", provider, exc)
            return None
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status not in RETRYABLE_STATUS or attempt == attempts:
                logger.warning("LLM provider '%s' returned HTTP %s; using deterministic fallback.", provider, status)
                return None
        except (ValidationError, ValueError, KeyError, IndexError) as exc:
            if attempt == attempts:
                logger.warning("LLM output from '%s' failed validation (%s); using deterministic fallback.", provider, exc)
                return None
        except Exception as exc:  # network errors etc.
            logger.warning("LLM provider '%s' failed (%s); using deterministic fallback.", provider, exc)
            return None
        time.sleep(0.5 * attempt)

    return None
