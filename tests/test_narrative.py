"""The guard keeps the LLM from putting numbers into the report; fallbacks always give a report."""
from src.narrative import generate_insights, guard

KEYS = {"paid_mer", "spend_meta"}


def item(**overrides):
    base = {"observation": "Meta spend rose sharply.", "possible_explanation": "Budget was scaled.",
            "suggested_action": "Review marginal returns.", "metric_keys": ["spend_meta"]}
    return {**base, **overrides}


def test_guard_drops_item_with_a_number():
    kept, reasons = guard([item(observation="Meta spend rose by 24%."), item()], KEYS)
    assert len(kept) == 1 and "digit" in reasons[0]


def test_guard_drops_unknown_metric_key_and_caps_items():
    kept, reasons = guard([item(metric_keys=["made_up"]), item(), item(), item()], KEYS)
    assert len(kept) == 2                              # only the first 3 are considered, 1 dropped
    assert any("unknown metric_key" in r for r in reasons)


def test_rule_based_when_llm_disabled():
    kpi_result = {"week": "2026-W47", "alerts": [
        {"key": "paid_mer", "delta_pct": -0.3, "direction": "down", "sentiment": "negative", "likely_noise": False}],
        "kpis": {"paid_mer": {"label_en": "Paid MER", "label_de": "Paid MER"}}}
    cfg = {"language": "en", "llm": {"enabled": False}}
    result = generate_insights(kpi_result, [], {"leaders": [], "dimensions": {}}, cfg)
    assert result["mode"] == "rules"
    assert result["items"][0]["metric_keys"] == ["paid_mer"]
    assert "Paid MER fell" in result["items"][0]["observation"]


def test_rule_based_when_key_missing(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    kpi_result = {"week": "2026-W47", "alerts": [], "kpis": {}}
    cfg = {"language": "de", "llm": {"enabled": True}}
    result = generate_insights(kpi_result, [], {"leaders": [], "dimensions": {}}, cfg)
    assert result["mode"] == "rules" and "LLM_API_KEY" in result["notes"][0]


def test_guard_drops_budget_shift_advice():
    kept, reasons = guard([item(suggested_action="Shift budget from Meta toward Google shopping."),
                           item(suggested_action="Verlagern Sie Budget von Meta zu Google."),
                           item(suggested_action="Run an incrementality test on Meta before changing spend.")], KEYS)
    assert len(kept) == 1 and "incrementality" in kept[0]["suggested_action"]
    assert sum("moving budget" in r for r in reasons) == 2


def test_payload_passes_pp_change_for_rates():
    from src.narrative import build_payload
    kpi_result = {"week": "2026-W47", "alerts": [], "kpis": {
        "refund_rate": {"label_en": "Refund rate", "layer": "business", "unit": "pct", "current": 0.05,
                        "previous": 0.03, "delta_pct": None, "delta_pp": 2.0},
        "orders": {"label_en": "Orders", "layer": "business", "unit": "count", "current": 110,
                   "previous": 100, "delta_pct": 0.1, "delta_pp": None}}}
    payload = build_payload(kpi_result, [], {"balance_note": "", "leaders": [], "dimensions": {}})
    assert payload["kpis"]["refund_rate"]["change"] == 2.0
    assert payload["kpis"]["refund_rate"]["change_unit"] == "pp"
    assert payload["kpis"]["orders"]["change_unit"] == "relative"


def test_guard_keeps_negated_budget_mention():
    action = "Run an incrementality test on Meta rather than reallocating budget to Google."
    kept, _ = guard([item(suggested_action=action)], KEYS)
    assert len(kept) == 1
