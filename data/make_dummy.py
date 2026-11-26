"""Generate dummy CSV exports for two weeks (2026-W46 and 2026-W47) plus a broken copy.

Run from the repo root:  python data/make_dummy.py
Built-in signals: Meta spend +25% WoW with flat new-customer orders, the "gift" hook leads on
hook rate and outbound CTR, and platform-reported revenue (Meta + Google) exceeds Shopify revenue.
"""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent
rng = np.random.default_rng(42)

PREV_START = date(2026, 11, 9)   # Monday of 2026-W46
CUR_START = date(2026, 11, 16)   # Monday of 2026-W47
DAYS = [PREV_START + timedelta(d) for d in range(14)]
HISTORY_START = PREV_START - timedelta(weeks=8)  # older orders, so "first order ever" can be derived


def is_current(day):
    return day >= CUR_START


# ---------------------------------------------------------------- Meta ads + creative metadata
# ad_id, campaign, product, format, hook, visual, cta, base daily spend (EUR) in W46
ADS = [
    ("120001", "prospecting_gifts", "watch", "video", "gift", "closeup", "shopnow", 160),
    ("120002", "prospecting_gifts", "watch", "video", "gift", "lifestyle", "discover", 140),
    ("120003", "prospecting_gifts", "jewellery", "video", "gift", "ugc", "shopnow", 120),
    ("120004", "prospecting_core", "watch", "video", "craftsmanship", "closeup", "discover", 170),
    ("120005", "prospecting_core", "watch", "image", "craftsmanship", "lifestyle", "shopnow", 120),
    ("120006", "prospecting_core", "watch", "video", "craftsmanship", "ugc", "discover", 130),
    ("120007", "prospecting_core", "jewellery", "video", "sustainability", "lifestyle", "discover", 150),
    ("120008", "prospecting_core", "watch", "video", "sustainability", "ugc", "shopnow", 130),
    ("120009", "prospecting_core", "sunglasses", "image", "sustainability", "closeup", "discover", 110),
    ("120010", "retargeting", "watch", "video", "offer", "closeup", "shopnow", 14),  # small: insufficient data
    ("120011", "retargeting", "jewellery", "image", "offer", "lifestyle", "shopnow", 10),
]
HOOK_RATE = {"gift": 0.36, "craftsmanship": 0.26, "sustainability": 0.24, "offer": 0.28}
HOLD_RATE = {"closeup": 0.30, "lifestyle": 0.27, "ugc": 0.34}
CTR = {"gift": 0.0155, "craftsmanship": 0.0105, "sustainability": 0.0095, "offer": 0.0120}
VISUAL_CTR = {"closeup": 1.0, "lifestyle": 0.95, "ugc": 1.05}
CTA_CTR = {"shopnow": 1.05, "discover": 0.95}


def make_meta():
    rows = []
    for ad_id, campaign, product, fmt, hook, visual, cta, base in ADS:
        ad_name = f"HK_{product}_H-{hook}_V-{visual}_C-{cta}_v1"
        for day in DAYS:
            spend = base * (1.25 if is_current(day) else 1.0) * rng.uniform(0.85, 1.15)
            impressions = int(spend / rng.uniform(10, 12) * 1000)
            ctr = CTR[hook] * VISUAL_CTR[visual] * CTA_CTR[cta] * rng.uniform(0.9, 1.1)
            clicks = rng.binomial(impressions, ctr)
            # More spend, same demand: conversion rate falls in W47 (diminishing returns)
            cvr = 0.028 * (0.9 if is_current(day) else 1.0)
            purchases = rng.binomial(clicks, cvr)
            views_3s = rng.binomial(impressions, HOOK_RATE[hook]) if fmt == "video" else 0
            thruplays = rng.binomial(views_3s, HOLD_RATE[visual]) if fmt == "video" else 0
            rows.append({
                "date": day, "campaign": campaign, "ad_id": ad_id, "ad_name": ad_name,
                "spend": round(spend, 2), "impressions": impressions, "outbound_clicks": clicks,
                "video_3s_views": views_3s, "thruplays": thruplays, "purchases": purchases,
                "purchase_value": round(purchases * rng.normal(140, 12), 2),
            })
    meta = pd.DataFrame(rows)
    metadata = pd.DataFrame(
        [{"ad_id": a[0], "product": a[2], "format": a[3], "hook": a[4], "visual": a[5], "cta": a[6]} for a in ADS]
    )
    return meta, metadata


# ---------------------------------------------------------------- Google Ads
# campaign: (daily spend, clicks, conversions, value per conversion); platforms over-report, brand most
GOOGLE = {"brand": (120, 300, 18, 135), "non-brand": (280, 350, 8, 130), "shopping": (350, 500, 15, 128)}


def make_google():
    rows = []
    for day in DAYS:
        for campaign, (spend, clicks, conv, value) in GOOGLE.items():
            uplift = 1.05 if is_current(day) else 1.0
            conversions = rng.poisson(conv * uplift)
            rows.append({
                "date": day, "campaign": campaign,
                "spend": round(spend * uplift * rng.uniform(0.9, 1.1), 2),
                "clicks": rng.poisson(clicks * uplift),
                "conversions": conversions,
                "conv_value": round(conversions * value * rng.uniform(0.9, 1.1), 2),
            })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- Shopify orders
WEEKDAY_WEIGHT = [1.0, 0.95, 0.95, 1.0, 1.05, 1.0, 1.1]


def make_orders():
    rows, customers, next_id = [], [], 1

    def add_orders(day, n_new, n_returning, refund_rate):
        nonlocal next_id
        # returning buyers are drawn from customers who existed before today
        buyers = [customers[rng.integers(len(customers))] for _ in range(n_returning)] if customers else []
        for _ in range(n_new):
            customers.append(f"C{next_id:06d}")
            next_id += 1
            buyers.append(customers[-1])
        for customer in buyers:
            revenue = round(float(np.clip(rng.lognormal(np.log(125), 0.35), 39, 450)), 2)
            rows.append({
                "date": day, "order_id": f"#{100000 + len(rows)}", "customer_id": customer,
                "revenue": revenue, "cogs": round(revenue * rng.uniform(0.30, 0.38), 2),
                "shipping_cost": 5.90, "refunded": bool(rng.random() < refund_rate),
            })

    day = HISTORY_START
    while day < PREV_START:  # history: ~450 orders/week, so returning customers exist
        w = WEEKDAY_WEIGHT[day.weekday()]
        add_orders(day, rng.poisson(38 * w), rng.poisson(26 * w), 0.04)
        day += timedelta(1)
    # Exact weekly totals, spread over the days: new customers flat (270 -> 262), returning up (210 -> 235)
    weights = np.array(WEEKDAY_WEIGHT) / sum(WEEKDAY_WEIGHT)
    for week_start, new, returning, refund in [(PREV_START, 270, 210, 0.04), (CUR_START, 262, 235, 0.045)]:
        new_per_day, ret_per_day = rng.multinomial(new, weights), rng.multinomial(returning, weights)
        for i in range(7):
            add_orders(week_start + timedelta(i), new_per_day[i], ret_per_day[i], refund)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- Attribution tool
SHARE = {"meta": 0.34, "google": 0.30, "email": 0.14, "organic": 0.22}
NEW_SHARE = {"meta": 0.70, "google": 0.55, "email": 0.15, "organic": 0.45}


def make_attribution(orders, meta, google):
    net = orders[~orders["refunded"]]
    daily_rev = net.groupby("date")["revenue"].sum()
    daily_orders = net.groupby("date").size()
    spend = {"meta": meta.groupby("date")["spend"].sum(), "google": google.groupby("date")["spend"].sum()}
    rows = []
    for day in DAYS:
        for channel, share in SHARE.items():
            s = share * rng.uniform(0.9, 1.1)
            attributed_orders = int(round(daily_orders[day] * s))
            rows.append({
                "date": day, "channel": channel,
                # attribution tools import spend; it should match the platforms within a few percent
                "spend": round(spend[channel][day] * rng.uniform(0.99, 1.01), 2) if channel in spend else 0.0,
                "attributed_revenue": round(daily_rev[day] * s, 2),
                "attributed_orders": attributed_orders,
                "new_customer_orders": int(round(attributed_orders * NEW_SHARE[channel])),
            })
    return pd.DataFrame(rows)


def write_broken(meta, metadata, google, orders, attribution):
    """One error per file: missing day, renamed column, duplicated order, ad without metadata."""
    broken = DATA / "broken"
    broken.mkdir(exist_ok=True)
    attribution[attribution["date"] != date(2026, 11, 19)].to_csv(broken / "attribution.csv", index=False)
    meta.rename(columns={"purchase_value": "website_purchase_value"}).to_csv(broken / "meta_ads.csv", index=False)
    pd.concat([orders, orders.iloc[[-5]]]).to_csv(broken / "shopify_orders.csv", index=False)
    metadata[metadata["ad_id"] != "120008"].to_csv(broken / "creative_metadata.csv", index=False)
    google.to_csv(broken / "google_ads.csv", index=False)


def main():
    meta, metadata = make_meta()
    google = make_google()
    orders = make_orders()
    attribution = make_attribution(orders, meta, google)
    for name, df in [("meta_ads", meta), ("creative_metadata", metadata), ("google_ads", google),
                     ("shopify_orders", orders), ("attribution", attribution)]:
        df.to_csv(DATA / f"{name}.csv", index=False)
        print(f"{name}.csv: {len(df)} rows")
    write_broken(meta, metadata, google, orders, attribution)
    print("broken/: 5 files written")


if __name__ == "__main__":
    main()
