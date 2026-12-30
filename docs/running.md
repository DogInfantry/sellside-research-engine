# Run it, change it, deploy it

The four commands in the [README](../README.md#quick-start) are enough for the dashboard. This page has the rest.

## Virtual environment and SEC contact

Use a venv (`python -m venv .venv`, then `source .venv/bin/activate` or `.venv\Scripts\activate` on Windows). SEC asks API users for contact details: `export SEC_USER_AGENT="Your Name you@example.com"` (PowerShell: `$env:SEC_USER_AGENT="Your Name you@example.com"`). Without a contact address SEC refuses the requests, and the pipeline takes all company figures from Yahoo Finance instead.

## Research note

`python main_v2.py build-all --as-of 2026-09-24` fetches data and writes the HTML note, PDF and Markdown note to `outputs/`. Options: `--dry-run` checks the date, `SEC_USER_AGENT`, the output dir and the WeasyPrint/Plotly installs without fetching; `--quiet` hides progress bars; `--formats html,pdf,markdown` picks outputs. Without WeasyPrint the PDF falls back to HTML.

## Two step dashboard build

`python main_v2.py fetch-all --as-of D` then `python export_dashboard_data.py --as-of D --skip-fetch`. `--as-of` defaults to today.

## Deploy your own copy

1. Fork the repo.
2. Import the fork in Vercel. `vercel.json` makes it a static site with no build step.
3. Enable Actions in the fork so `refresh-data.yml` commits fresh data every weekday (an optional `SEC_USER_AGENT` secret is used when set).

Copies must keep the [license](../LICENSE) and the [NOTICE](../NOTICE) file. `NOTICE` also asks for credit to the original repository.

## Outputs

- **Dashboard JSON**: `dashboard_data.json`, read by the live dashboard
- **HTML research note**: navy and gold template. The v2 pipeline fills the summary, macro, ECB, sectors, risk, the screen with house and Street ratings, stock highlights, valuation, earnings dates and takeaways, and commentary when transcripts are cached
- **PDF**: WeasyPrint, with an HTML fallback
- **Markdown note**: macro, sectors, ECB, screen leaders with both ratings, earnings dates, reverse DCF, takeaways, and commentary when cached
- **PNG charts** (150 DPI) in `outputs/charts/`

## Customization and analyst overlays

- **Universe**: edit `DEFAULT_US_TICKERS` in `trg_workbench/config.py`
- **Factor weights**: change the `.mean(axis=1)` in `build_research_dataset` (`trg_workbench/analytics/screening.py`)
- **DCF assumptions**: `BASE_FADE`, `MIN_RONIC`, `EQUITY_PREMIUM`, `COST_OF_DEBT` and the scenario shifts in `trg_workbench/analytics/valuation.py`
- **Analyst views** (v1 `main.py` reports only): copy `data/analyst_views_template.csv` to `data/analyst_views.csv`

| Column | Example | Description |
|---|---|---|
| `ticker` | `AAPL` | Matched case insensitively against the universe |
| `stance` | `Buy`, `Hold`, `Sell`, `Overweight`, `Underweight`, `Positive`, `Negative`, `Neutral` | Rating used in discretionary scoring |
| `conviction` | `1` to `5` | Normalized by dividing by 5 |
| `thesis` | `Services mix supports margin expansion` | Core thesis |
| `catalyst` | `June WWDC AI updates` | Near term catalyst |
| `risk` | `China demand weakness` | Key downside risk |
| `client_angle` | `High-quality mega-cap defensiveness` | Client framing |
| `management_access_note` | `Investor meetings requested after earnings` | Management access context |

## File map

| Path | Role |
|---|---|
| `main_v2.py` | CLI: `fetch-all`, `build-report`, `build-all`, `--dry-run`, `--quiet` |
| `main.py` | v1 CLI: `fetch-data`, `build-daily`, `build-weekly`, `build-kpis`, `build-all`, analyst overlays |
| `trg_workbench/pipeline_v2.py` | Orchestration: `fetch_data_v2`, `value_ticker`, `value_bank`, `build_research_report_v2` |
| `trg_workbench/pipeline.py` | v1 fetch (market, SEC, ECB), called by v2 |
| `trg_workbench/analytics/screening.py` | `build_research_dataset` (factor scores, analyst targets, earnings dates), `top_screen_candidates` |
| `trg_workbench/analytics/valuation.py` | WACC, DCF scenarios, value grid, reverse DCF, football field, `build_comps_table`, `peer_prices`, `residual_income_value` |
| `trg_workbench/analytics/risk.py` | Vol, beta, Sharpe, Sortino, drawdown, VaR/CVaR |
| `trg_workbench/analytics/summaries.py` | Catalyst calendar and report summaries |
| `trg_workbench/sources/` | Yahoo market data (`fetch_quarterly`, `fetch_sentiment`), SEC, ECB, US macro (Yahoo plus FRED) |
| `trg_workbench/industry.py` | Outside figures per industry: the table of series, the fetch and the card's values |
| `trg_workbench/llm/` | Transcript fetch and keyword heuristic commentary (no LLM calls) |
| `trg_workbench/reporting/` | Charts, HTML/PDF/Markdown renderers, Jinja templates |
| `trg_workbench/calls.py` | House rating rule and the append only call log |
| `trg_workbench/scorecard.py` | What the logged calls earned, marks on the price chart, what changed since the last call |
| `export_dashboard_data.py` | Builds `dashboard_data.json`; `--log-calls` (CI only) appends to `calls.csv` |
| `calls.csv` | Call log: one house and one Street row per name and price date |
| `index.html` | Dashboard (single file, JSON loaded at runtime) |
| `vercel.json` | Static build: `index.html`, `dashboard_data.json`, `robots.txt`, `sitemap.xml`, `llms.txt`, preview image |
| `.github/workflows/refresh-data.yml` | Weekday data refresh |
| `tests/` | pytest suite |

## Testing

```bash
pytest -q
```

Covers SEC XBRL extraction, ECB normalization, screening, TTM operating profit, DCF inputs and scenarios, reverse DCF and base rates, residual income, comps and sector peer medians, the football field, exact date return windows, quarterly TTM and DuPont, sentiment, the house rating rule, the call log, the scorecard and its no hindsight rule, the industry figures (exact year ago periods, late and missing data, a failing source), the dashboard JSON export, commentary extraction, templates and charts. They run on every pull request (`.github/workflows/tests.yml`).
