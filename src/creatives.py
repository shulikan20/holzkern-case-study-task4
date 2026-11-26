"""Creative engine: Meta results per hook, visual and CTA, each compared with the average of all ads.

Results are "directional" at best: one week of data does not prove a winner, so nothing is called one.
"""
import pandas as pd

from src.load import in_range, week_bounds

# Each element is only judged on the metrics it can plausibly drive
# (a CTA cannot change whether people stop scrolling, so it gets no hook rate).
DIMENSION_METRICS = {
    "hook": ["hook_rate", "outbound_ctr", "cpa"],
    "visual": ["hold_rate", "outbound_ctr", "cpa"],
    "cta": ["outbound_ctr", "cvr", "cpa"],
}
DIMENSIONS = list(DIMENSION_METRICS)
# metric -> True if higher is better (used to pick the "leading" value per dimension)
HIGHER_IS_BETTER = {"hook_rate": True, "hold_rate": True, "outbound_ctr": True, "cvr": True, "cpa": False}
BALANCE_NOTE = "Elements are not fully balanced across ads; results are directional."
MIN_LEAD = 0.05  # a value must beat the average by at least 5% to be called "leading"
AD_NAME_PATTERN = r"HK_(?P<product>[^_]+)_H-(?P<hook>[^_]+)_V-(?P<visual>[^_]+)_C-(?P<cta>[^_]+)_v\d+"


def attach_attributes(meta: pd.DataFrame, metadata: pd.DataFrame) -> pd.DataFrame:
    """Metadata is the source of truth; ads without it fall back to parsing ad_name."""
    df = meta.merge(metadata, on="ad_id", how="left")
    parsed = df["ad_name"].str.extract(AD_NAME_PATTERN)
    for col in ["product", "hook", "visual", "cta"]:
        df[col] = df[col].fillna(parsed[col]).fillna("unknown")
    # ad_name carries no format; an ad with 3-second views must be a video
    df["format"] = df["format"].fillna(df["video_3s_views"].gt(0).map({True: "video", False: "image"}))
    return df


def rates(g: pd.DataFrame) -> dict:
    """Ratios from summed counts. Hook and hold rate use video ads only."""
    video = g[g["format"] == "video"]
    div = lambda a, b: a / b if b else None
    return {
        "ads": int(g["ad_id"].nunique()),
        "spend": g["spend"].sum(),
        "purchases": int(g["conversions"].sum()),
        "hook_rate": div(video["video_3s_views"].sum(), video["impressions"].sum()),
        "hold_rate": div(video["thruplays"].sum(), video["video_3s_views"].sum()),
        "outbound_ctr": div(g["clicks"].sum(), g["impressions"].sum()),
        "cvr": div(g["conversions"].sum(), g["clicks"].sum()),
        "cpa": div(g["spend"].sum(), g["conversions"].sum()),
    }


def creative_report(frames: dict, week: str, min_purchases: int) -> dict:
    meta = in_range(frames["meta"], *week_bounds(week)["current"])
    df = attach_attributes(meta, frames["creative_metadata"])
    average = rates(df)
    result = {"average": average, "min_purchases": min_purchases, "dimensions": {}, "leaders": [],
              "balance_note": BALANCE_NOTE}

    for dim, metrics in DIMENSION_METRICS.items():
        rows = []
        for value, g in df.groupby(dim):
            all_rates = rates(g)
            r = {"value": value, "ads": all_rates["ads"], "spend": all_rates["spend"],
                 "purchases": all_rates["purchases"], **{m: all_rates[m] for m in metrics}}
            for metric in metrics:
                r[f"{metric}_vs_avg"] = (r[metric] / average[metric] - 1) if r[metric] and average[metric] else None
            r["status"] = "insufficient data" if r["purchases"] < min_purchases else "directional"
            rows.append(r)
        result["dimensions"][dim] = rows
        result["leaders"] += find_leaders(dim, metrics, rows)
    return result


def find_leaders(dim: str, metrics: list[str], rows: list[dict]) -> list[dict]:
    """Best value per metric among values with enough data. Needs at least two to compare."""
    usable = [r for r in rows if r["status"] == "directional"]
    leaders = []
    for metric in metrics:
        higher = HIGHER_IS_BETTER[metric]
        candidates = [r for r in usable if r[metric] is not None]
        if len(candidates) < 2:
            continue
        best = (max if higher else min)(candidates, key=lambda r: r[metric])
        if abs(best[f"{metric}_vs_avg"] or 0) < MIN_LEAD:
            continue
        leaders.append({"dimension": dim, "metric": metric, "value": best["value"],
                        "vs_avg": float(best[f"{metric}_vs_avg"]), "label": "leading, directional"})
    return leaders
