"""Блок 3: генерация продающих заголовков под каждую идею."""
from __future__ import annotations

from typing import Any

from ..llm import chat

SYSTEM = """Ты — копирайтер прямого отклика. Пишешь продающие рекламные заголовки
под рекламные углы. Заголовки пиши НА ЯЗЫКЕ GEO ({geo_lang}) — это то, что увидит
аудитория. Формат каждого (ровно один): вопрос | шок | цифра | цитата | интрига.
Заголовки короткие, цепляющие, с FOMO/интригой, без воды. Верни строго JSON:
{{"headlines": [{{"angle_id": "Axx", "text": "...", "format": "..."}}]}}"""

USER_TMPL = """GEO: {geo_name} (язык {geo_lang}). Оффер: {offer}
Для КАЖДОЙ идеи ниже дай ровно {per} заголовка разных форматов.
Идеи:
{angles}"""


def run(
    angles: list[dict],
    geo: dict,
    offer: str,
    per_idea: int,
    models: dict,
) -> list[dict[str, Any]]:
    listing = "\n".join(f"{a['id']}: {a['angle']} (боль: {a['pain']})" for a in angles)
    system = SYSTEM.format(geo_lang=geo["lang"])
    user = USER_TMPL.format(
        geo_name=geo["name"], geo_lang=geo["lang"], offer=offer, per=per_idea, angles=listing
    )
    data, _ = chat(models, system, user, temperature=0.9, max_tokens=10000)
    items = data.get("headlines", []) if isinstance(data, dict) else data
    valid_ids = {a["id"] for a in angles}
    out = []
    for it in items:
        aid = it.get("angle_id", "")
        text = it.get("text", "").strip()
        if not text or aid not in valid_ids:
            continue
        out.append(
            {
                "angle_id": aid,
                "text": text,
                "format": it.get("format", "").strip(),
                "length": len(text),
            }
        )
    return out
