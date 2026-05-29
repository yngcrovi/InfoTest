"""Хранение выпусков и обратной связи (JSON-файлы)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def issues_dir(root: Path) -> Path:
    d = root / "data" / "issues"
    d.mkdir(parents=True, exist_ok=True)
    return d


def feedback_path(root: Path) -> Path:
    d = root / "data" / "feedback"
    d.mkdir(parents=True, exist_ok=True)
    return d / "feedback.json"


def save_issue(root: Path, geo_code: str, date: str, issue: dict[str, Any]) -> Path:
    path = issues_dir(root) / f"{geo_code}_{date}.json"
    path.write_text(json.dumps(issue, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def previous_issue(root: Path, geo_code: str, before_date: str) -> dict | None:
    files = sorted(issues_dir(root).glob(f"{geo_code}_*.json"))
    prev = [f for f in files if f.stem.split("_", 1)[1] < before_date]
    if not prev:
        return None
    return json.loads(prev[-1].read_text(encoding="utf-8"))


def load_feedback(root: Path, geo_code: str) -> list[dict]:
    path = feedback_path(root)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [f for f in data if f.get("geo") == geo_code]
