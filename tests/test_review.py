"""Review decisions reach the final report: rejected out, edited text in, numbers unchanged."""
import copy
import json
from pathlib import Path

import pytest
import yaml

from src.load import load_all
from src.pipeline import ROOT, analyse, check
from src.render import fmt, to_html
from src.review import apply_review, edit_problem, review_record, save_review

EDITED = "Paid spend rose, led by Meta, while new-customer efficiency weakened."


@pytest.fixture(scope="module")
def ctx():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    cfg["llm"]["enabled"] = False                      # deterministic rule-based items
    frames = load_all(ROOT / "data")
    issues, _ = check(frames, "2026-W47", cfg)
    return analyse(frames, "2026-W47", cfg, issues)


def review(ctx, decisions, order=None, comment=""):
    reviewed = copy.deepcopy(ctx)
    reviewed["insights"] = apply_review(ctx["insights"], decisions, None, order, comment)
    return reviewed


def test_rejected_absent_edited_present_numbers_unchanged(ctx):
    items = ctx["insights"]["items"]
    decisions = {0: {"decision": "rejected"},
                 1: {"decision": "edited", "edited": {**items[1], "observation": EDITED}},
                 2: {"decision": "approved"}}
    reviewed = review(ctx, decisions)
    html = to_html(reviewed)
    assert items[0]["observation"] not in html
    assert EDITED in html and items[1]["observation"] not in html
    assert items[2]["observation"] in html
    assert reviewed["insights"]["items"][0]["metric_keys"] == items[1]["metric_keys"]  # keys locked
    kpis = ctx["kpis"]["kpis"]
    for key in items[1]["metric_keys"]:
        assert fmt(kpis[key]["current"], kpis[key]["unit"], "en") in html
    assert reviewed["kpis"] == ctx["kpis"]             # review never touches the numbers


def test_items_without_decision_are_left_out(ctx):
    reviewed = review(ctx, {1: {"decision": "approved"}})
    assert [i["observation"] for i in reviewed["insights"]["items"]] == [ctx["insights"]["items"][1]["observation"]]


def test_action_order_and_comment(ctx):
    items = ctx["insights"]["items"]
    decisions = {i: {"decision": "approved"} for i in range(3)}
    reviewed = review(ctx, decisions, order=[2, 0, 1], comment="Align with the Meta team.")
    html = to_html(reviewed)
    first, second = items[2]["suggested_action"], items[0]["suggested_action"]
    assert html.index(first) < html.index(second)
    assert "Align with the Meta team." in html


def test_edits_cannot_add_numbers():
    assert edit_problem("Spend rose by 24%.")
    assert edit_problem("   ")
    assert edit_problem("Spend rose sharply.") is None


def test_review_record_is_saved(ctx, tmp_path):
    items = ctx["insights"]["items"]
    decisions = {0: {"decision": "edited", "edited": {**items[0], "observation": EDITED}, "timestamp": "t0"},
                 1: {"decision": "rejected", "timestamp": "t1"}}
    record = review_record("2026-W47", ctx["insights"], decisions, ctx["insights"]["takeaway"], [0], "")
    path = save_review(record, tmp_path)
    saved = json.loads(path.read_text())
    assert path.name == "review_2026-W47.json"
    assert saved["items"][0]["decision"] == "edited" and saved["items"][0]["edited"]["observation"] == EDITED
    assert saved["items"][0]["original"]["observation"] == items[0]["observation"]
    assert saved["items"][1]["decision"] == "rejected" and saved["items"][2]["decision"] == "pending"
    assert all("timestamp" in i for i in saved["items"])
