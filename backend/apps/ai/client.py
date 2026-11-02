"""
Клиент OpenRouter (OpenAI-совместимый Chat Completions API).

Правила использования ИИ в Light CV:
* модель не рассчитывает психометрические шкалы и не меняет веса;
* каждый ответ модели — строгий JSON, который проверяется по схеме;
* цитаты из ответов кандидата проверяются на дословное наличие в исходном тексте;
* без ключа или при ошибке система продолжает работать без ИИ.
"""

from __future__ import annotations

import json
import logging
import re
import time

import httpx
from django.conf import settings

log = logging.getLogger(__name__)
PROMPT_VERSION = "prompts-v1"


class AIError(Exception):
    pass


def is_configured() -> bool:
    return bool(settings.OPENROUTER_API_KEY)


def _extract_json(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).rstrip("`").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def _check(schema: dict, data) -> None:
    """Минимальная проверка схемы: типы верхнего уровня и обязательные поля."""
    if not isinstance(data, dict):
        raise AIError("Ответ модели не объект")
    for key, typ in schema.items():
        if key not in data:
            raise AIError(f"Нет поля {key}")
        if typ is not None and not isinstance(data[key], typ):
            raise AIError(f"Поле {key} неверного типа")


def chat_json(system: str, user: str, schema: dict, *, max_tokens: int = 1800, temperature: float = 0.2) -> dict:
    if not is_configured():
        raise AIError("OPENROUTER_API_KEY не задан")
    payload = {
        "model": settings.OPENROUTER_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
        "HTTP-Referer": settings.SITE_URL,
        "X-Title": "Light CV",
    }
    last_err: Exception | None = None
    models = [settings.OPENROUTER_MODEL] * 2 + ([settings.OPENROUTER_FALLBACK_MODEL] if getattr(settings, "OPENROUTER_FALLBACK_MODEL", "") else [settings.OPENROUTER_MODEL])
    for attempt, model in enumerate(models):
        payload["model"] = model
        try:
            with httpx.Client(timeout=settings.AI_TIMEOUT) as client:
                r = client.post(f"{settings.OPENROUTER_BASE_URL}/chat/completions", json=payload, headers=headers)
            if r.status_code >= 400:
                raise AIError(f"OpenRouter {r.status_code}: {r.text[:300]}")
            body = r.json()
            choice = body["choices"][0]
            if choice.get("finish_reason") == "length":
                payload["max_tokens"] = int(payload["max_tokens"] * 1.6)  # ответ обрезан — даём больше места
                raise AIError("Ответ модели обрезан по длине")
            content = choice["message"]["content"] or ""
            data = _extract_json(content)
            _check(schema, data)
            return data
        except (AIError, httpx.HTTPError, KeyError, ValueError, IndexError) as e:
            last_err = e
            log.warning("AI attempt %s (%s) failed: %s", attempt + 1, model, e)
            if attempt == 0 and "response_format" in payload and isinstance(e, AIError) and " 400" in str(e):
                payload.pop("response_format")  # не все модели поддерживают json_object
            if attempt < len(models) - 1:
                time.sleep(_backoff(e, attempt))
    raise AIError(str(last_err))


def _backoff(err: Exception, attempt: int) -> float:
    """Пауза перед повтором: дольше при перегрузке (429/5xx), короче при ошибке формата."""
    text = str(err)
    if any(code in text for code in ("429", " 500", " 502", " 503", " 504")) or isinstance(err, httpx.TimeoutException):
        return 3.0 * (attempt + 1)
    return 0.5
