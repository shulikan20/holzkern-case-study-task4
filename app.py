"""Reviewer UI: streamlit run app.py

Upload or pick data -> check data quality -> review each AI insight -> preview -> export.
All calculations come from the existing pipeline (src/pipeline.py); review logic lives in src/review.py.
"""
import copy
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
import yaml

from src.load import OTHER_SOURCES, PAID_CHANNELS, load_all
from src.pipeline import ROOT, analyse, available_weeks, check, load_env
from src.render import fmt, fmt_change, render_all
from src.review import apply_review, edit_problem, review_record, save_review

SOURCES = {**PAID_CHANNELS, **OTHER_SOURCES}
SOURCE_LABELS = {"meta": "Meta Ads", "google": "Google Ads", "shopify_orders": "Shopify orders",
                 "attribution": "Attribution tool", "creative_metadata": "Creative metadata"}
ACCENT = "#2d5a46"

st.set_page_config(page_title="Weekly Brief Review", page_icon="📊", layout="centered")
st.markdown(f"""<style>
.block-container {{max-width: 860px; padding-top: 2.5rem; padding-bottom: 4rem;}}
h1, h2, h3 {{letter-spacing: -0.01em;}}
.step {{color: {ACCENT}; font-size: 0.78rem; font-weight: 700; letter-spacing: 0.12em; text-transform: uppercase;
        margin: 2.2rem 0 0.2rem;}}
.values {{color: #5b6470; font-size: 0.85rem;}}
.label {{color: #5b6470; font-size: 0.78rem; margin-bottom: -0.4rem;}}
[data-testid="stHeaderActionElements"] {{display: none;}}
</style>""", unsafe_allow_html=True)

load_env()
state = st.session_state
state.setdefault("data_dir", None)
state.setdefault("result", None)


def step(n: int, title: str):
    st.markdown(f'<div class="step">Step {n}</div>', unsafe_allow_html=True)
    st.subheader(title)


def reset_review():
    for key in [k for k in state if str(k).startswith(("decision_", "edit_", "ts_"))] + \
               ["takeaway", "order", "comment"]:
        state.pop(key, None)
    state.result = None  # keep the key: the rest of this run still reads it


def use(path: Path, label: str):
    state.data_dir, state.data_label = path, label
    reset_review()


# ---------------------------------------------------------------- header + settings
st.title("Weekly Marketing Brief")
st.caption("Draft for CMO review. Numbers are computed in Python; the AI only writes the sentences.")

cfg = yaml.safe_load((ROOT / "config.yaml").read_text())

# ---------------------------------------------------------------- 1 data
step(1, "Data")
c1, c2 = st.columns(2)
if c1.button("Use sample data", use_container_width=True):
    use(ROOT / "data", "Sample data")
if c2.button("Use broken sample", use_container_width=True):
    use(ROOT / "data" / "broken", "Broken sample (shows the checks)")

with st.expander("…or upload your own CSV exports"):
    cols = st.columns(2)
    uploads = {name: cols[i % 2].file_uploader(SOURCE_LABELS.get(name, name), type="csv", key=f"up_{name}")
               for i, name in enumerate(SOURCES)}
    if all(uploads.values()) and st.button("Use uploaded files", type="primary"):
        folder = Path(tempfile.mkdtemp(prefix="weekly_report_"))
        for name, file in uploads.items():
            (folder / SOURCES[name]).write_bytes(file.getvalue())
        use(folder, "Uploaded files")
    elif not all(uploads.values()):
        st.caption(f"{sum(bool(u) for u in uploads.values())} of {len(SOURCES)} files uploaded.")

if not state.data_dir:
    st.info("Choose the sample data or upload the five exports to start.")
    st.stop()

frames = load_all(state.data_dir)
weeks = available_weeks(frames) or [cfg["week"]]
st.success(f"Data: {state.data_label}")
s1, s2, s3 = st.columns([1.2, 1, 1])
week = s1.selectbox("Week", weeks, index=weeks.index(cfg["week"]) if cfg["week"] in weeks else 0)
language = s2.radio("Report language", ["en", "de"], horizontal=True,
                    index=["en", "de"].index(cfg["language"]))
use_llm = s3.toggle("AI insights (LLM)", value=cfg["llm"]["enabled"])
cfg["language"], cfg["llm"]["enabled"] = language, use_llm

settings = (str(state.data_dir), week, language, use_llm)
r1, r2 = st.columns([3, 1])
run = r1.button("Run analysis", type="primary", use_container_width=True)
# Clears the run and all review decisions but keeps the data and settings, e.g. to rerun with the LLM off.
r2.button("Clear results", on_click=reset_review, use_container_width=True)
if run:
    reset_review()
    issues, blocking = check(frames, week, cfg)
    with st.spinner("Computing KPIs and writing insights…"):
        ctx = None if blocking else analyse(frames, week, cfg, issues)
    state.result = {"settings": settings, "issues": issues, "blocking": blocking, "ctx": ctx}

result = state.get("result")
if not result:
    st.stop()
if result["settings"] != settings:
    st.warning("Settings changed since the last run. Run the analysis again to update the report.")

# ---------------------------------------------------------------- 2 data quality
step(2, "Data quality")
icons = {"blocking": "⛔", "warning": "⚠️", "info": "ℹ️"}
if not result["issues"]:
    st.write("No issues found.")
for issue in result["issues"]:
    st.markdown(f"{icons[issue['level']]} **{issue['level'].capitalize()}** · {issue['message']}")
if result["blocking"]:
    st.error("The run stopped because of a blocking issue. Fix the export (or the column mapping in "
             "`src/load.py`) and run again. No report was produced.")
    st.stop()

ctx = result["ctx"]
insights, kpis, week = ctx["insights"], ctx["kpis"]["kpis"], ctx["kpis"]["week"]
lang = ctx["cfg"]["language"]

# ---------------------------------------------------------------- 3 review
step(3, "Review insights")
mode = f"AI insights · {insights['model']}" if insights["mode"] == "ai" else "Rule-based insights"
st.caption(f"{mode}. Approve, edit or reject each insight. Only approved or edited insights reach the report. "
           "Numbers are locked: if one is wrong, fix the data or the formula and run again.")
if insights["notes"]:
    with st.expander("Guard and fallback notes"):
        for note in insights["notes"]:
            st.write(f"- {note}")

decisions = {}
for i, item in enumerate(insights["items"]):
    with st.container(border=True):
        st.markdown(f"**{i + 1}. {item['observation']}**")
        st.markdown('<div class="label">Interpretation, to be checked by CMO</div>', unsafe_allow_html=True)
        st.write(item["possible_explanation"])
        st.markdown('<div class="label">Suggested action</div>', unsafe_allow_html=True)
        st.write(item["suggested_action"])
        if item["metric_keys"]:
            values = " · ".join(f"{kpis[k][f'label_{lang}']}: {fmt(kpis[k]['current'], kpis[k]['unit'], lang)} "
                                f"({fmt_change(kpis[k], lang)})" for k in item["metric_keys"])
            st.markdown(f'<div class="values">🔒 {values}</div>', unsafe_allow_html=True)
        choice = st.segmented_control("Decision", ["Approve", "Edit", "Reject"], key=f"decision_{i}",
                                      label_visibility="collapsed")
        if choice and f"ts_{i}_{choice}" not in state:
            state[f"ts_{i}_{choice}"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        timestamp = state.get(f"ts_{i}_{choice}")
        if choice == "Edit":
            edited, ok = {}, True
            for field, label in [("observation", "Observation"), ("possible_explanation", "Possible explanation"),
                                 ("suggested_action", "Suggested action")]:
                edited[field] = st.text_area(label, value=item[field], key=f"edit_{i}_{field}", height=80)
                problem = edit_problem(edited[field])
                if problem:
                    st.error(problem)
                    ok = False
            if ok:
                decisions[i] = {"decision": "edited", "edited": edited, "timestamp": timestamp}
        elif choice:
            decisions[i] = {"decision": {"Approve": "approved", "Reject": "rejected"}[choice],
                            "timestamp": timestamp}

pending = len(insights["items"]) - len(decisions)
if pending:
    st.caption(f"{pending} insight(s) still without a decision; they are left out of the report.")

st.markdown("##### Executive takeaway")
takeaway = st.text_area("Executive takeaway", value=insights["takeaway"], key="takeaway", height=90,
                        label_visibility="collapsed")
if problem := edit_problem(takeaway):
    st.error(problem)
    takeaway = insights["takeaway"]

kept = [i for i in range(len(insights["items"])) if decisions.get(i, {}).get("decision") in ("approved", "edited")]
state.setdefault("order", [])
order = [i for i in state.order if i in kept] + [i for i in kept if i not in state.order]
state.order = order
st.markdown("##### Recommended actions (order)")
if not order:
    st.caption("Approve or edit an insight to see its action here.")
for pos, i in enumerate(order):
    text = (decisions[i].get("edited") or insights["items"][i])["suggested_action"]
    a, b, c = st.columns([12, 1, 1])
    a.markdown(f"{pos + 1}. {text}")
    if b.button("↑", key=f"up_{i}", disabled=pos == 0):
        order[pos - 1], order[pos] = order[pos], order[pos - 1]
        st.rerun()
    if c.button("↓", key=f"down_{i}", disabled=pos == len(order) - 1):
        order[pos + 1], order[pos] = order[pos], order[pos + 1]
        st.rerun()

st.markdown("##### CMO comment")
comment = st.text_area("CMO comment", key="comment", height=70, label_visibility="collapsed",
                       placeholder="Optional note shown at the top of the brief")

# ---------------------------------------------------------------- 4 preview
reviewed = copy.deepcopy(ctx)
reviewed["insights"] = apply_review(insights, decisions, takeaway, order, comment)
files = render_all(reviewed)

step(4, "Preview")
components.html(files["html"].decode("utf-8"), height=900, scrolling=True)

# ---------------------------------------------------------------- 5 export
step(5, "Export")
record = review_record(week, insights, decisions, takeaway, order, comment)


def save():
    state.saved_to = save_review(record, ROOT / "out")


e1, e2, e3 = st.columns(3)
e1.download_button("Download HTML", files["html"], f"weekly_report_{week}.html", "text/html",
                   on_click=save, use_container_width=True)
e2.download_button("Download EML draft", files["eml"], f"weekly_report_{week}.eml", "message/rfc822",
                   on_click=save, use_container_width=True)
e3.button("Save review decisions", on_click=save, use_container_width=True, type="primary")
if state.get("saved_to"):
    st.caption(f"Review decisions saved to `{Path(state.saved_to).relative_to(ROOT)}`. "
               "The system never sends the e-mail; open the EML draft and send it yourself.")
