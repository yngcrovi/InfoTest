"""Рендер выпуска в Markdown / HTML по шаблону ТЗ (6 блоков + фидбэк)."""
from __future__ import annotations

import html as _html
from collections import defaultdict


def _esc(s: str) -> str:
    return (s or "").replace("|", "\\|").replace("\n", " ").strip()


def _h(s: str) -> str:
    """Экранирование для HTML."""
    return _html.escape((s or "").strip())


def render_markdown(issue: dict, feedback: list[dict] | None = None) -> str:
    g = issue["geo"]
    L: list[str] = []
    L.append(f"# 📡 Мониторинг инфоповодов — {g['name']} ({g['code']})")
    L.append("")
    L.append(f"- **Дата генерации:** {issue['date']}")
    L.append(f"- **Период покрытия:** последние {issue['coverage_days']} дней")
    L.append(f"- **Ответственный тимлид:** {g.get('teamlead','—')}")
    if issue.get("prev_issue"):
        L.append(f"- **Предыдущий выпуск:** `{issue['prev_issue']}`")
    L.append(f"- **Сырьё:** {issue['raw_count']} новостей · модели по этапам ниже")
    L.append("")

    # Блок обратной связи
    if feedback:
        L.append("## 🔁 Что из прошлого зашло")
        L.append("| Инфоповод/идея | Результат | Заметка |")
        L.append("|---|---|---|")
        for f in feedback:
            L.append(
                f"| {_esc(f.get('label',''))} | {_esc(f.get('result',''))} | {_esc(f.get('note',''))} |"
            )
        L.append("")

    # Блок 1
    L.append("## Блок 1. Сырые инфоповоды")
    L.append("| ID | Заголовок | Источник | Тип | Дата | Категория | Триггер | Срок | Описание |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for ir in issue["inforeasons"]:
        link = f"[{_esc(ir['source'])}]({ir['link']})" if ir.get("link") else _esc(ir["source"])
        L.append(
            f"| {ir['id']} | {_esc(ir['title'])} | {link} | {_esc(ir['source_type'])} | "
            f"{ir['date']} | {_esc(ir['category'])} | {_esc(ir['trigger'])} | "
            f"{_esc(ir['urgency'])} | {_esc(ir['description'])} |"
        )
    L.append("")

    # Блок 2
    L.append("## Блок 2. Углы и идеи")
    L.append("| ID | Инфоповод | Угол | Связь с оффером | Боль | Тип креатива | Приоритет |")
    L.append("|---|---|---|---|---|---|---|")
    for a in issue["angles"]:
        L.append(
            f"| {a['id']} | {a['inforeason_id']} | {_esc(a['angle'])} | "
            f"{_esc(a['offer_link'])} | {_esc(a['pain'])} | {_esc(a['creative_type'])} | "
            f"{a['priority']} |"
        )
    L.append("")

    # Блок 3 — сгруппировано по идеям
    L.append("## Блок 3. Заголовки")
    by_angle: dict[str, list[dict]] = defaultdict(list)
    for h in issue["headlines"]:
        by_angle[h["angle_id"]].append(h)
    angle_text = {a["id"]: a["angle"] for a in issue["angles"]}
    for aid in sorted(by_angle):
        L.append(f"**{aid}** — {_esc(angle_text.get(aid,''))}")
        L.append("")
        L.append("| Заголовок | Формат | Длина |")
        L.append("|---|---|---|")
        for h in by_angle[aid]:
            L.append(f"| {_esc(h['text'])} | {_esc(h['format'])} | {h['length']} |")
        L.append("")

    # Блок 4
    L.append("## Блок 4. Рекомендации к тесту (топ-идеи)")
    h_by_angle = by_angle
    for i, t in enumerate(issue["recommendations"], 1):
        aid = t["angle_id"]
        L.append(
            f"### {i}. {aid} — {_esc(angle_text.get(aid,''))}"
        )
        L.append(
            f"- Обоснование: {_esc(t['rationale'])}"
        )
        L.append(
            f"- Свежесть: {t['freshness']} · Сила триггера: {t['trigger_strength']} · "
            f"Соответствие офферу: {t['offer_fit']}"
        )
        tops = h_by_angle.get(aid, [])[:3]
        if tops:
            L.append("- Заголовки на тест:")
            for h in tops:
                L.append(f"  - {_esc(h['text'])}  *({_esc(h['format'])})*")
        L.append("")

    # Блок 5
    L.append("## Блок 5. Риски по топу")
    L.append("| Инфоповод | Юр. | Бан платформы | Негатив | Репутация | Протухание | Заметка |")
    L.append("|---|---|---|---|---|---|---|")
    ir_title = {ir["id"]: ir["title"] for ir in issue["inforeasons"]}
    for r in issue["risks"]:
        L.append(
            f"| {r['inforeason_id']}: {_esc(ir_title.get(r['inforeason_id'],''))} | "
            f"{_esc(r['legal'])} | {_esc(r['platform_ban'])} | {_esc(r['audience_negative'])} | "
            f"{_esc(r['reputation'])} | {_esc(r['expiry'])} | {_esc(r['note'])} |"
        )
    L.append("")

    # Блок 6 — срочность
    L.append("## Блок 6. Срочность")
    urgent, later = [], []
    for ir in issue["inforeasons"]:
        u = ir["urgency"].lower()
        (urgent if ("сроч" in u or "24" in u or "48" in u) else later).append(ir)
    L.append("### 🔥 Срочно (тест в 48 часов)")
    for ir in urgent:
        L.append(f"- {ir['id']} — {_esc(ir['title'])} ({_esc(ir['trigger'])})")
    if not urgent:
        L.append("- —")
    L.append("")
    L.append("### ⏳ Можно позже / вечная тема")
    for ir in later:
        L.append(f"- {ir['id']} — {_esc(ir['title'])} ({_esc(ir['trigger'])})")
    if not later:
        L.append("- —")
    L.append("")
    L.append("---")
    L.append(f"*Модели: {issue.get('models_used','')}. Сгенерировано автоматически.*")
    return "\n".join(L)


def build_sheet_tabs(issue: dict, feedback: list[dict] | None = None) -> list[tuple[str, list[list]]]:
    """Готовит вкладки Google-таблицы: [(название_вкладки, строки)].
    Строки — 2D-массив (первая строка = шапка столбцов)."""
    g = issue["geo"]
    angle_by_id = {a["id"]: a for a in issue["angles"]}
    ir_title = {ir["id"]: ir["title"] for ir in issue["inforeasons"]}
    by_angle: dict[str, list[dict]] = defaultdict(list)
    for hl in issue["headlines"]:
        by_angle[hl["angle_id"]].append(hl)

    tabs: list[tuple[str, list[list]]] = []

    # Сводка
    tabs.append(("Сводка", [
        ["Параметр", "Значение"],
        ["GEO", f"{g['name']} ({g['code']})"],
        ["Дата генерации", issue["date"]],
        ["Период покрытия, дней", issue["coverage_days"]],
        ["Ответственный тимлид", g.get("teamlead", "—")],
        ["Сырьё (новостей)", issue["raw_count"]],
        ["Инфоповодов", len(issue["inforeasons"])],
        ["Углов", len(issue["angles"])],
        ["Заголовков", len(issue["headlines"])],
        ["Модели", issue.get("models_used", "")],
    ]))

    if feedback:
        tabs.append(("Что зашло", [["Инфоповод/идея", "Результат", "Заметка"]]
                     + [[f.get("label", ""), f.get("result", ""), f.get("note", "")] for f in feedback]))

    # Блок 1
    tabs.append(("Инфоповоды", [
        ["ID", "Заголовок", "Источник", "Тип", "Дата", "Категория", "Триггер", "Срок", "Описание", "Ссылка"]]
        + [[ir["id"], ir["title"], ir["source"], ir["source_type"], ir["date"], ir["category"],
            ir["trigger"], ir["urgency"], ir["description"], ir["link"]] for ir in issue["inforeasons"]]))

    # Блок 2
    tabs.append(("Углы", [
        ["ID", "Инфоповод", "Угол", "Связь с оффером", "Боль", "Тип креатива", "Приоритет"]]
        + [[a["id"], a["inforeason_id"], a["angle"], a["offer_link"], a["pain"],
            a["creative_type"], a["priority"]] for a in issue["angles"]]))

    # Блок 3
    head_rows = [["Идея", "Угол", "Заголовок", "Формат", "Длина"]]
    for aid in sorted(by_angle):
        for hl in by_angle[aid]:
            head_rows.append([aid, angle_by_id.get(aid, {}).get("angle", ""),
                              hl["text"], hl["format"], hl["length"]])
    tabs.append(("Заголовки", head_rows))

    # Блок 4
    rec_rows = [["#", "Идея", "Угол", "Обоснование", "Свежесть", "Триггер", "Оффер",
                 "Заголовок 1", "Заголовок 2", "Заголовок 3"]]
    for i, t in enumerate(issue["recommendations"], 1):
        aid = t["angle_id"]
        tops = [hl["text"] for hl in by_angle.get(aid, [])[:3]]
        tops += [""] * (3 - len(tops))
        rec_rows.append([i, aid, angle_by_id.get(aid, {}).get("angle", ""), t["rationale"],
                         t["freshness"], t["trigger_strength"], t["offer_fit"], *tops])
    tabs.append(("Рекомендации", rec_rows))

    # Блок 5
    tabs.append(("Риски", [
        ["Инфоповод", "Заголовок", "Юр.", "Бан платформы", "Негатив", "Репутация", "Протухание", "Заметка"]]
        + [[r["inforeason_id"], ir_title.get(r["inforeason_id"], ""), r["legal"], r["platform_ban"],
            r["audience_negative"], r["reputation"], r["expiry"], r["note"]] for r in issue["risks"]]))

    # Блок 6
    urg_rows = [["Срочность", "ID", "Заголовок", "Триггер"]]
    for ir in issue["inforeasons"]:
        u = ir["urgency"].lower()
        mark = "🔥 Срочно" if ("сроч" in u or "24" in u or "48" in u) else "⏳ Позже"
        urg_rows.append([mark, ir["id"], ir["title"], ir["trigger"]])
    tabs.append(("Срочность", urg_rows))

    return tabs


def render_html(issue: dict, feedback: list[dict] | None = None) -> str:
    """HTML-версия выпуска — Google Drive конвертирует её в Google-документ
    с сохранением таблиц/заголовков."""
    g = issue["geo"]
    by_angle: dict[str, list[dict]] = defaultdict(list)
    for hl in issue["headlines"]:
        by_angle[hl["angle_id"]].append(hl)
    angle_text = {a["id"]: a["angle"] for a in issue["angles"]}
    ir_title = {ir["id"]: ir["title"] for ir in issue["inforeasons"]}

    P: list[str] = []
    P.append("<!doctype html><html><head><meta charset='utf-8'>")
    P.append("<style>body{font-family:Arial,sans-serif;font-size:11pt}"
             "table{border-collapse:collapse;width:100%}"
             "td,th{border:1px solid #999;padding:4px;vertical-align:top;font-size:10pt}"
             "th{background:#f0f0f0}h1{font-size:18pt}h2{font-size:14pt;margin-top:18px}</style>")
    P.append("</head><body>")
    P.append(f"<h1>📡 Мониторинг инфоповодов — {_h(g['name'])} ({_h(g['code'])})</h1>")
    P.append("<p>"
             f"<b>Дата:</b> {_h(issue['date'])} · "
             f"<b>Период:</b> {issue['coverage_days']} дн · "
             f"<b>Тимлид:</b> {_h(g.get('teamlead','—'))} · "
             f"<b>Сырьё:</b> {issue['raw_count']} новостей</p>")

    def table(headers: list[str], rows: list[list[str]]) -> None:
        P.append("<table><tr>" + "".join(f"<th>{_h(x)}</th>" for x in headers) + "</tr>")
        for row in rows:
            P.append("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>")
        P.append("</table>")

    if feedback:
        P.append("<h2>🔁 Что из прошлого зашло</h2>")
        table(["Инфоповод/идея", "Результат", "Заметка"],
              [[_h(f.get("label","")), _h(f.get("result","")), _h(f.get("note",""))]
               for f in feedback])

    P.append("<h2>Блок 1. Сырые инфоповоды</h2>")
    table(["ID", "Заголовок", "Источник", "Тип", "Дата", "Категория", "Триггер", "Срок", "Описание"],
          [[ir["id"],
            (f"<a href='{_h(ir['link'])}'>{_h(ir['title'])}</a>" if ir.get("link") else _h(ir["title"])),
            _h(ir["source"]), _h(ir["source_type"]), _h(ir["date"]), _h(ir["category"]),
            _h(ir["trigger"]), _h(ir["urgency"]), _h(ir["description"])]
           for ir in issue["inforeasons"]])

    P.append("<h2>Блок 2. Углы и идеи</h2>")
    table(["ID", "Инфоповод", "Угол", "Связь с оффером", "Боль", "Тип", "Приоритет"],
          [[a["id"], a["inforeason_id"], _h(a["angle"]), _h(a["offer_link"]),
            _h(a["pain"]), _h(a["creative_type"]), _h(a["priority"])]
           for a in issue["angles"]])

    P.append("<h2>Блок 3. Заголовки</h2>")
    for aid in sorted(by_angle):
        P.append(f"<p><b>{_h(aid)}</b> — {_h(angle_text.get(aid,''))}</p>")
        table(["Заголовок", "Формат", "Длина"],
              [[_h(hl["text"]), _h(hl["format"]), str(hl["length"])] for hl in by_angle[aid]])

    P.append("<h2>Блок 4. Рекомендации к тесту</h2>")
    for i, t in enumerate(issue["recommendations"], 1):
        aid = t["angle_id"]
        P.append(f"<p><b>{i}. {_h(aid)}</b> — {_h(angle_text.get(aid,''))}<br>")
        P.append(f"<i>Обоснование:</i> {_h(t['rationale'])}<br>")
        P.append(f"Свежесть: {_h(t['freshness'])} · Триггер: {_h(t['trigger_strength'])} · "
                 f"Оффер: {_h(t['offer_fit'])}</p>")
        tops = by_angle.get(aid, [])[:3]
        if tops:
            P.append("<ul>" + "".join(f"<li>{_h(hl['text'])} <i>({_h(hl['format'])})</i></li>"
                                      for hl in tops) + "</ul>")

    P.append("<h2>Блок 5. Риски по топу</h2>")
    table(["Инфоповод", "Юр.", "Бан", "Негатив", "Репутация", "Протухание", "Заметка"],
          [[f"{r['inforeason_id']}: {_h(ir_title.get(r['inforeason_id'],''))}",
            _h(r["legal"]), _h(r["platform_ban"]), _h(r["audience_negative"]),
            _h(r["reputation"]), _h(r["expiry"]), _h(r["note"])]
           for r in issue["risks"]])

    P.append("<h2>Блок 6. Срочность</h2>")
    urgent, later = [], []
    for ir in issue["inforeasons"]:
        u = ir["urgency"].lower()
        (urgent if ("сроч" in u or "24" in u or "48" in u) else later).append(ir)
    P.append("<p>🔥 <b>Срочно (48ч):</b></p><ul>"
             + ("".join(f"<li>{ir['id']} — {_h(ir['title'])}</li>" for ir in urgent) or "<li>—</li>")
             + "</ul>")
    P.append("<p>⏳ <b>Можно позже / вечная тема:</b></p><ul>"
             + "".join(f"<li>{ir['id']} — {_h(ir['title'])}</li>" for ir in later) + "</ul>")
    P.append(f"<hr><p><i>Модели: {_h(issue.get('models_used',''))}. "
             "Сгенерировано автоматически.</i></p>")
    P.append("</body></html>")
    return "\n".join(P)
