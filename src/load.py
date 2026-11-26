"""Read the CSV exports, unify column names, parse dates and pick the report weeks."""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

# Paid channels: name -> CSV in the data folder. Each must follow the standard platform schema
# (PLATFORM_COLUMNS after renaming). Adding TikTok = one line here.
PAID_CHANNELS = {
    "meta": "meta_ads.csv",
    "google": "google_ads.csv",
}
OTHER_SOURCES = {
    "shopify_orders": "shopify_orders.csv",
    "attribution": "attribution.csv",
    "creative_metadata": "creative_metadata.csv",
}

# Exports name the same thing differently; everything is renamed to one standard name.
COLUMN_ALIASES = {
    "outbound_clicks": "clicks",          # Meta: we use outbound clicks as "clicks"
    "purchases": "conversions",
    "purchase_value": "conversion_value",
    "conv_value": "conversion_value",
    "cost": "spend",
    "amount_spent": "spend",
}

PLATFORM_COLUMNS = ["date", "campaign", "spend", "clicks", "conversions", "conversion_value"]
REQUIRED_COLUMNS = {
    **{channel: PLATFORM_COLUMNS for channel in PAID_CHANNELS},
    "shopify_orders": ["date", "order_id", "customer_id", "revenue", "cogs", "shipping_cost", "refunded"],
    "attribution": ["date", "channel", "spend", "attributed_revenue", "attributed_orders", "new_customer_orders"],
    "creative_metadata": ["ad_id", "product", "format", "hook", "visual", "cta"],
}
# Meta also feeds the creative engine, which needs ad-level columns.
REQUIRED_COLUMNS["meta"] = PLATFORM_COLUMNS + ["ad_id", "ad_name", "impressions", "video_3s_views", "thruplays"]


def load_source(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"ad_id": str, "order_id": str, "customer_id": str})
    df = df.rename(columns=COLUMN_ALIASES)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
    return df


def load_all(data_dir: Path) -> dict[str, pd.DataFrame]:
    files = {**PAID_CHANNELS, **OTHER_SOURCES}
    return {name: load_source(Path(data_dir) / filename) for name, filename in files.items()}


def missing_columns(frames: dict[str, pd.DataFrame]) -> dict[str, list[str]]:
    """Source name -> required columns it lacks (only sources with a gap are listed)."""
    gaps = {}
    for name, required in REQUIRED_COLUMNS.items():
        missing = [c for c in required if c not in frames[name].columns]
        if missing:
            gaps[name] = missing
    return gaps


def week_bounds(week: str) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    """'2026-W47' -> {'current': (Mon, Sun), 'previous': (Mon, Sun)}."""
    year, number = week.split("-W")
    monday = date.fromisocalendar(int(year), int(number), 1)
    as_range = lambda start: (pd.Timestamp(start), pd.Timestamp(start + timedelta(days=6)))
    return {"current": as_range(monday), "previous": as_range(monday - timedelta(weeks=1))}


def in_range(df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    return df[(df["date"] >= start) & (df["date"] <= end)]
