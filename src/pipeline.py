"""The pipeline in two steps, shared by the command line (main.py) and the review UI (app.py)."""
import os
from pathlib import Path

import pandas as pd

from src.creatives import creative_report
from src.metrics import compute_kpis
from src.narrative import generate_insights
from src.validate import validate

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path = ROOT / ".env") -> None:
    """Minimal .env reader (KEY=value lines), so the API key never lives in code or config."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def check(frames: dict, week: str, cfg: dict) -> tuple[list[dict], bool]:
    """Step 1: data-quality issues, and whether any of them blocks the run."""
    issues = validate(frames, week, cfg["spend_tolerance"])
    return issues, any(i["level"] == "blocking" for i in issues)


def analyse(frames: dict, week: str, cfg: dict, issues: list[dict]) -> dict:
    """Step 2: KPIs, creatives and insights -> the context the renderer needs."""
    kpis = compute_kpis(frames, week, cfg)
    creatives = creative_report(frames, week, cfg["min_purchases_for_reporting"])
    insights = generate_insights(kpis, issues, creatives, cfg)
    return {"cfg": cfg, "kpis": kpis, "creatives": creatives, "insights": insights, "issues": issues}


def available_weeks(frames: dict) -> list[str]:
    """ISO weeks with Meta data, newest first (for the week selector)."""
    if "date" not in frames["meta"].columns:
        return []
    iso = pd.to_datetime(frames["meta"]["date"]).dt.isocalendar()
    weeks = {f"{y}-W{w:02d}" for y, w in zip(iso["year"], iso["week"])}
    return sorted(weeks, reverse=True)
