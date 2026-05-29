"""Блок 5: оценка рисков по инфоповодам из топа."""
from __future__ import annotations

from typing import Any

from ..llm import chat

SYSTEM = """Ты — комплаенс/риск-менеджер в арбитраже трафика. Оцениваешь риски
рекламных инфоповодов. По каждому дай оценку (низкий|средний|высокий) и короткий
комментарий на языке {out_lang}. Поля: legal (юр. риски), platform_ban (риск бана
платформой Meta/Google), audience_negative (негатив аудитории), reputation
(репутационный), expiry (срок протухания: "24-48ч"|"неделя"|"месяц+").
Верни строго JSON: {{"risks": [{{"inforeason_id": "IPxx", "legal": "...",
"platform_ban": "...", "audience_negative": "...", "reputation": "...",
"expiry": "...", "note": "..."}}]}}"""

USER_TMPL = """Оцени риски по этим инфоповодам (на каждый — отдельная запись):
{inforeasons}"""


def run(
    inforeasons: list[dict],
    out_lang: str,
    models: dict,
) -> list[dict[str, Any]]:
    if not inforeasons:
        return []
    listing = "\n".join(
        f"{ir['id']} [{ir['category']}/{ir['trigger']}] {ir['title']} — {ir['description']}"
        for ir in inforeasons
    )
    system = SYSTEM.format(out_lang=out_lang)
    user = USER_TMPL.format(inforeasons=listing)
    data, _ = chat(models, system, user, temperature=0.3, max_tokens=5000)
    items = data.get("risks", []) if isinstance(data, dict) else data
    by_id = {}
    for it in items:
        ipid = it.get("inforeason_id", "")
        by_id[ipid] = {
            "inforeason_id": ipid,
            "legal": it.get("legal", "").strip(),
            "platform_ban": it.get("platform_ban", "").strip(),
            "audience_negative": it.get("audience_negative", "").strip(),
            "reputation": it.get("reputation", "").strip(),
            "expiry": it.get("expiry", "").strip(),
            "note": it.get("note", "").strip(),
        }
    return [by_id[ir["id"]] for ir in inforeasons if ir["id"] in by_id]
