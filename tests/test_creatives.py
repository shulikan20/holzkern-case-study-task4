"""Each creative element is judged only on the metrics it can drive."""
from pathlib import Path

from src.creatives import DIMENSION_METRICS, creative_report
from src.load import load_all

DATA = Path(__file__).resolve().parent.parent / "data"


def report():
    return creative_report(load_all(DATA), "2026-W47", 10)


def test_leaders_only_use_metrics_the_element_can_drive():
    for leader in report()["leaders"]:
        assert leader["metric"] in DIMENSION_METRICS[leader["dimension"]]
    assert not any(l["dimension"] == "cta" and l["metric"] == "hook_rate" for l in report()["leaders"])


def test_rows_only_carry_their_metrics_and_ads_count():
    for dim, rows in report()["dimensions"].items():
        for row in rows:
            assert row["ads"] >= 1
            assert "hook_rate" in row if dim == "hook" else "hook_rate" not in row


def test_gift_hook_leads_and_small_sample_is_flagged():
    r = report()
    assert {"dimension": "hook", "metric": "outbound_ctr", "value": "gift"}.items() <= next(
        l for l in r["leaders"] if l["dimension"] == "hook" and l["metric"] == "outbound_ctr").items()
    offer = next(row for row in r["dimensions"]["hook"] if row["value"] == "offer")
    assert offer["status"] == "insufficient data"
