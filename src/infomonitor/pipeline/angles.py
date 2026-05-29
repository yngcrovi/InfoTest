"""Блок 2: генерация углов и идей (инфоповод → угол → оффер)."""
from __future__ import annotations

from typing import Any

from ..llm import chat

SYSTEM = """Ты — креативный маркетолог-арбитражник. По инфоповодам генерируешь
рекламные углы под оффер. Каждая идея = связка «инфоповод → угол → оффер».
Тип креатива (ровно один): новостной | эмоциональный | разоблачение | личная история.
Приоритет тестирования: A (топ) | B | C.
Целевая боль — конкретная боль аудитории, которую цепляет угол.
Формулировки на языке {out_lang}. Верни строго JSON:
{{"angles": [{{"inforeason_id": "IPxx", "angle": "...", "offer_link": "...",
"pain": "...", "creative_type": "...", "priority": "A|B|C"}}]}}"""

USER_TMPL = """GEO: {geo_name}. Оффер: {offer}
Сгенерируй {n} разнообразных идей-углов. Привязывай каждую к одному из инфоповодов
по его id. Делай углы цепляющими (FOMO, интрига, страх потери, возможность).
Инфоповоды:
{inforeasons}"""


def run(
    inforeasons: list[dict],
    geo: dict,
    offer: str,
    n: int,
    out_lang: str,
    models: dict,
) -> list[dict[str, Any]]:
    listing = "\n".join(
        f"{ir['id']} [{ir['category']}/{ir['trigger']}] {ir['title']} — {ir['description']}"
        for ir in inforeasons
    )
    system = SYSTEM.format(out_lang=out_lang)
    user = USER_TMPL.format(geo_name=geo["name"], offer=offer, n=n, inforeasons=listing)
    data, _ = chat(models, system, user, temperature=0.85, max_tokens=10000)
    items = data.get("angles", []) if isinstance(data, dict) else data
    valid_ids = {ir["id"] for ir in inforeasons}
    out = []
    for idx, it in enumerate(items, 1):
        ipid = it.get("inforeason_id", "")
        if ipid not in valid_ids:
            ipid = inforeasons[0]["id"] if inforeasons else ""
        out.append(
            {
                "id": f"A{idx:02d}",
                "inforeason_id": ipid,
                "angle": it.get("angle", "").strip(),
                "offer_link": it.get("offer_link", "").strip(),
                "pain": it.get("pain", "").strip(),
                "creative_type": it.get("creative_type", "").strip(),
                "priority": (it.get("priority", "C") or "C").strip().upper()[:1],
            }
        )
    return [x for x in out if x["angle"]]
