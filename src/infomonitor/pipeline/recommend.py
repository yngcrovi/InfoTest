"""Блок 4: выбор топ-N идей в тест с обоснованием."""
from __future__ import annotations

from typing import Any

from ..llm import chat

SYSTEM = """Ты — тимлид медиабаинга. Из списка идей выбираешь топ-{n} на тест.
Критерии: свежесть инфоповода, сила триггера, соответствие офферу.
Обоснование — 1-2 предложения на языке {out_lang}, по делу.
Верни строго JSON: {{"top": [{{"angle_id": "Axx", "rationale": "...",
"freshness": "высокая|средняя|низкая", "trigger_strength": "высокая|средняя|низкая",
"offer_fit": "высокий|средний|низкий"}}]}}"""

USER_TMPL = """Оффер: {offer}
Выбери топ-{n} идей. Идеи с привязкой к инфоповодам:
{angles}"""


def run(
    angles: list[dict],
    inforeasons: list[dict],
    offer: str,
    n: int,
    out_lang: str,
    models: dict,
) -> list[dict[str, Any]]:
    ir_by_id = {ir["id"]: ir for ir in inforeasons}
    lines = []
    for a in angles:
        ir = ir_by_id.get(a["inforeason_id"], {})
        lines.append(
            f"{a['id']} (приоритет {a['priority']}, тип {a['creative_type']}): {a['angle']} "
            f"← инфоповод [{ir.get('trigger','')}/{ir.get('urgency','')}] {ir.get('title','')}"
        )
    system = SYSTEM.format(n=n, out_lang=out_lang)
    user = USER_TMPL.format(offer=offer, n=n, angles="\n".join(lines))
    data, _ = chat(models, system, user, temperature=0.3, max_tokens=4000)
    items = data.get("top", []) if isinstance(data, dict) else data
    valid = {a["id"] for a in angles}
    out = []
    for it in items:
        aid = it.get("angle_id", "")
        if aid not in valid:
            continue
        out.append(
            {
                "angle_id": aid,
                "rationale": it.get("rationale", "").strip(),
                "freshness": it.get("freshness", "").strip(),
                "trigger_strength": it.get("trigger_strength", "").strip(),
                "offer_fit": it.get("offer_fit", "").strip(),
            }
        )
    return out[:n]
