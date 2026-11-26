"""KPI formulas on a tiny hand-checked fixture (report week 2026-W47, previous week W46)."""
import pandas as pd
import pytest

from src.metrics import compute_kpis

CFG = {"alert_threshold": 0.20, "pct_alert_pp": 1.5, "excluded_campaigns": []}


def frames():
    d = pd.Timestamp
    platform = lambda rows: pd.DataFrame(rows, columns=["date", "campaign", "spend", "clicks", "conversions",
                                                         "conversion_value"])
    return {
        "meta": platform([(d("2026-11-10"), "prospecting", 100, 10, 2, 300),
                          (d("2026-11-17"), "prospecting", 200, 20, 3, 400)]),
        "google": platform([(d("2026-11-10"), "brand", 50, 5, 1, 100),
                            (d("2026-11-17"), "brand", 100, 10, 2, 300)]),
        "shopify_orders": pd.DataFrame([
            # date, order_id, customer_id, revenue, cogs, shipping_cost, refunded
            (d("2026-11-01"), "o1", "A", 100, 40, 5, False),   # history: makes A a returning customer
            (d("2026-11-10"), "o2", "B", 200, 80, 5, False),   # W46, new customer
            (d("2026-11-11"), "o3", "A", 100, 40, 5, False),   # W46, returning
            (d("2026-11-17"), "o4", "C", 300, 100, 5, False),  # W47, new customer
            (d("2026-11-18"), "o5", "B", 100, 30, 5, True),    # W47, returning, refunded
            (d("2026-11-18"), "o5", "B", 100, 30, 5, True),    # duplicate row, must be ignored
        ], columns=["date", "order_id", "customer_id", "revenue", "cogs", "shipping_cost", "refunded"]),
        "attribution": pd.DataFrame([
            (d("2026-11-10"), "meta", 100), (d("2026-11-10"), "google", 50),
            (d("2026-11-17"), "meta", 150), (d("2026-11-17"), "google", 120),
        ], columns=["date", "channel", "attributed_revenue"]),
    }


def test_business_layer():
    k = compute_kpis(frames(), "2026-W47", CFG)["kpis"]
    assert k["net_revenue"]["current"] == 300          # o5 is refunded
    assert k["orders"]["current"] == 2                 # duplicate o5 counted once
    assert k["aov"]["current"] == 300                  # net revenue / non-refunded orders
    assert k["new_customer_orders"]["current"] == 1    # only C; B ordered before
    assert k["new_customer_orders"]["previous"] == 1   # only B; A ordered in history
    assert k["refund_rate"]["current"] == 0.5


def test_media_attribution_and_blended():
    k = compute_kpis(frames(), "2026-W47", CFG)["kpis"]
    assert k["paid_media_spend"]["current"] == 300
    assert k["platform_roas_meta"]["current"] == 2.0
    assert k["attributed_roas_meta"]["current"] == 0.75
    assert k["paid_mer"]["current"] == 1.0 and k["paid_mer"]["previous"] == 2.0
    assert k["paid_mer"]["delta_pct"] == -0.5
    assert k["new_customer_cac"]["current"] == 300
    # 300 revenue - 100 COGS (kept order) - 10 shipping (both orders) - 300 paid spend
    assert k["contribution_after_paid"]["current"] == -110


def test_excluded_campaign_only_affects_mer_and_cac():
    k = compute_kpis(frames(), "2026-W47", {**CFG, "excluded_campaigns": ["brand"]})["kpis"]
    assert k["paid_mer"]["current"] == 1.5
    assert k["new_customer_cac"]["current"] == 200
    assert k["paid_media_spend"]["current"] == 300
    assert k["contribution_after_paid"]["current"] == -110


def test_alerts_respect_threshold_and_sentiment():
    alerts = {a["key"]: a for a in compute_kpis(frames(), "2026-W47", CFG)["alerts"]}
    assert alerts["paid_mer"]["sentiment"] == "negative"
    assert alerts["spend_meta"]["sentiment"] == "neutral"
    assert "net_revenue" not in alerts                 # 300 -> 300, no change
    assert "orders" not in alerts
    many = compute_kpis(frames(), "2026-W47", {**CFG, "alert_threshold": 10.0, "pct_alert_pp": 99})["alerts"]
    assert many == []


def test_rates_change_in_percentage_points():
    k = compute_kpis(frames(), "2026-W47", CFG)["kpis"]["refund_rate"]
    assert k["previous"] == 0 and k["current"] == 0.5
    assert k["delta_pp"] == 50.0                       # 0% -> 50% = +50 pp
    assert k["delta_pct"] is None                      # no relative change for rates


def test_pct_alert_uses_pp_threshold_and_noise_check():
    alerts = {a["key"]: a for a in compute_kpis(frames(), "2026-W47", CFG)["alerts"]}
    assert alerts["refund_rate"]["delta_pp"] == 50.0
    assert alerts["refund_rate"]["likely_noise"]       # two orders per week: could be chance
    assert list(alerts)[-1] == "refund_rate"           # likely-noise alerts are listed last
    quiet = compute_kpis(frames(), "2026-W47", {**CFG, "pct_alert_pp": 60})["alerts"]
    assert "refund_rate" not in {a["key"] for a in quiet}
