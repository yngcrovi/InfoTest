"""Блок 1: классификация сырых статей в инфоповоды + извлечение триггеров."""
from __future__ import annotations

from typing import Any

from ..llm import chat
from ..sources import Article

SYSTEM = """Ты — аналитик инфоповодов для маркетинга под конкретный GEO.
Тебе дают список сырых новостных заголовков. Отбери самые сильные инфоповоды,
которые можно связать с деньгами, кризисом, возможностью, страхом или гипердоверием.
Отсекай спорт/погоду/нейтральное, если в них нет маркетингового потенциала.
Категории: экономика | политика | соцсети | селеба | скандал | банки-налоги | страхи.
Эмоциональный триггер (ровно один): деньги | кризис | возможность | страх | доверие.
Срок актуальности: "срочно 24-48ч" | "неделя" | "более".
Тип источника оцени по названию: топовое СМИ | локальный таблоид | соцсеть | форум.
Описание — 2-3 предложения, на языке {out_lang}.
Верни строго JSON-объект вида:
{{"inforeasons": [{{"title": "...", "category": "...", "description": "...",
"trigger": "...", "urgency": "...", "source_type": "...", "source_index": <номер из входа>}}]}}"""

USER_TMPL = """GEO: {geo_name}. Оффер: {offer}
Нужно отобрать {n} лучших инфоповодов из списка ниже.
Список новостей (индекс | источник | дата | заголовок):
{articles}"""


def run(
    articles: list[Article],
    geo: dict,
    offer: str,
    n: int,
    out_lang: str,
    models: dict,
) -> list[dict[str, Any]]:
    listing = "\n".join(
        f"{i} | {a.source} | {a.published} | {a.title}" for i, a in enumerate(articles)
    )
    system = SYSTEM.format(out_lang=out_lang)
    user = USER_TMPL.format(
        geo_name=geo["name"], offer=offer, n=n, articles=listing
    )
    data, used = chat(models, system, user, temperature=0.4, max_tokens=8000)
    items = data.get("inforeasons", []) if isinstance(data, dict) else data
    out = []
    for idx, it in enumerate(items, 1):
        si = it.get("source_index")
        art = articles[si] if isinstance(si, int) and 0 <= si < len(articles) else None
        out.append(
            {
                "id": f"IP{idx:02d}",
                "title": it.get("title", "").strip(),
                "category": it.get("category", "").strip(),
                "description": it.get("description", "").strip(),
                "trigger": it.get("trigger", "").strip(),
                "urgency": it.get("urgency", "").strip(),
                "source_type": it.get("source_type", "").strip(),
                "source": art.source if art else "",
                "link": art.link if art else "",
                "date": art.published if art else "",
            }
        )
    return [x for x in out if x["title"]]
