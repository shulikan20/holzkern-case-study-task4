"""KPI engine: every metric for this week and last week, the week-over-week delta, and alerts.

Three layers are kept apart and never added together:
  business    - Shopify (what really happened in the shop)
  media       - what the ad platforms report about themselves
  attribution - what the attribution tool assigns to each channel
plus blended KPIs that combine Shopify revenue with platform spend.

Adding a metric = one small function + one entry in metric_definitions().
"""
from dataclasses import dataclass
from math import sqrt
from typing import Callable

import pandas as pd

from src.load import PAID_CHANNELS, in_range, week_bounds


@dataclass
class WeekData:
    """All rows of one week, already cleaned."""
    orders: pd.DataFrame              # deduplicated Shopify orders, with is_new_customer
    platforms: dict[str, pd.DataFrame]
    attribution: pd.DataFrame
    excluded_campaigns: list[str]


@dataclass
class Metric:
    label_en: str
    label_de: str
    layer: str              # business | media | attribution | blended
    unit: str               # eur | count | ratio | pct
    better: str | None      # "up", "down" or None (neutral, e.g. spend); decides alert sentiment
    fn: Callable[[WeekData], float | None]
    base: str | None = None  # for rates: key of the metric that is the denominator (for the noise check)


def safe_div(a, b):
    return a / b if a is not None and b else None


# ---------------------------------------------------------------- small building blocks
def net_orders(w):  # orders that were not refunded
    return w.orders[~w.orders["refunded"]]


def net_revenue(w):
    return net_orders(w)["revenue"].sum()


def channel_spend(w, channel):
    return w.platforms[channel]["spend"].sum()


def paid_spend(w):
    return sum(channel_spend(w, ch) for ch in w.platforms)


def blended_spend(w):
    """Paid spend used in Paid MER and CAC: excluded campaigns (config) are left out."""
    return sum(df.loc[~df["campaign"].isin(w.excluded_campaigns), "spend"].sum() for df in w.platforms.values())


def attributed_revenue(w, channel):
    """None if the attribution tool does not track this channel at all (avoids a misleading ROAS of 0)."""
    rows = w.attribution[w.attribution["channel"] == channel]
    return rows["attributed_revenue"].sum() if len(rows) else None


def contribution(w):
    """Net revenue - COGS of kept orders - shipping of all orders (shipping is paid even if refunded) - paid spend."""
    kept = net_orders(w)
    return kept["revenue"].sum() - kept["cogs"].sum() - w.orders["shipping_cost"].sum() - paid_spend(w)


# ---------------------------------------------------------------- the metric list
def metric_definitions() -> dict[str, Metric]:
    metrics = {
        # Business performance (Shopify)
        "net_revenue": Metric("Net revenue", "Nettoumsatz", "business", "eur", "up", net_revenue),
        "orders": Metric("Orders", "Bestellungen", "business", "count", "up", lambda w: len(w.orders)),
        "aov": Metric("Average order value", "Durchschn. Bestellwert", "business", "eur", "up",
                      lambda w: safe_div(net_revenue(w), len(net_orders(w)))),
        "new_customer_orders": Metric("New-customer orders", "Neukunden-Bestellungen", "business", "count", "up",
                                      lambda w: int(w.orders["is_new_customer"].sum())),
        # order-level: refunded orders / all orders placed in the week (not revenue-weighted)
        "refund_rate": Metric("Refund rate", "Erstattungsquote", "business", "pct", "down",
                              lambda w: safe_div(w.orders["refunded"].sum(), len(w.orders)), base="orders"),
        # Media performance (platforms, self-reported)
        "paid_media_spend": Metric("Paid media spend", "Paid-Media-Ausgaben", "media", "eur", None, paid_spend),
        # Blended
        "paid_mer": Metric("Paid MER", "Paid MER", "blended", "ratio", "up",
                           lambda w: safe_div(net_revenue(w), blended_spend(w))),
        "new_customer_cac": Metric("Blended paid new-customer CAC", "Blended Paid Neukunden-CAC", "blended", "eur",
                                   "down", lambda w: safe_div(blended_spend(w), w.orders["is_new_customer"].sum())),
        "contribution_after_paid": Metric("Estimated contribution after paid media",
                                          "Geschätzter Deckungsbeitrag nach Paid Media", "blended", "eur", "up",
                                          contribution),
    }
    # One set of per-channel metrics for every paid channel in load.PAID_CHANNELS
    for ch in PAID_CHANNELS:
        name = ch.capitalize()
        metrics[f"spend_{ch}"] = Metric(f"{name} spend", f"{name} Ausgaben", "media", "eur", None,
                                        lambda w, ch=ch: channel_spend(w, ch))
        metrics[f"platform_roas_{ch}"] = Metric(
            f"{name} ROAS (platform-reported)", f"{name} ROAS (laut Plattform)", "media", "ratio", "up",
            lambda w, ch=ch: safe_div(w.platforms[ch]["conversion_value"].sum(), channel_spend(w, ch)))
        metrics[f"attributed_revenue_{ch}"] = Metric(
            f"{name} attributed revenue", f"{name} attribuierter Umsatz", "attribution", "eur", "up",
            lambda w, ch=ch: attributed_revenue(w, ch))
        metrics[f"attributed_roas_{ch}"] = Metric(
            f"{name} ROAS (attribution tool)", f"{name} ROAS (Attributionstool)", "attribution", "ratio", "up",
            lambda w, ch=ch: safe_div(attributed_revenue(w, ch), channel_spend(w, ch)))
    return metrics


# ---------------------------------------------------------------- computation
def prepare_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """Deduplicate and flag each customer's first order ever (uses full history, before week filtering)."""
    orders = orders.drop_duplicates("order_id").sort_values(["date", "order_id"])
    orders = orders.assign(is_new_customer=~orders["customer_id"].duplicated())
    return orders


def week_data(frames, start, end, excluded_campaigns) -> WeekData:
    return WeekData(
        orders=in_range(prepare_orders(frames["shopify_orders"]), start, end),
        platforms={ch: in_range(frames[ch], start, end) for ch in PAID_CHANNELS},
        attribution=in_range(frames["attribution"], start, end),
        excluded_campaigns=excluded_campaigns,
    )


def compute_kpis(frames: dict, week: str, cfg: dict) -> dict:
    bounds = week_bounds(week)
    weeks = {period: week_data(frames, *bounds[period], cfg["excluded_campaigns"]) for period in bounds}
    kpis = {}
    for key, m in metric_definitions().items():
        current, previous = m.fn(weeks["current"]), m.fn(weeks["previous"])
        both = None not in (current, previous)
        kpis[key] = {
            "label_en": m.label_en, "label_de": m.label_de, "layer": m.layer, "unit": m.unit,
            "current": to_float(current), "previous": to_float(previous),
            # Rates change in percentage points (3.1% -> 5.4% is +2.3 pp, not +74%); everything else relatively.
            "delta_pct": to_float(safe_div(current - previous, abs(previous))) if both and m.unit != "pct" else None,
            "delta_pp": round(float(current - previous) * 100, 2) if both and m.unit == "pct" else None,
            "better": m.better, "base": m.base,
        }
    alerts = find_alerts(kpis, cfg["alert_threshold"], cfg["pct_alert_pp"])
    return {"week": week, "kpis": kpis, "alerts": alerts}


def to_float(x):
    return None if x is None else round(float(x), 4)


def find_alerts(kpis: dict, threshold: float, pp_threshold: float) -> list[dict]:
    """Relative change above `threshold`, or for rates a pp change above `pp_threshold`.
    Sorted by how far each change exceeds its own threshold, so pp and % alerts compare fairly."""
    alerts = []
    for key, k in kpis.items():
        change, limit = (k["delta_pp"], pp_threshold) if k["unit"] == "pct" else (k["delta_pct"], threshold)
        if change is None or abs(change) <= limit:
            continue
        direction = "up" if change > 0 else "down"
        sentiment = "neutral" if k["better"] is None else ("positive" if direction == k["better"] else "negative")
        alerts.append({"key": key, "delta_pct": k["delta_pct"], "delta_pp": k["delta_pp"], "direction": direction,
                       "sentiment": sentiment, "severity": round(abs(change) / limit, 2),
                       "likely_noise": likely_noise(k, kpis)})
    # likely-noise alerts go last, so they never lead the report
    return sorted(alerts, key=lambda a: (a["likely_noise"], -a["severity"]))


def likely_noise(k: dict, kpis: dict) -> bool:
    """Two-proportion z-test for rates: |z| < 1.96 means the change could be chance at this sample size."""
    if not k["base"] or k["delta_pp"] is None:
        return False
    n1, n0 = kpis[k["base"]]["current"], kpis[k["base"]]["previous"]
    p1, p0 = k["current"], k["previous"]
    if not n1 or not n0:
        return True
    pooled = (p1 * n1 + p0 * n0) / (n1 + n0)
    se = sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n0))
    return se == 0 or abs(p1 - p0) / se < 1.96
