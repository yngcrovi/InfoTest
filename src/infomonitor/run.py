"""Оркестратор пайплайна: парсинг → классификация → углы → заголовки → топ → риски → отчёт."""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import time
from pathlib import Path

from . import storage
from .config import load_config
from .pipeline import angles, classify, headlines, recommend, risks
from .report import build_sheet_tabs, render_markdown
from .sources import fetch_geo, fetch_x


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


class _Timer:
    def __init__(self) -> None:
        self.t = time.monotonic()

    def lap(self) -> float:
        now = time.monotonic()
        dt_ = now - self.t
        self.t = now
        return dt_


def run_geo(cfg: dict, geo: dict, today: str) -> dict:
    root: Path = cfg["_root"]
    m = cfg["models"]
    t = cfg["targets"]
    c = geo["code"]
    tm = _Timer()

    _log(f"[{c}] 1/6 парсинг новостей…")
    arts = fetch_geo(geo, cfg["topics"], cfg["coverage_days"], cfg["max_articles_per_geo"])
    # доп.источник: X/Twitter (если включён и есть токен)
    xcfg = cfg.get("sources", {}).get("x", {})
    if xcfg.get("enabled"):
        bearer = os.environ.get("X_BEARER_TOKEN", "").strip()
        if not bearer:
            _log(f"[{c}]   ⚠️ X включён, но нет X_BEARER_TOKEN в .env — пропуск")
        else:
            xs = fetch_x(geo, cfg["topics"], cfg["coverage_days"],
                         xcfg.get("max_results", 25), bearer, xcfg.get("min_likes", 0))
            arts += xs
            _log(f"[{c}]   + X/Twitter: {len(xs)} твитов")
    _log(f"[{c}]   собрано {len(arts)} материалов ({tm.lap():.0f}с)")
    if not arts:
        _log(f"[{c}] нет новостей — пропуск")
        return {}

    _log(f"[{c}] 2/6 классификация инфоповодов…")
    inforeasons = classify.run(
        arts, geo, cfg["offer"], t["inforeasons"], cfg["output_lang"], m["classify"]
    )
    _log(f"[{c}]   инфоповодов: {len(inforeasons)} ({tm.lap():.0f}с)")

    _log(f"[{c}] 3/6 генерация углов…")
    angle_list = angles.run(
        inforeasons, geo, cfg["offer"], t["angles"], cfg["output_lang"], m["angles"]
    )
    _log(f"[{c}]   углов: {len(angle_list)} ({tm.lap():.0f}с)")

    _log(f"[{c}] 4/6 генерация заголовков…")
    head_list = headlines.run(
        angle_list, geo, cfg["offer"], t["headlines_per_idea"], m["headlines"]
    )
    _log(f"[{c}]   заголовков: {len(head_list)} ({tm.lap():.0f}с)")

    _log(f"[{c}] 5/6 топ-идеи в тест…")
    recs = recommend.run(
        angle_list, inforeasons, cfg["offer"], t["top_ideas"], cfg["output_lang"], m["recommend"]
    )
    _log(f"[{c}]   топ: {len(recs)} ({tm.lap():.0f}с)")

    _log(f"[{c}] 6/6 оценка рисков по топу…")
    top_ir_ids = {
        next((a["inforeason_id"] for a in angle_list if a["id"] == r["angle_id"]), None)
        for r in recs
    }
    top_irs = [ir for ir in inforeasons if ir["id"] in top_ir_ids]
    risk_list = risks.run(top_irs, cfg["output_lang"], m["risks"])
    _log(f"[{c}]   рисков: {len(risk_list)} ({tm.lap():.0f}с)")

    prev = storage.previous_issue(root, geo["code"], today)
    issue = {
        "geo": geo,
        "date": today,
        "coverage_days": cfg["coverage_days"],
        "raw_count": len(arts),
        "prev_issue": f"{geo['code']}_{prev['date']}.json" if prev else "",
        "inforeasons": inforeasons,
        "angles": angle_list,
        "headlines": head_list,
        "recommendations": recs,
        "risks": risk_list,
        "models_used": ", ".join(
            sorted({m[s]["primary"] for s in ("classify", "angles", "headlines", "risks", "recommend")})
        ),
    }
    storage.save_issue(root, geo["code"], today, issue)
    fb = storage.load_feedback(root, geo["code"])
    md = render_markdown(issue, fb)
    out_dir = root / "data" / "issues"
    md_path = out_dir / f"{geo['code']}_{today}.md"
    md_path.write_text(md, encoding="utf-8")
    _log(f"[{c}] ✅ отчёт: {md_path}")
    issue["_md_path"] = str(md_path)

    _deliver(cfg, issue, fb, md_path)
    return issue


def _deliver(cfg: dict, issue: dict, feedback: list[dict], md_path: Path) -> None:
    """Доставка выпуска: Google Doc (если включён) + Telegram (если включён)."""
    d = cfg.get("delivery", {})
    c = issue["geo"]["code"]
    doc_url = ""

    gd = d.get("google_docs", {})
    if gd.get("enabled"):
        creds = os.environ.get("GOOGLE_SA_PATH", "").strip()
        if not creds:
            _log(f"[{c}] ⚠️ google_docs включён, но нет GOOGLE_SA_PATH в .env")
        else:
            try:
                from .gdocs import create_sheet

                tabs = build_sheet_tabs(issue, feedback)
                title = f"Инфоповоды {issue['geo']['name']} {issue['date']}"
                # дерево папок: Инфоповоды / GEO / YYYY-MM
                folder_path = ["Инфоповоды", c, issue["date"][:7]]
                doc_url = create_sheet(creds, title, tabs, folder_path=folder_path)
                _log(f"[{c}] 📊 Google Sheet: {doc_url}")
            except Exception as e:  # noqa: BLE001
                _log(f"[{c}] ⚠️ Google Sheet не создан: {e}")

    tg = d.get("telegram", {})
    if tg.get("enabled"):
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if not (token and chat):
            _log(f"[{c}] ⚠️ telegram включён, но нет TELEGRAM_BOT_TOKEN/CHAT_ID в .env")
        else:
            try:
                from .deliver import send_telegram

                send_telegram(token, chat, issue, md_path, doc_url=doc_url)
                _log(f"[{c}] 📲 отправлено в Telegram")
            except Exception as e:  # noqa: BLE001
                _log(f"[{c}] ⚠️ Telegram не доставлен: {e}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AI-мониторинг инфоповодов под GEO")
    ap.add_argument("--config", default=None, help="путь к config.yaml")
    ap.add_argument("--geo", action="append", help="код GEO (можно несколько); по умолчанию все")
    ap.add_argument("--date", default=None, help="дата выпуска YYYY-MM-DD (по умолчанию сегодня)")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    today = args.date or dt.date.today().isoformat()
    geos = cfg["geos"]
    if args.geo:
        want = {g.upper() for g in args.geo}
        geos = [g for g in geos if g["code"].upper() in want]
        if not geos:
            _log(f"GEO не найдены: {args.geo}")
            return 1

    paths = []
    for geo in geos:
        try:
            issue = run_geo(cfg, geo, today)
            if issue.get("_md_path"):
                paths.append(issue["_md_path"])
        except Exception as e:  # noqa: BLE001
            _log(f"[{geo['code']}] ОШИБКА: {e}")
    _log("\nГотовые выпуски:")
    for p in paths:
        _log(f"  {p}")
    return 0 if paths else 1


if __name__ == "__main__":
    raise SystemExit(main())
