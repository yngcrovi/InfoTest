"""Клиент OpenRouter с fallback-цепочкой и JSON-режимом."""
from __future__ import annotations

import json
import time
from typing import Any

import requests

from .config import api_key

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"


class LLMError(RuntimeError):
    pass


def _extract_json(text: str) -> Any:
    """Достаёт JSON даже если модель обернула его в ```json ... ``` или текст."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # ищем первый { или [ и последний парный
        for open_c, close_c in (("[", "]"), ("{", "}")):
            i, j = text.find(open_c), text.rfind(close_c)
            if 0 <= i < j:
                try:
                    return json.loads(text[i : j + 1])
                except json.JSONDecodeError:
                    continue
        raise LLMError(f"Не удалось распарсить JSON из ответа: {text[:300]}")


def chat(
    stage_models: dict[str, Any],
    system: str,
    user: str,
    *,
    json_mode: bool = True,
    temperature: float = 0.7,
    max_tokens: int = 8000,
    timeout: int = 150,
    retries: int = 0,
    reasoning: dict | None = None,
) -> tuple[Any, str]:
    """Запрос с fallback. Возвращает (распарсенный_ответ_или_текст, использованная_модель).

    reasoning — параметр OpenRouter для thinking-моделей. По умолчанию thinking
    отключаем ({"enabled": False}): для structured-генерации он только замедляет
    и съедает токен-бюджет. Передай свой dict, чтобы переопределить.
    """
    if reasoning is None:
        reasoning = {"enabled": False}
    models = [stage_models["primary"], *stage_models.get("fallbacks", [])]
    headers = {
        "Authorization": f"Bearer {api_key()}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://localhost/infomonitor",
        "X-Title": "GEO InfoMonitor",
    }
    last_err: Exception | None = None
    for model in models:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            # роутим на быстрейшего провайдера: спасает от медленных бэкендов
            # (напр. DeepInfra для GLM отдавал 120с, Phala — 3с).
            "provider": {"sort": "throughput"},
            "reasoning": reasoning,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        for attempt in range(retries + 1):
            try:
                r = requests.post(ENDPOINT, headers=headers, json=payload, timeout=timeout)
                if r.status_code == 429 or r.status_code >= 500:
                    raise LLMError(f"{model}: HTTP {r.status_code}")
                r.raise_for_status()
                data = r.json()
                if "choices" not in data:
                    raise LLMError(f"{model}: нет choices: {str(data)[:200]}")
                msg = data["choices"][0]["message"]
                # thinking-модели (напр. GLM-4.7-flash) при коротком ответе
                # кладут результат в reasoning, оставляя content == null.
                content = msg.get("content") or msg.get("reasoning") or ""
                if not content.strip():
                    raise LLMError(f"{model}: пустой ответ")
                result = _extract_json(content) if json_mode else content
                return result, model
            except (requests.RequestException, LLMError) as e:
                last_err = e
                if attempt < retries:
                    time.sleep(1.5 * (attempt + 1))
        # модель не сработала — идём к следующему fallback
    raise LLMError(f"Все модели упали. Последняя ошибка: {last_err}")
