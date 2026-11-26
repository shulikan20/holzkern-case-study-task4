"""Human review: apply the CMO's approve / edit / reject decisions and record them as data.

Only text can be edited. metric_keys stay as they are, so every number in the final report still comes
from the Python calculation. If a number is wrong, the data or the formula is fixed and the report rebuilt.
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

TEXT_FIELDS = ["observation", "possible_explanation", "suggested_action"]
DECISIONS = ["approved", "edited", "rejected"]


def edit_problem(text: str) -> str | None:
    """Edited text follows the same rule as the LLM: no digits; values are inserted from the data."""
    if not text.strip():
        return "Text cannot be empty."
    if re.search(r"\d", text):
        return "Please describe numbers in words; the exact values are inserted from the data."
    return None


def apply_review(insights: dict, decisions: dict[int, dict], takeaway: str | None = None,
                 action_order: list[int] | None = None, cmo_comment: str = "") -> dict:
    """decisions: {item index: {"decision": approved|edited|rejected, "edited": {field: text}}}.
    Items without a decision are left out (nothing reaches the CMO's e-mail unreviewed).
    action_order: original item indices in the order the CMO wants the recommended actions."""
    kept, position = [], {}
    for i, item in enumerate(insights["items"]):
        d = decisions.get(i) or {}
        if d.get("decision") == "approved":
            kept.append(dict(item))
        elif d.get("decision") == "edited":
            edited = {f: d["edited"].get(f, item[f]).strip() for f in TEXT_FIELDS}
            kept.append({**item, **edited, "metric_keys": item["metric_keys"]})
        else:
            continue
        position[i] = len(kept) - 1
    order = [position[i] for i in (action_order or range(len(insights["items"]))) if i in position]
    return {**insights, "items": kept, "takeaway": (takeaway or insights["takeaway"]).strip(),
            "action_order": order, "cmo_comment": cmo_comment.strip(), "reviewed": True}


def review_record(week: str, insights: dict, decisions: dict[int, dict], takeaway: str,
                  action_order: list[int], cmo_comment: str) -> dict:
    """What the CMO decided, with the original and edited text: the start of a feedback dataset."""
    now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    items = []
    for i, item in enumerate(insights["items"]):
        d = decisions.get(i) or {}
        items.append({
            "item": i,
            "decision": d.get("decision", "pending"),
            "original": {f: item[f] for f in TEXT_FIELDS},
            "edited": {f: d["edited"][f] for f in TEXT_FIELDS} if d.get("decision") == "edited" else None,
            "metric_keys": item["metric_keys"],
            "timestamp": d.get("timestamp", now()),
        })
    return {
        "week": week, "saved_at": now(), "insight_mode": insights["mode"], "model": insights["model"],
        "items": items,
        "takeaway": {"original": insights["takeaway"],
                     "edited": takeaway if takeaway.strip() != insights["takeaway"] else None},
        "action_order": action_order, "cmo_comment": cmo_comment,
    }


def save_review(record: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"review_{record['week']}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
