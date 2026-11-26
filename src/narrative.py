"""AI insights: the LLM writes sentences about numbers Python already computed. It never calculates.

Flow: payload (JSON) -> LLM -> guard -> takeaway + items. If the LLM is off, the key is missing, the call
fails or the guard drops everything, rule-based template text is built from the alerts instead.
"""
import json
import logging
import os
import re

log = logging.getLogger(__name__)

MAX_ITEMS = 3
TEXT_FIELDS = ["observation", "possible_explanation", "suggested_action"]

# Advice to move money between channels, in English or German, e.g. "shift budget to Google",
# "reallocate spend", "Budget zu Google verlagern". Cutting or pausing within one channel is allowed.
_VERB = r"(re-?allocat\w*|shift\w*|mov(?:e|es|ed|ing)|redirect\w*|verlager\w*|umschicht\w*|umverteil\w*|verschieb\w*)"
_MONEY = r"(budgets?|spend|ausgaben|mittel)"
BUDGET_SHIFT = re.compile(rf"\b{_VERB}\b[^.]{{0,60}}\b{_MONEY}\b|\b{_MONEY}\b[^.]{{0,60}}\b{_VERB}\b", re.IGNORECASE)
# "...test first rather than reallocating budget" follows the rule, so negated mentions are allowed.
NEGATION = re.compile(r"\b(rather than|instead of|not|never|avoid\w*|don't|do not|statt|anstatt|nicht|kein\w*|ohne)\b"
                      r"[^.]{0,25}$", re.IGNORECASE)


def budget_shift_phrase(text: str) -> str | None:
    """The first non-negated budget-shift phrase, or None."""
    for m in BUDGET_SHIFT.finditer(text):
        if not NEGATION.search(text[:m.start()]):
            return m.group()
    return None

SYSTEM_PROMPT = """You are a performance-marketing analyst preparing the weekly report for the CMO of Holzkern,
an Austrian direct-to-consumer brand (watches, jewellery, natural materials).
You receive this week's KPIs, alerts, data-quality issues and creative results as JSON.
Return JSON: {"takeaway": "...", "items": [ ... ]}.
"takeaway": the one or two sentences the CMO must read if they read nothing else.
"items": at most 3, most important first. Each item:
  "observation": what happened, one sentence
  "possible_explanation": a plausible reason, phrased as a hypothesis, one sentence
  "suggested_action": a concrete next step for the marketing team, one sentence
  "metric_keys": list of KPI keys (exact keys from "kpis") that back the observation; may be empty
STRICT RULES:
- Never write any digit, number, percentage or currency amount. Write e.g. "rose sharply", not "+24%".
  The software inserts the exact values for the metric_keys next to your text.
- Only use metric keys that appear in "kpis".
- Changes of rates (unit "pct") are given in percentage points ("change_unit": "pp"), all others as relative change.
- Alerts with "likely_noise": true could be chance at this sample size. Never lead with them; mention them
  at most as something to watch.
- Business (Shopify), media (platform-reported) and attribution numbers are separate views; never add them up.
- Never recommend moving budget between channels based on platform or attribution ROAS; Google search
  captures demand created by other channels. Suggest an investigation or an incrementality test instead.
- Creative results are directional only: say "leading", never "winner" or "proven".
- {language_instruction}"""

LANGUAGE_INSTRUCTION = {"en": "Write in English.", "de": "Schreibe auf Deutsch (Sie-Form)."}

TEMPLATES = {
    "en": {
        "up": "rose", "down": "fell",
        "observation": "{label} {direction} week over week, above the alert threshold.",
        "explanation": "Not interpreted automatically in rule-based mode; check the drivers in the tables below.",
        "action": {"negative": "Investigate what drives {label} before sending the report.",
                   "positive": "Check whether the improvement in {label} is likely to hold.",
                   "neutral": "Confirm that the change in {label} was planned."},
        "noise": " The change may be chance at this sample size.",
        "takeaway": "The largest week-over-week change is in {label}; see the key developments below.",
        "no_alerts": "No KPI moved more than the alert threshold this week.",
        "no_alerts_action": "No action required from the KPI view; review the creative insights.",
    },
    "de": {
        "up": "gestiegen", "down": "gesunken",
        "observation": "{label}: gegenüber der Vorwoche {direction}, über der Alarmschwelle.",
        "explanation": "Im regelbasierten Modus nicht automatisch interpretiert; Treiber in den Tabellen unten prüfen.",
        "action": {"negative": "Treiber von {label} vor dem Versand prüfen.",
                   "positive": "Prüfen, ob die Verbesserung bei {label} anhält.",
                   "neutral": "Bestätigen, dass die Veränderung bei {label} geplant war."},
        "noise": " Die Veränderung kann bei dieser Stichprobengröße Zufall sein.",
        "takeaway": "Die größte Veränderung zur Vorwoche betrifft {label}; Details unten.",
        "no_alerts": "Keine Kennzahl hat sich diese Woche stärker als die Alarmschwelle verändert.",
        "no_alerts_action": "Aus KPI-Sicht kein Handlungsbedarf; Creative-Insights prüfen.",
    },
}


def build_payload(kpi_result: dict, issues: list[dict], creatives: dict) -> dict:
    """Everything the LLM may see. Nothing else is sent."""
    def change(v):
        return {"change": v["delta_pp"], "change_unit": "pp"} if v["unit"] == "pct" else \
               {"change": v["delta_pct"], "change_unit": "relative"}
    return {
        "week": kpi_result["week"],
        "kpis": {k: {"label": v["label_en"], "layer": v["layer"], "unit": v["unit"], "current": v["current"],
                     "previous": v["previous"], **change(v)} for k, v in kpi_result["kpis"].items()},
        "alerts": [{"key": a["key"], "direction": a["direction"], "sentiment": a["sentiment"],
                    "likely_noise": a["likely_noise"]} for a in kpi_result["alerts"]],
        "data_quality_issues": issues,
        "creatives": {
            "note": creatives["balance_note"],
            "leading_directional": creatives["leaders"],
            "insufficient_data": [f"{dim}={r['value']}" for dim, rows in creatives["dimensions"].items()
                                  for r in rows if r["status"] == "insufficient data"],
        },
    }


def text_problem(text: str, check_budget: bool = False) -> str | None:
    """Why a piece of LLM text is not allowed, or None if it is fine."""
    if re.search(r"\d", text):
        return f"contains a digit: {text[:80]!r}"
    if check_budget and (phrase := budget_shift_phrase(text)):
        return f"recommends moving budget between channels ({phrase!r}): {text!r}"
    return None


def guard(items: list, allowed_keys: set) -> tuple[list[dict], list[str]]:
    """Keep only well-formed items without digits, budget-shift advice or unknown metric keys."""
    kept, reasons = [], []
    for i, item in enumerate(items[:MAX_ITEMS]):
        if not isinstance(item, dict) or not all(isinstance(item.get(f), str) and item[f].strip() for f in TEXT_FIELDS):
            reasons.append(f"item {i}: missing text field")
            continue
        keys = item.get("metric_keys") or []
        problem = (text_problem(" ".join(item[f] for f in TEXT_FIELDS))
                   or text_problem(item["suggested_action"], check_budget=True))
        if problem:
            reasons.append(f"item {i}: {problem}")
        elif not isinstance(keys, list) or any(k not in allowed_keys for k in keys):
            reasons.append(f"item {i}: unknown metric_key in {keys}")
        else:
            kept.append({**{f: item[f].strip() for f in TEXT_FIELDS}, "metric_keys": keys})
    if len(items) > MAX_ITEMS:
        reasons.append(f"{len(items) - MAX_ITEMS} item(s) beyond the maximum of {MAX_ITEMS} ignored")
    return kept, reasons


def call_llm(payload: dict, llm_cfg: dict, language: str) -> dict:
    from openai import OpenAI  # imported here so the rule-based mode runs without the package

    client = OpenAI(api_key=os.environ["LLM_API_KEY"], base_url=llm_cfg["base_url"],
                    timeout=llm_cfg["timeout_seconds"])
    response = client.chat.completions.create(
        model=llm_cfg["model"],
        temperature=llm_cfg["temperature"],
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT.replace("{language_instruction}", LANGUAGE_INSTRUCTION[language])},
            {"role": "user", "content": json.dumps(payload, default=float)},
        ],
    )
    return json.loads(response.choices[0].message.content)


def template_takeaway(kpi_result: dict, language: str) -> str:
    real = [a for a in kpi_result["alerts"] if not a["likely_noise"]] or kpi_result["alerts"]
    if not real:
        return TEMPLATES[language]["no_alerts"]
    return TEMPLATES[language]["takeaway"].format(label=kpi_result["kpis"][real[0]["key"]][f"label_{language}"])


def template_items(kpi_result: dict, language: str) -> list[dict]:
    t = TEMPLATES[language]
    kpis = kpi_result["kpis"]
    items = []
    for alert in kpi_result["alerts"][:MAX_ITEMS]:
        label = kpis[alert["key"]][f"label_{language}"]
        items.append({
            "observation": t["observation"].format(label=label, direction=t[alert["direction"]])
                           + (t["noise"] if alert["likely_noise"] else ""),
            "possible_explanation": t["explanation"],
            "suggested_action": t["action"][alert["sentiment"]].format(label=label),
            "metric_keys": [alert["key"]],
        })
    return items or [{"observation": t["no_alerts"], "possible_explanation": t["explanation"],
                      "suggested_action": t["no_alerts_action"], "metric_keys": []}]


def generate_insights(kpi_result: dict, issues: list[dict], creatives: dict, cfg: dict) -> dict:
    """Returns {mode: "ai" | "rules", model, takeaway, items, notes}. notes explain drops and fallbacks."""
    llm_cfg, language = cfg["llm"], cfg["language"]
    notes = []
    if not llm_cfg["enabled"]:
        notes.append("LLM switched off (llm.enabled: false or --no-llm)")
    elif not os.environ.get("LLM_API_KEY"):
        notes.append("LLM_API_KEY not set")
    else:
        try:
            raw = call_llm(build_payload(kpi_result, issues, creatives), llm_cfg, language)
            items, reasons = guard(raw.get("items", []), set(kpi_result["kpis"]))
            takeaway = raw.get("takeaway") if isinstance(raw.get("takeaway"), str) else ""
            problem = text_problem(takeaway, check_budget=True) if takeaway.strip() else "empty takeaway"
            if problem:
                reasons.append(f"takeaway replaced by template: {problem}")
                takeaway = template_takeaway(kpi_result, language)
            for reason in reasons:
                log.warning("guard: %s", reason)
            if items:
                return {"mode": "ai", "model": llm_cfg["model"], "takeaway": takeaway.strip(), "items": items,
                        "notes": reasons}
            notes.append("guard dropped every LLM item")
        except Exception as exc:  # any API, network or JSON problem -> fall back, never block the report
            notes.append(f"LLM call failed: {type(exc).__name__}: {exc}")
    for note in notes:
        log.warning("rule-based insights: %s", note)
    return {"mode": "rules", "model": None, "takeaway": template_takeaway(kpi_result, language),
            "items": template_items(kpi_result, language), "notes": notes}
