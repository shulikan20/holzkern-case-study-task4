# Weekly Marketing Brief: prototype

A small working prototype built for a job case study with Holzkern, an Austrian direct-to-consumer brand
(watches, jewellery, natural materials). It turns the weekly exports from Meta Ads, Google Ads, Shopify
and an attribution tool into a **draft** marketing brief for the CMO. The CMO reviews, edits and approves it.
The system never sends anything itself. All data in this repository is generated dummy data.

**Live demo:** https://holzkern-case-study-task4-3urwfwm9gjxpwayi9lsbbe.streamlit.app/
(click *Use sample data*, then *Run analysis*).

**See the output without running anything:** [`docs/sample_report/`](docs/sample_report/) (HTML + Markdown).

![Review UI](docs/screenshots/1_review.png)

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env              # put a DeepSeek (or other OpenAI-compatible) key in LLM_API_KEY
python -m src.main --week 2026-W47            # AI insights
python -m src.main --week 2026-W47 --no-llm   # rule-based insights, no API call
python -m src.main --data-dir data/broken     # shows the data-quality checks and stops
streamlit run app.py                           # reviewer UI
pytest
```

The CLI writes `out/weekly_report_2026-W47.html` (main), `.eml` (the same HTML as a draft that opens in
Mail / Outlook) and `.md` (for debugging). `python data/make_dummy.py` regenerates the dummy data.

## How it works

![Architecture](docs/architecture.png)

Solid arrows are the default path; dashed arrows are fallbacks, the stop on blocking issues, and configuration.
Every box names the file that implements it ([interactive version](docs/architecture.html)).

1. **Load** (`load.py`): read the CSVs, rename columns to one standard schema, pick this week and last week.
2. **Validate** (`validate.py`): a missing required column stops the run. Everything else becomes a note in the report.
3. **Compute** (`metrics.py`, `creatives.py`): every number is calculated in Python. That covers business (Shopify), media (platforms), attribution and blended KPIs, week-over-week alerts, and creative signals per hook / visual / CTA.
4. **Write** (`narrative.py`): only the computed JSON goes to the LLM, which returns sentences without numbers. A guard drops any text containing a digit, an unknown metric, or advice to move budget between channels. Python inserts the values. With the LLM off, template text is used instead.
5. **Review and render** (`app.py`, `review.py`, `render.py`): the CMO approves, edits or rejects each insight. Only approved or edited items reach the email-safe HTML brief, and the decisions are stored as JSON.

| File | One sentence |
| --- | --- |
| `config.yaml` | Week, thresholds, language, excluded campaigns, LLM settings. |
| `data/make_dummy.py` | Generates two weeks of seeded dummy exports plus `data/broken/` with one error per file. |
| `src/load.py` | Reads CSVs, unifies column names, lists paid channels, finds ISO week bounds. |
| `src/validate.py` | Returns data-quality issues as blocking / warning / info. |
| `src/metrics.py` | One dict of small KPI functions; this week, last week, change, alerts and a noise check for rates. |
| `src/creatives.py` | Scores each hook / visual / CTA only on the metrics it can drive, with ads count and sample size. |
| `src/narrative.py` | LLM takeaway + insights behind a guard, or rule-based templates as the fallback. |
| `src/pipeline.py` | The two pipeline steps (check, analyse), shared by the CLI and the UI. |
| `src/review.py` | Applies approve / edit / reject decisions and saves them to `out/review_<week>.json`. |
| `src/render.py` | Executive Brief + detailed pages as email-safe HTML, EML draft and Markdown. |
| `src/main.py` | Command line entry point. |
| `app.py` | Streamlit reviewer UI on top of the same pipeline; contains no business logic. |
| `tests/` | KPI formulas, pp changes, broken data, creative mapping, the guard, review decisions. |
| `docs/architecture.html` | Diagram of the system as built (`architecture.png` for documents). |

### The report

- **Page 1, Executive Brief** (readable in a minute): four KPI cards (net revenue, paid media spend, Paid MER, new-customer CAC) with a green / red / grey arrow, the executive takeaway, up to three key developments with their values, and up to three recommended actions.
- **Page 2, Business & marketing performance:** business, paid-media, attribution and blended KPIs, platform vs attribution ROAS, and all alerts.
- **Page 3, Creative insights & data quality:** hooks / visuals / CTAs with ads count, purchases and status, then the data-quality notes and the methodology.

![Report preview](docs/screenshots/2_preview.png)

## Demo (UI)

```bash
streamlit run app.py
```

1. **Data:** click *Use sample data*, *Use broken sample* (shows the checks live), or upload the five CSVs. Then pick the week, the report language and whether AI insights are on.
2. **Data quality** is shown first. A blocking issue stops the run with a clear message.
3. **Review:** each insight is a card with the observation, the possible explanation (labelled *Interpretation, to be checked by CMO*), the suggested action and the 🔒 Python-computed values. For each card: *Approve*, *Edit* or *Reject*.
   - Edits change only the text. Digits are refused, because the numbers come from the data: if a number is wrong, fix the data or the formula and rebuild.
   - The executive takeaway can be edited, the recommended actions reordered, and a CMO comment added.
4. **Preview** of the final e-mail with only the approved or edited items.
5. **Clear results** (next to *Run analysis*) empties the run and all review decisions but keeps the data and settings. Use it to show the same week with and without the LLM: run with *AI insights* on, clear, switch the toggle off, run again.
6. **Export:** download the HTML and the EML draft. The decisions are saved to `out/review_<week>.json` (item, decision, original text, edited text, timestamp). This is the start of a feedback dataset.

![Validation stop](docs/screenshots/3_validation.png)

## Definitions

The three views (Shopify, platforms, attribution tool) are shown side by side and never added together.

- **Net revenue** = Shopify revenue of orders that were not refunded. Duplicate order IDs count once.
- **Refund rate** = refunded orders / all orders placed in the week. It counts orders, not revenue. Refunds of the latest week are still incomplete, so the rate rises as late refunds arrive.
- **New customer** = the customer's first order ever, using the full order history.
- **Paid MER** = Shopify net revenue / paid media spend (Meta + Google, minus `excluded_campaigns`).
- **Blended paid new-customer CAC** = paid media spend / new customers.
- **Estimated contribution after paid media** = net revenue - COGS (kept orders) - shipping (all orders) - paid media spend.
  **Not included:** payment fees, fulfilment, return handling, other variable costs.
- **Platform ROAS** = platform-reported conversion value / platform spend. **Attribution ROAS** = attribution-tool revenue / platform spend.
- **Changes:** rates (refund rate) change in percentage points ("+2.31 pp"), all other KPIs relatively.
- **Alerts:**
  - A relative change above `alert_threshold` (20%) or a rate change above `pct_alert_pp` (1.5 pp) becomes an alert.
  - Rate alerts also get a two-proportion z-test. If |z| < 1.96 the change may be chance at this sample size: the alert is flagged, listed last, and the LLM is told not to lead with it.
- **Creatives:** each element is judged only on what it can drive.
  - Hooks: hook rate (3-second views / impressions, video only), outbound CTR, CPA.
  - Visuals: hold rate (ThruPlays / 3-second views, video only), outbound CTR, CPA.
  - CTAs: outbound CTR, CVR (purchases / outbound clicks), CPA.
  - Fewer than 10 purchases means "insufficient data". A value must beat the average by 5% to be "leading, directional". Nothing is ever called a winner.

## Why this problem

Building the weekly performance e-mail by hand takes the CMO about 90 minutes every Monday. That is about
**75 hours a year** (50 working weeks) spent copying numbers between four tools under deadline. Those numbers
mix platform-reported and real revenue and are hard to reproduce. The prototype makes the numbers
reproducible and keeps the views apart. The CMO keeps only the part that needs judgement: checking the
interpretation and deciding what goes out.

## Where it breaks

- **Real APIs instead of CSVs:** authentication, rate limits and late data (Sunday is often incomplete on Monday morning).
- **Different attribution windows per tool,** so platform, attribution and Shopify numbers never match exactly. The report shows them side by side instead of reconciling them.
- **Refunds land weeks later,** so last week's net revenue and refund rate change after they were reported.
- **Ads without metadata or the naming convention** cannot be analysed (they show up as `unknown`).
- **Confounding in creatives:** hooks, visuals and CTAs are not balanced across ads (e.g. gift hooks run mostly in one campaign). The per-element results are directional, not causal. A clean read needs a structured test.
- **ROAS is not incrementality.** Google search captures demand that other channels created, so the system never recommends moving budget between channels. The guard drops such advice, but it is a keyword check: it catches the usual phrasings, not every possible wording.
- **The guard stops invented numbers, not wrong interpretations.** That is why every explanation is labelled for the CMO to check, and why nothing reaches the e-mail without a review decision.
- **Review UI:** single user, no login, no approval history beyond the JSON file. Reviewing a week again overwrites `out/review_<week>.json`.
- **Small samples:** the noise check exists only for rates. Relative changes of small numbers can still look dramatic.
- **Currencies:** everything assumes EUR.
- **Data protection:** sending revenue data to an external LLM provider needs a data-processing check (DPA, region). With `llm.enabled: false` nothing leaves the machine.

## How to change

Each change touches one place.

| Change | Where |
| --- | --- |
| Add a metric (e.g. CPC) | `src/metrics.py`: one entry in `metric_definitions()`, e.g. `"cpc_meta": Metric("Meta CPC", "Meta CPC", "media", "eur", "down", lambda w: safe_div(channel_spend(w, "meta"), w.platforms["meta"]["clicks"].sum()))` |
| Alert threshold 20% → 10% | `config.yaml`: `alert_threshold: 0.10` (rates: `pct_alert_pp`) |
| Add a channel (e.g. TikTok) | Add `data/tiktok_ads.csv` with the platform schema (`date, campaign, spend, clicks, conversions, conversion_value`) and `"tiktok": "tiktok_ads.csv"` to `PAID_CHANNELS` in `src/load.py`. KPIs, tables and the UI uploader pick it up. |
| Report in German | `config.yaml`: `language: de` (or the switch in the UI) |
| Exclude a campaign from Paid MER (and CAC) | `config.yaml`: `excluded_campaigns: [brand]` |
| Change the reported week | `config.yaml`: `week: 2026-W46`, `--week 2026-W46`, or the UI selector |
| LLM off / other model | `config.yaml`: `llm.enabled: false` (or `--no-llm` / the UI toggle), `llm.model`, `llm.base_url` |

Rule-based insights are also used automatically if `LLM_API_KEY` is missing, the API call fails or the
guard rejects every item. The report header says which mode produced the insights.

## Scope

| MVP (now) | Future |
| --- | --- |
| CSV inputs | API integrations, scheduled runs |
| Basic validation, threshold alerts, noise check for rates | Anomaly detection on history |
| KPI + week-over-week | Longer trends, seasonality |
| Creative signals per element | Creative library, structured creative tests |
| LLM insights with guard, human review | Learning from accepted / rejected insights (review JSON) |
| HTML / EML / MD draft, Streamlit review | Approval workflow with login and history |
