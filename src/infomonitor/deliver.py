"""Доставка готового выпуска: Telegram (+ ссылка на Google Doc, если есть)."""
from __future__ import annotations

from pathlib import Path

import requests

TG_API = "https://api.telegram.org/bot{token}/{method}"


def _summary_text(issue: dict, doc_url: str = "") -> str:
    """Короткая сводка для сообщения (Telegram лимит 4096 символов)."""
    g = issue["geo"]
    angle_by_id = {a["id"]: a for a in issue["angles"]}
    lines = [
        f"📡 *Инфоповоды {g['name']} ({g['code']})* — {issue['date']}",
        f"Период: {issue['coverage_days']} дн · сырьё: {issue['raw_count']} новостей",
        f"Инфоповодов: {len(issue['inforeasons'])} · углов: {len(issue['angles'])} "
        f"· заголовков: {len(issue['headlines'])}",
        "",
        "*Топ-идеи в тест:*",
    ]
    for i, r in enumerate(issue["recommendations"], 1):
        a = angle_by_id.get(r["angle_id"], {})
        angle = (a.get("angle", "")[:140]).strip()
        lines.append(f"{i}. {angle}")
    if doc_url:
        lines += ["", f"📊 Полная таблица: {doc_url}"]
    else:
        lines += ["", "📄 Полный выпуск — в прикреплённом файле."]
    text = "\n".join(lines)
    return text[:4090]


def send_telegram(
    token: str,
    chat_id: str,
    issue: dict,
    md_path: str | Path,
    doc_url: str = "",
    timeout: int = 60,
) -> None:
    """Доставка в Telegram. Уведомление приходит ВСЕГДА:
    1) текстовая сводка (с ссылкой на Google Doc, если она есть);
    2) полный отчёт .md файлом как бэкап (даже если Google Doc создан) —
       чтобы тимлид видел контент, не открывая документ.
    Если падает один из шагов — пробуем второй и только потом сообщаем об ошибке.
    """
    errors: list[str] = []

    # 1) текстовая сводка
    try:
        r = requests.post(
            TG_API.format(token=token, method="sendMessage"),
            json={
                "chat_id": chat_id,
                "text": _summary_text(issue, doc_url),
                "parse_mode": "Markdown",
                "disable_web_page_preview": True,
            },
            timeout=timeout,
        )
        if not r.ok:
            errors.append(f"sendMessage {r.status_code}: {r.text[:150]}")
    except requests.RequestException as e:
        errors.append(f"sendMessage: {e}")

    # 2) полный отчёт файлом (всегда — как бэкап к ссылке)
    try:
        md_path = Path(md_path)
        cap = f"Выпуск {issue['geo']['code']} {issue['date']}"
        with md_path.open("rb") as f:
            r2 = requests.post(
                TG_API.format(token=token, method="sendDocument"),
                data={"chat_id": chat_id, "caption": cap},
                files={"document": (md_path.name, f, "text/markdown")},
                timeout=timeout,
            )
        if not r2.ok:
            errors.append(f"sendDocument {r2.status_code}: {r2.text[:150]}")
    except (requests.RequestException, OSError) as e:
        errors.append(f"sendDocument: {e}")

    if errors:
        raise RuntimeError("Telegram: " + " | ".join(errors))
