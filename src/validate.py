"""Data-quality checks. Each issue is {level, message} with level blocking / warning / info."""

import pandas as pd

from src.load import COLUMN_ALIASES, PAID_CHANNELS, in_range, missing_columns, week_bounds


def issue(level: str, message: str) -> dict:
    return {"level": level, "message": message}


def validate(frames: dict[str, pd.DataFrame], week: str, spend_tolerance: float) -> list[dict]:
    issues = []
    gaps = missing_columns(frames)
    for name, cols in gaps.items():
        issues.append(issue("blocking", f"{name}: required column(s) missing: {', '.join(map(describe, cols))}"))
    # Every check below first tests for the columns it needs, so one run reports all problems
    # even when a source has a schema error.

    bounds = week_bounds(week)
    start, end = bounds["previous"][0], bounds["current"][1]
    window = {name: in_range(df, start, end) for name, df in frames.items() if "date" in df.columns}

    issues += check_missing_days(window)
    issues += check_duplicate_orders(frames)
    issues += check_negative_spend(window)
    issues += check_attribution_spend(window, spend_tolerance)
    issues += check_platform_vs_shop_revenue(frames, bounds["current"])
    issues += check_ads_without_metadata(frames)
    return issues


def describe(column: str) -> str:
    """Name a standard column together with the export names that map to it."""
    aliases = [raw for raw, std in COLUMN_ALIASES.items() if std == column]
    return f"{column} (export name: {' or '.join(aliases)})" if aliases else column


def has(df: pd.DataFrame, *columns: str) -> bool:
    return all(c in df.columns for c in columns)


def check_missing_days(window):
    """A source with no rows on a day where another source has activity. No activity anywhere is fine."""
    active_days = set().union(*(set(df["date"]) for df in window.values())) if window else set()
    issues = []
    for name, df in window.items():
        for day in sorted(active_days - set(df["date"])):
            issues.append(issue("warning", f"{name}: no rows on {day:%Y-%m-%d} although other sources show activity"))
    return issues


def check_duplicate_orders(frames):
    if not has(frames["shopify_orders"], "order_id"):
        return []
    count = int(frames["shopify_orders"]["order_id"].duplicated().sum())
    if not count:
        return []
    return [issue("warning", f"shopify_orders: {count} duplicate order_id(s); analysis uses deduplicated orders")]


def check_negative_spend(window):
    issues = []
    for name, df in window.items():
        if has(df, "spend") and (df["spend"] < 0).any():
            issues.append(issue("warning", f"{name}: {(df['spend'] < 0).sum()} row(s) with negative spend"))
    return issues


def check_attribution_spend(window, tolerance):
    """Compare spend only for channels that exist in both the attribution tool and the platform exports."""
    if not has(window["attribution"], "channel", "spend"):
        return []
    attribution = window["attribution"].groupby("channel")["spend"].sum()
    issues = []
    for channel in PAID_CHANNELS:
        if not has(window[channel], "spend") or channel not in attribution.index:
            continue
        platform = window[channel]["spend"].sum()
        gap = abs(attribution[channel] - platform) / platform if platform else 0
        if gap > tolerance:
            issues.append(issue("warning", f"{channel}: attribution spend differs from platform spend by "
                                           f"{gap:.1%} (tolerance {tolerance:.0%})"))
    return issues


def check_platform_vs_shop_revenue(frames, current):
    if not has(frames["shopify_orders"], "date", "order_id", "revenue", "refunded") or not all(
            has(frames[ch], "date", "conversion_value") for ch in PAID_CHANNELS):
        return []
    platform = sum(in_range(frames[ch], *current)["conversion_value"].sum() for ch in PAID_CHANNELS)
    orders = in_range(frames["shopify_orders"], *current).drop_duplicates("order_id")
    shop = orders.loc[~orders["refunded"], "revenue"].sum()
    if platform <= shop:
        return []
    return [issue("info", f"Platform-reported revenue (EUR {platform:,.0f}) exceeds Shopify net revenue "
                          f"(EUR {shop:,.0f}); platforms over-attribute, this is expected")]


def check_ads_without_metadata(frames):
    if not has(frames["meta"], "ad_id") or not has(frames["creative_metadata"], "ad_id"):
        return []
    missing = sorted(set(frames["meta"]["ad_id"]) - set(frames["creative_metadata"]["ad_id"]))
    return [issue("warning", f"meta: ad_id {ad} has no creative metadata; attributes parsed from ad_name")
            for ad in missing]
