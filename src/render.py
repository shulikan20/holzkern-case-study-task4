"""Report: email-safe HTML (tables + inline CSS, no JavaScript), the same HTML as an EML draft, and Markdown.

Page 1 Executive Brief · Page 2 Business & marketing performance · Page 3 Creative insights & data quality.
Content is built once (brief dict + detail blocks) and then written in each format.
"""
import html
from email.message import EmailMessage
from pathlib import Path

from src.creatives import DIMENSION_METRICS
from src.load import week_bounds

RECIPIENT = "cmo@holzkern.example"
CARD_KEYS = ["net_revenue", "paid_media_spend", "paid_mer", "new_customer_cac"]

TEXT = {
    "en": {
        "title": "Weekly Marketing Brief", "week": "Week", "draft": "DRAFT",
        "mode_ai": "AI insights ({model})", "mode_rules": "Rule-based insights", "reviewed": "reviewed by CMO",
        "cards": {"net_revenue": "Net revenue", "paid_media_spend": "Paid media spend", "paid_mer": "Paid MER",
                  "new_customer_cac": "New-customer CAC"},
        "vs_last_week": "vs last week", "takeaway": "Executive takeaway", "developments": "Key developments",
        "actions": "Recommended actions", "comment": "CMO comment",
        "interpretation": "Interpretation, to be checked by CMO",
        "page2": "Business & marketing performance", "page3": "Creative insights & data quality",
        "business": "Business (Shopify)", "media": "Paid media (platform-reported)",
        "attribution": "Attribution view (attribution tool)", "blended": "Blended (Shopify revenue vs paid spend)",
        "roas_compare": "ROAS: platform-reported vs attribution tool", "alerts": "Week-over-week alerts",
        "metric": "Metric", "this_week": "This week", "last_week": "Last week", "change": "Change",
        "channel": "Channel", "spend": "Spend", "roas_platform": "ROAS platform",
        "roas_attribution": "ROAS attribution tool",
        "alert_line": "{label}: {change} ({previous} → {current}), {sentiment}",
        "sentiment": {"positive": "positive", "negative": "negative", "neutral": "neutral"},
        "noise": " – may be chance at this sample size",
        "no_alerts": "No KPI moved beyond the alert thresholds.",
        "creative_intro": "Meta ads this week. Each element is judged only on the metrics it can drive, "
                          "compared with the average of all ads.",
        "dimensions": {"hook": "Hooks", "visual": "Visuals", "cta": "CTAs"},
        "cols": {"value": "Value", "ads": "Ads", "purchases": "Purchases", "spend": "Spend", "status": "Status",
                 "hook_rate": "Hook rate", "hold_rate": "Hold rate", "outbound_ctr": "Outbound CTR", "cvr": "CVR",
                 "cpa": "CPA"},
        "status": {"directional": "directional", "insufficient data": "insufficient data"},
        "leader": "{value} ({dimension}): leading, directional, on {metric} ({vs_avg} vs average)",
        "insufficient": "Too little data to judge (fewer than {n} purchases): {values}",
        "dq": "Data-quality notes", "no_issues": "No data-quality issues found.",
        "method": "Methodology & definitions",
        "definitions": [
            "Net revenue = Shopify revenue of orders that were not refunded; duplicate order IDs count once.",
            "Refund rate = refunded orders / all orders placed in the week (order-level, not revenue-weighted). "
            "Refunds of the latest week are still incomplete: orders refunded later will raise this rate.",
            "New customer = the customer's first order ever, based on the full order history.",
            "Paid MER = Shopify net revenue / paid media spend{excluded}.",
            "Blended paid new-customer CAC = paid media spend{excluded} / new customers.",
            "Estimated contribution after paid media = net revenue − COGS of kept orders − shipping of all orders − "
            "paid media spend. Not included: payment fees, fulfilment, return handling, other variable costs.",
            "Platform ROAS = platform-reported conversion value / platform spend. Attribution ROAS = attribution-tool "
            "revenue / platform spend. Shopify, platform and attribution views are never added together.",
            "Changes: rates in percentage points (pp), all other KPIs as relative change. Alerts: relative change "
            "above {threshold}, or a rate change above {pp} pp. Rate alerts are tested for chance "
            "(two-proportion z-test; |z| < 1.96 = may be chance).",
            "Creatives: hook rate = 3-second views / impressions and hold rate = ThruPlays / 3-second views "
            "(video ads only); outbound CTR = outbound clicks / impressions; CVR = purchases / outbound clicks; "
            "CPA = spend / purchases. Hooks: hook rate, CTR, CPA. Visuals: hold rate, CTR, CPA. CTAs: CTR, CVR, CPA. "
            "Fewer than {n} purchases = insufficient data.",
        ],
        "excluded": ", excluding campaigns: {campaigns}",
        "fallback": "Rule-based insights were used: {notes}.",
        "footer": "Prepared automatically · Requires CMO approval",
    },
    "de": {
        "title": "Wöchentlicher Marketing-Brief", "week": "KW", "draft": "ENTWURF",
        "mode_ai": "KI-Insights ({model})", "mode_rules": "Regelbasierte Insights", "reviewed": "von CMO geprüft",
        "cards": {"net_revenue": "Nettoumsatz", "paid_media_spend": "Paid-Media-Ausgaben", "paid_mer": "Paid MER",
                  "new_customer_cac": "Neukunden-CAC"},
        "vs_last_week": "ggü. Vorwoche", "takeaway": "Kernaussage", "developments": "Wichtigste Entwicklungen",
        "actions": "Empfohlene Maßnahmen", "comment": "Kommentar CMO",
        "interpretation": "Interpretation, durch CMO zu prüfen",
        "page2": "Business- & Marketing-Performance", "page3": "Creative-Insights & Datenqualität",
        "business": "Business (Shopify)", "media": "Paid Media (laut Plattform)",
        "attribution": "Attributionssicht (Attributionstool)", "blended": "Blended (Shopify-Umsatz vs. Paid-Ausgaben)",
        "roas_compare": "ROAS: laut Plattform vs. Attributionstool", "alerts": "Veränderungen zur Vorwoche",
        "metric": "Kennzahl", "this_week": "Diese Woche", "last_week": "Vorwoche", "change": "Veränderung",
        "channel": "Kanal", "spend": "Ausgaben", "roas_platform": "ROAS Plattform",
        "roas_attribution": "ROAS Attributionstool",
        "alert_line": "{label}: {change} ({previous} → {current}), {sentiment}",
        "sentiment": {"positive": "positiv", "negative": "negativ", "neutral": "neutral"},
        "noise": " – kann bei dieser Stichprobengröße Zufall sein",
        "no_alerts": "Keine Kennzahl hat die Alarmschwellen überschritten.",
        "creative_intro": "Meta-Anzeigen dieser Woche. Jedes Element wird nur an den Kennzahlen gemessen, die es "
                          "beeinflussen kann, im Vergleich zum Durchschnitt aller Anzeigen.",
        "dimensions": {"hook": "Hooks", "visual": "Visuals", "cta": "CTAs"},
        "cols": {"value": "Wert", "ads": "Anzeigen", "purchases": "Käufe", "spend": "Ausgaben", "status": "Status",
                 "hook_rate": "Hook-Rate", "hold_rate": "Hold-Rate", "outbound_ctr": "Outbound-CTR", "cvr": "CVR",
                 "cpa": "CPA"},
        "status": {"directional": "Tendenz", "insufficient data": "zu wenig Daten"},
        "leader": "{value} ({dimension}): liegt als Tendenz vorne bei {metric} ({vs_avg} vs. Durchschnitt)",
        "insufficient": "Zu wenig Daten für eine Aussage (weniger als {n} Käufe): {values}",
        "dq": "Hinweise zur Datenqualität", "no_issues": "Keine Probleme mit der Datenqualität gefunden.",
        "method": "Methodik & Definitionen",
        "definitions": [
            "Nettoumsatz = Shopify-Umsatz nicht erstatteter Bestellungen; doppelte Bestellnummern zählen einmal.",
            "Erstattungsquote = erstattete Bestellungen / alle Bestellungen der Woche (auf Bestellebene, nicht "
            "umsatzgewichtet). Erstattungen der letzten Woche sind noch unvollständig; spätere Erstattungen erhöhen die Quote.",
            "Neukunde = erste Bestellung überhaupt, auf Basis der gesamten Bestellhistorie.",
            "Paid MER = Shopify-Nettoumsatz / Paid-Media-Ausgaben{excluded}.",
            "Blended Paid Neukunden-CAC = Paid-Media-Ausgaben{excluded} / Neukunden.",
            "Geschätzter Deckungsbeitrag nach Paid Media = Nettoumsatz − Warenkosten behaltener Bestellungen − Versand "
            "aller Bestellungen − Paid-Media-Ausgaben. Nicht enthalten: Zahlungsgebühren, Fulfilment, Retourenkosten, "
            "sonstige variable Kosten.",
            "Plattform-ROAS = von der Plattform gemeldeter Umsatz / Plattform-Ausgaben. Attributions-ROAS = Umsatz laut "
            "Attributionstool / Plattform-Ausgaben. Shopify-, Plattform- und Attributionssicht werden nie addiert.",
            "Veränderungen: Quoten in Prozentpunkten (pp), alle anderen Kennzahlen relativ. Alarme: relative Veränderung "
            "über {threshold} oder Quotenveränderung über {pp} pp. Quoten-Alarme werden auf Zufall geprüft "
            "(Zwei-Anteils-z-Test; |z| < 1,96 = kann Zufall sein).",
            "Creatives: Hook-Rate = 3-Sekunden-Views / Impressionen, Hold-Rate = ThruPlays / 3-Sekunden-Views "
            "(nur Video); Outbound-CTR = Outbound-Klicks / Impressionen; CVR = Käufe / Outbound-Klicks; CPA = Ausgaben / "
            "Käufe. Hooks: Hook-Rate, CTR, CPA. Visuals: Hold-Rate, CTR, CPA. CTAs: CTR, CVR, CPA. "
            "Weniger als {n} Käufe = zu wenig Daten.",
        ],
        "excluded": " ohne Kampagnen: {campaigns}",
        "fallback": "Regelbasierte Insights wurden verwendet: {notes}.",
        "footer": "Automatisch erstellt · Freigabe durch CMO erforderlich",
    },
}
MONTHS = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
          "de": ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."]}


# ---------------------------------------------------------------- number formatting
def _swap(text, lang):
    return text.translate(str.maketrans(",.", ".,")) if lang == "de" else text


def fmt(value, unit: str, lang: str) -> str:
    if value is None:
        return "n/a"
    # small values (CTR, CVR, CPC) need decimals to be distinguishable
    pct = f"{value:.2%}" if abs(value) < 0.1 else f"{value:.1%}"
    eur = f"{value:,.2f}" if abs(value) < 10 else f"{value:,.0f}"
    text = _swap({"eur": eur, "count": f"{value:,.0f}", "ratio": f"{value:.2f}x", "pct": pct}[unit], lang)
    if unit == "eur":
        text = f"€{text}" if lang == "en" else f"{text} €"
    return text


def fmt_change(k: dict, lang: str) -> str:
    """Rates in percentage points, everything else as relative change."""
    if k["unit"] == "pct":
        return "n/a" if k["delta_pp"] is None else _swap(f"{k['delta_pp']:+.2f} pp", lang)
    return "n/a" if k["delta_pct"] is None else _swap(f"{k['delta_pct']:+.1%}", lang)


def fmt_relative(value, lang: str) -> str:
    return "n/a" if value is None else _swap(f"{value:+.1%}", lang)


def change_tone(k: dict) -> str:
    """good / bad / neutral: whether the change moved in the KPI's better direction."""
    change = k["delta_pp"] if k["unit"] == "pct" else k["delta_pct"]
    if not change or k["better"] is None:
        return "neutral"
    return "good" if (change > 0) == (k["better"] == "up") else "bad"


def date_range(week: str, lang: str) -> str:
    start, end = week_bounds(week)["current"]
    month = MONTHS[lang][end.month - 1]
    if lang == "de":
        return f"{start.day}.–{end.day}. {month} {end.year}"
    return f"{start.day}-{end.day} {month} {end.year}"


def metric_values(item, kpis, lang) -> str:
    t = TEXT[lang]
    return "; ".join(f"{kpis[k][f'label_{lang}']}: {fmt(kpis[k]['current'], kpis[k]['unit'], lang)} "
                     f"({fmt_change(kpis[k], lang)} {t['vs_last_week']})" for k in item["metric_keys"])


# ---------------------------------------------------------------- content
def brief(ctx: dict) -> dict:
    """Page 1. Uses the (possibly reviewed) insights: only kept items, CMO order of actions, CMO comment."""
    lang, kpis, ins = ctx["cfg"]["language"], ctx["kpis"]["kpis"], ctx["insights"]
    t = TEXT[lang]
    week = ctx["kpis"]["week"]
    mode = t["mode_ai"].format(model=ins["model"]) if ins["mode"] == "ai" else t["mode_rules"]
    if ins.get("reviewed"):
        mode += f" · {t['reviewed']}"
    items = ins["items"]
    order = ins.get("action_order") or list(range(len(items)))
    return {
        "title": f"{t['title']} · {t['week']} {week.split('-W')[1]} · {date_range(week, lang)} · {t['draft']}",
        "mode": mode,
        "cards": [{"label": t["cards"][k], "value": fmt(kpis[k]["current"], kpis[k]["unit"], lang),
                   "change": fmt_change(kpis[k], lang), "tone": change_tone(kpis[k]),
                   "up": (kpis[k]["delta_pp"] if kpis[k]["unit"] == "pct" else kpis[k]["delta_pct"]) or 0}
                  for k in CARD_KEYS],
        "takeaway": ins["takeaway"],
        "developments": [{"text": i["observation"], "values": metric_values(i, kpis, lang),
                          "why": i["possible_explanation"]} for i in items[:3]],
        "actions": [items[n]["suggested_action"] for n in order if n < len(items)][:3],
        "comment": ins.get("cmo_comment") or "",
    }


def kpi_table(kpis, keys, lang):
    t = TEXT[lang]
    rows = [[kpis[k][f"label_{lang}"], fmt(kpis[k]["current"], kpis[k]["unit"], lang),
             fmt(kpis[k]["previous"], kpis[k]["unit"], lang), fmt_change(kpis[k], lang)] for k in keys]
    return ("table", [t["metric"], t["this_week"], t["last_week"], t["change"]], rows)


def detail_pages(ctx: dict) -> list[tuple[str, list]]:
    """Pages 2 and 3 as (title, blocks). Block: ("h3", text) | ("p", text) | ("list", [text]) | ("table", head, rows)."""
    cfg, lang = ctx["cfg"], ctx["cfg"]["language"]
    t = TEXT[lang]
    kpis, alerts, cre, ins = ctx["kpis"]["kpis"], ctx["kpis"]["alerts"], ctx["creatives"], ctx["insights"]
    layer = lambda name: [k for k, v in kpis.items() if v["layer"] == name]
    channels = [k.removeprefix("spend_") for k in kpis if k.startswith("spend_")]

    alert_lines = [t["alert_line"].format(
        label=kpis[a["key"]][f"label_{lang}"], change=fmt_change(kpis[a["key"]], lang),
        previous=fmt(kpis[a["key"]]["previous"], kpis[a["key"]]["unit"], lang),
        current=fmt(kpis[a["key"]]["current"], kpis[a["key"]]["unit"], lang),
        sentiment=t["sentiment"][a["sentiment"]]) + (t["noise"] if a["likely_noise"] else "") for a in alerts]
    page2 = [
        ("h3", t["business"]), kpi_table(kpis, layer("business"), lang),
        ("h3", t["media"]), kpi_table(kpis, layer("media"), lang),
        ("h3", t["attribution"]), kpi_table(kpis, layer("attribution"), lang),
        ("h3", t["roas_compare"]), ("table", [t["channel"], t["spend"], t["roas_platform"], t["roas_attribution"]],
                                    [[ch.capitalize(), fmt(kpis[f"spend_{ch}"]["current"], "eur", lang),
                                      fmt(kpis[f"platform_roas_{ch}"]["current"], "ratio", lang),
                                      fmt(kpis[f"attributed_roas_{ch}"]["current"], "ratio", lang)] for ch in channels]),
        ("h3", t["blended"]), kpi_table(kpis, layer("blended"), lang),
        ("h3", t["alerts"]), ("list", alert_lines) if alerts else ("p", t["no_alerts"]),
    ]

    page3 = [("p", t["creative_intro"] + " " + cre["balance_note"])]
    leaders = [t["leader"].format(value=l["value"], dimension=l["dimension"], metric=t["cols"][l["metric"]],
                                  vs_avg=fmt_relative(l["vs_avg"], lang)) for l in cre["leaders"]]
    small = [f"{dim}={r['value']} ({r['purchases']})" for dim, rows in cre["dimensions"].items()
             for r in rows if r["status"] == "insufficient data"]
    if small:
        leaders.append(t["insufficient"].format(n=cre["min_purchases"], values=", ".join(small)))
    page3.append(("list", leaders))
    for dim, metrics in DIMENSION_METRICS.items():
        head = [t["cols"][c] for c in ["value", "ads", "purchases", "spend", *metrics, "status"]]
        unit = lambda m: "eur" if m == "cpa" else "pct"
        rows = [[r["value"], str(r["ads"]), str(r["purchases"]), fmt(r["spend"], "eur", lang),
                 *[fmt(r[m], unit(m), lang) for m in metrics], t["status"][r["status"]]]
                for r in cre["dimensions"][dim]]
        page3 += [("h3", t["dimensions"][dim]), ("table", head, rows)]

    issues = ctx["issues"]
    page3 += [("h3", t["dq"]), ("list", [f"[{i['level'].upper()}] {i['message']}" for i in issues])
              if issues else ("p", t["no_issues"])]
    excluded = t["excluded"].format(campaigns=", ".join(cfg["excluded_campaigns"])) if cfg["excluded_campaigns"] else ""
    page3 += [("h3", t["method"]), ("list", [d.format(excluded=excluded, n=cfg["min_purchases_for_reporting"],
                                                      threshold=fmt(cfg["alert_threshold"], "pct", lang),
                                                      pp=_swap(str(cfg["pct_alert_pp"]), lang))
                                             for d in t["definitions"]])]
    if ins["mode"] == "rules":
        page3.append(("p", t["fallback"].format(notes="; ".join(ins["notes"]))))
    return [(t["page2"], page2), (t["page3"], page3)]


# ---------------------------------------------------------------- HTML (email-safe: tables + inline styles)
ACCENT, INK, MUTED, LINE, SOFT = "#2d5a46", "#1f2328", "#5b6470", "#e3e6ea", "#f6f5f1"
TONE = {"good": "#1f7a4d", "bad": "#b42318", "neutral": "#6b7280"}
FONT = "font-family:-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;"
e = html.escape


def _card(c):
    arrow = "▲" if c["up"] > 0 else ("▼" if c["up"] < 0 else "■")
    return (f'<td width="25%" valign="top" style="padding:6px;">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="background:{SOFT};border:1px solid {LINE};border-radius:8px;"><tr><td style="padding:14px 14px 12px;{FONT}">'
            f'<div style="font-size:12px;color:{MUTED};">{e(c["label"])}</div>'
            f'<div style="font-size:22px;font-weight:700;color:{INK};padding:4px 0;">{e(c["value"])}</div>'
            f'<div style="font-size:12px;font-weight:600;color:{TONE[c["tone"]]};">{arrow} {e(c["change"])}</div>'
            f'</td></tr></table></td>')


def _heading(text, size=15, top=22):
    return (f'<tr><td style="{FONT}font-size:{size}px;font-weight:700;color:{INK};padding:{top}px 0 8px;">'
            f'{e(text)}</td></tr>')


def _block_html(block, lang):
    kind = block[0]
    if kind == "h3":
        return _heading(block[1], 14, 18)
    if kind == "p":
        return f'<tr><td style="{FONT}font-size:13px;color:{INK};line-height:1.5;padding:2px 0 8px;">{e(block[1])}</td></tr>'
    if kind == "list":
        items = "".join(f'<tr><td valign="top" style="{FONT}font-size:13px;color:{MUTED};padding:2px 8px 2px 0;">•</td>'
                        f'<td style="{FONT}font-size:13px;color:{INK};line-height:1.5;padding:2px 0;">{e(x)}</td></tr>'
                        for x in block[1])
        return f'<tr><td><table role="presentation" cellpadding="0" cellspacing="0">{items}</table></td></tr>'
    head, rows = block[1], block[2]
    cell = f"{FONT}font-size:12px;padding:6px 8px;border-bottom:1px solid {LINE};"
    th = "".join(f'<th align="{"left" if i == 0 else "right"}" style="{cell}color:{MUTED};font-weight:600;'
                 f'background:{SOFT};">{e(h)}</th>' for i, h in enumerate(head))
    trs = "".join("<tr>" + "".join(f'<td align="{"left" if i == 0 else "right"}" style="{cell}color:{INK};">{e(c)}</td>'
                                   for i, c in enumerate(row)) + "</tr>" for row in rows)
    return (f'<tr><td style="padding:0 0 6px;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="border-collapse:collapse;border:1px solid {LINE};">{th}{trs}</table></td></tr>')


def to_html(ctx: dict) -> str:
    lang = ctx["cfg"]["language"]
    t, b = TEXT[lang], brief(ctx)
    rows = [
        f'<tr><td style="background:{ACCENT};border-radius:8px 8px 0 0;padding:18px 22px;{FONT}">'
        f'<div style="font-size:18px;font-weight:700;color:#ffffff;">{e(b["title"])}</div>'
        f'<div style="font-size:12px;color:#d6e4dc;padding-top:4px;">{e(b["mode"])}</div></td></tr>',
        '<tr><td style="padding:16px 16px 4px;"><table role="presentation" width="100%" cellpadding="0" '
        'cellspacing="0"><tr>' + "".join(_card(c) for c in b["cards"]) + "</tr></table></td></tr>",
    ]
    body = [_heading(t["takeaway"], top=10),
            f'<tr><td style="{FONT}font-size:15px;line-height:1.55;color:{INK};padding:10px 14px;background:{SOFT};'
            f'border-left:4px solid {ACCENT};">{e(b["takeaway"])}</td></tr>']
    if b["comment"]:
        body += [_heading(t["comment"], 14, 16),
                 f'<tr><td style="{FONT}font-size:14px;font-style:italic;color:{INK};">{e(b["comment"])}</td></tr>']
    body.append(_heading(t["developments"]))
    for n, d in enumerate(b["developments"], 1):
        body.append(
            f'<tr><td style="padding:4px 0 10px;"><table role="presentation" cellpadding="0" cellspacing="0"><tr>'
            f'<td valign="top" style="{FONT}font-size:14px;font-weight:700;color:{ACCENT};padding:0 10px 0 0;">{n}.</td>'
            f'<td style="{FONT}font-size:14px;line-height:1.5;color:{INK};">{e(d["text"])}'
            + (f'<div style="font-size:12px;color:{MUTED};padding-top:3px;">{e(d["values"])}</div>' if d["values"] else "")
            + f'<div style="font-size:12px;color:{MUTED};padding-top:3px;"><i>{e(t["interpretation"])}:</i> '
              f'{e(d["why"])}</div></td></tr></table></td></tr>')
    body.append(_heading(t["actions"]))
    body += [f'<tr><td style="{FONT}font-size:14px;line-height:1.5;color:{INK};padding:3px 0 6px;">'
             f'<span style="color:{ACCENT};font-weight:700;">→</span>&nbsp; {e(a)}</td></tr>' for a in b["actions"]]
    for title, blocks in detail_pages(ctx):
        body.append(f'<tr><td style="page-break-before:always;padding-top:30px;border-bottom:2px solid {ACCENT};'
                    f'{FONT}font-size:17px;font-weight:700;color:{ACCENT};padding-bottom:6px;">{e(title)}</td></tr>')
        body += [_block_html(block, lang) for block in blocks]
    rows.append('<tr><td style="padding:4px 22px 18px;"><table role="presentation" width="100%" cellpadding="0" '
                'cellspacing="0">' + "".join(body) + "</table></td></tr>")
    rows.append(f'<tr><td style="{FONT}font-size:12px;color:{MUTED};text-align:center;padding:14px;'
                f'border-top:1px solid {LINE};">{e(t["footer"])}</td></tr>')
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(b["title"])}</title></head>'
            f'<body style="margin:0;padding:0;background:#eef0ee;">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef0ee;">'
            f'<tr><td align="center" style="padding:20px 8px;">'
            f'<table role="presentation" width="680" cellpadding="0" cellspacing="0" '
            f'style="max-width:680px;width:100%;background:#ffffff;border-radius:8px;">'
            + "".join(rows) + "</table></td></tr></table></body></html>")


# ---------------------------------------------------------------- Markdown (for debugging) and EML
def to_markdown(ctx: dict) -> str:
    lang = ctx["cfg"]["language"]
    t, b = TEXT[lang], brief(ctx)
    out = [f"# {b['title']}", f"_{b['mode']}_", ""]
    out += [" | ".join(f"**{c['label']}** {c['value']} ({c['change']})" for c in b["cards"]), ""]
    out += [f"## {t['takeaway']}", "", b["takeaway"], ""]
    if b["comment"]:
        out += [f"## {t['comment']}", "", f"_{b['comment']}_", ""]
    out += [f"## {t['developments']}", ""]
    for n, d in enumerate(b["developments"], 1):
        out += [f"{n}. {d['text']}" + (f"  \n   {d['values']}" if d["values"] else "")
                + f"  \n   _{t['interpretation']}:_ {d['why']}"]
    out += ["", f"## {t['actions']}", ""] + [f"- {a}" for a in b["actions"]] + [""]
    for title, blocks in detail_pages(ctx):
        out += [f"## {title}", ""]
        for block in blocks:
            if block[0] == "h3":
                out += [f"### {block[1]}", ""]
            elif block[0] == "p":
                out += [block[1], ""]
            elif block[0] == "list":
                out += [f"- {x}" for x in block[1]] + [""]
            else:
                out += ["| " + " | ".join(block[1]) + " |", "|" + "---|" * len(block[1])]
                out += ["| " + " | ".join(row) + " |" for row in block[2]] + [""]
    out += ["---", f"_{t['footer']}_", ""]
    return "\n".join(out)


def to_eml(ctx: dict, html_text: str, markdown: str) -> bytes:
    """A draft e-mail with the same HTML. X-Unsent makes Outlook open it as an editable draft; nothing is sent."""
    msg = EmailMessage()
    msg["Subject"] = brief(ctx)["title"]
    msg["To"] = RECIPIENT
    msg["X-Unsent"] = "1"
    msg.set_content(markdown)
    msg.add_alternative(html_text, subtype="html")
    return bytes(msg)


def render_all(ctx: dict) -> dict[str, bytes]:
    """All formats in memory (used by the CLI and the review UI)."""
    html_text, markdown = to_html(ctx), to_markdown(ctx)
    return {"html": html_text.encode("utf-8"), "eml": to_eml(ctx, html_text, markdown),
            "md": markdown.encode("utf-8")}


def write_reports(ctx: dict, out_dir: Path, suffix: str = "") -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    base = out_dir / f"weekly_report_{ctx['kpis']['week']}{suffix}"
    paths = []
    for ext, content in render_all(ctx).items():
        path = base.with_name(f"{base.name}.{ext}")
        path.write_bytes(content)
        paths.append(path)
    return paths
