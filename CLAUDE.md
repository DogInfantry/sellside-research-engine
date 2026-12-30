# CLAUDE.md

Shared project notes for anyone (human or AI assistant) working in this repo. Keep it to durable facts: architecture, file map, gotchas.

## Project
Sell-side research engine: a Python pipeline that fetches market, SEC and macro data, screens stocks, runs DCF / reverse DCF / risk analytics, and writes research notes. A static dashboard (`index.html`) is deployed on Vercel at https://sellside-research-engine.vercel.app and reads `dashboard_data.json`.

Stack: Python 3.12 (pandas, yfinance, scipy, plotly, matplotlib, weasyprint), vanilla JS with Plotly from cdnjs, Vercel static hosting, GitHub Actions.

## Architecture
```
python main_v2.py fetch-all --as-of D     -> data/normalized/*_D.csv   (gitignored)
python export_dashboard_data.py --as-of D --skip-fetch -> dashboard_data.json (committed)
                                 --log-calls (CI only) -> calls.csv (committed, append only)
index.html fetch('dashboard_data.json')   -> renders the dashboard
python main_v2.py build-report --as-of D  -> outputs/research_note_D.html (gitignored)
```
- One valuation path: `trg_workbench/pipeline_v2.py::value_ticker()` is used by both the report and the dashboard export, and `value_bank()` covers banks, brokers and insurers (residual income). Do not reimplement DCF logic elsewhere.
- Deploys: the Vercel Git integration deploys every push to `main` and a preview for every PR. There is no deploy workflow (the old token-based one was removed).
- Data refresh: `.github/workflows/refresh-data.yml` runs weekdays at 22:00 UTC (plus manual dispatch). It runs on `main` only, fetches, exports with `--log-calls`, validates the JSON strictly, and commits `dashboard_data.json` and `calls.csv` as github-actions[bot] only if they changed. That push triggers the deploy.
- Tests: `.github/workflows/tests.yml` runs `pytest -q` on every PR.

## File Map
| Path | Role |
|---|---|
| `main_v2.py` | CLI: `fetch-all`, `build-report`, `build-all`, `--dry-run` checks |
| `trg_workbench/pipeline_v2.py` | Orchestration: `fetch_data_v2`, `operating_ttm`, `value_ticker`, `value_bank`, `value_universe` (every value plus the house rating, shared by the note and the export), `note_rows` (the note's tables), `build_research_report_v2`, `_load_*` helpers |
| `trg_workbench/pipeline.py` | v1 fetch (market, SEC, ECB), called by v2 |
| `trg_workbench/analytics/screening.py` | `build_research_dataset` (factor scores 0..1, analyst targets, earnings dates), `top_screen_candidates` |
| `trg_workbench/analytics/valuation.py` | `derive_dcf_inputs`, `nopat_dcf` (the one DCF function), `scenario_analysis`, `dcf_sensitivity`, `reverse_dcf`, `base_rate`, `football_field`, `build_comps_table` (peer multiples from the security master), `peer_prices` (the price at each peer's multiple) |
| `trg_workbench/analytics/risk.py` | `build_risk_table` (vol, beta, Sharpe, Sortino, drawdown, VaR/CVaR 1d) |
| `trg_workbench/analytics/summaries.py` | `build_catalyst_calendar` and report summaries |
| `trg_workbench/calls.py` | House rating (`house_ratings`: thirds by rank plus the flicker rule), `MODEL_VERSION`, and the call log (`call_rows`, `append_calls`, `last_house_ratings`) |
| `trg_workbench/scorecard.py` | `scorecard` (baskets from the log), `first_close_after` (the no hindsight rule), `rating_marks`, `what_changed`, `last_street_change` |
| `trg_workbench/industry.py` | Outside figures per industry, context only: `SERIES` (label, unit, normal delay, why), `INDUSTRIES` (Yahoo industry to series and note), `fetch_industry`, `figure`, `industry_block` (shared by the export and the note) |
| `trg_workbench/llm/` | Transcript fetch + heuristic commentary (`build_management_commentary`) |
| `trg_workbench/reporting/` | Charts, HTML/PDF/Markdown renderers, Jinja templates |
| `trg_workbench/sources/` | Market (yfinance; also writes debt, cash, beta and short interest to the security master; `fetch_quarterly` for reported quarters and Yahoo's trailing 12 months, `fetch_sentiment` for EPS revisions, surprises, recommendations and insider activity), SEC, ECB, US macro (Yahoo, plus FRED for the 2Y) |
| `export_dashboard_data.py` | Builds `dashboard_data.json` for all 21 names in house rank order: `ticker_block`, `house_block`, `sector_context` (comps vs peer median), `sector_block`, `pe_growth_fit`, `quarterly_block`, `sentiment_block`, `macro_block`, `scorecard_block`, and the first screen: `what_if` (slider grid, also the runs in both charts), `peer_prices`, `case_lines` (For and Against rules) |
| `calls.csv` | Permanent log of house and Street calls; columns are documented in the README |
| `index.html` | Dashboard (single file, JSON loaded at runtime). Its `<head>` carries the SEO tags (description, canonical, Open Graph, JSON-LD) and the footer has a static summary for crawlers that skip JS |
| `vercel.json` | Static build of `index.html`, `dashboard_data.json`, `robots.txt`, `sitemap.xml`, `llms.txt` and `docs/img/og.png`, filesystem first, then SPA fallback |
| `robots.txt`, `sitemap.xml`, `llms.txt` | Crawler and LLM discovery files served from the site root |
| `docs/img/` | README screenshots and GIF from the live dashboard; `og.png` (1280x640) is also the site's og:image |
| `CITATION.cff` | GitHub "Cite this repository" metadata |
| `tests/` | pytest suite (`pytest -q`), incl. `test_export_dashboard.py` |

## Gotchas
- Keep the legacy `builds` in `vercel.json`. Without it Vercel may auto-detect `requirements.txt` / `main.py` as a Python app. Any new static file the site serves must be added to `builds`, one explicit `src` per file (never a glob: `*.txt` would publish `requirements.txt`). A missing entry fails silently: the SPA fallback returns `index.html` with status 200.
- Export writes JSON with `allow_nan=False`. Missing values become `null` and render as `n/a`. Never fill gaps with invented numbers or placeholder text.
- `data/`, `outputs/`, `.venv/`, `.env*` are gitignored. A few old sample outputs are tracked; do not add new generated files.
- `.gitignore` has `/test_*.py` (root scratch scripts only); real tests live in `tests/`.
- Use Python 3.12 (CI does); newer versions may not satisfy `requirements.txt`. Local venv goes in `.venv/`.
- SEC CIKs change when a company reorganizes: XOM moved to a new filer in 2026 whose facts have no annual history. `PREDECESSOR_CIK` in `config.py` merges the old filer's financials in `fetch_companyfacts` (share counts stay the new filer's). If a name suddenly loses its SEC fundamentals, check for a new CIK first.
- SEC answers 403 unless `SEC_USER_AGENT` carries a contact address. The pipeline then falls back to Yahoo fundamentals for every name; `fundamentals_source` in the JSON, the page header and an Actions warning say so. CI reads the `SEC_USER_AGENT` repository secret.
- `derive_dcf_inputs` reads snake_case security-master columns (camelCase kept as fallback). Financial Services names get `net_debt = 0` on purpose: bank debt and cash are operating balances.
- DCF inputs: shares come from the security master (`impliedSharesOutstanding`, all share classes; SEC and `sharesOutstanding` count one class for GOOGL/META). The base is TTM EBIT, D&A and capex from `operating_ttm`: SEC first (`SECClient._operating_ttm`, stored as `ebit_ttm` etc. in the fundamentals CSV), else Yahoo's own trailing statement (`ttm_*` columns in `quarterly_{D}.csv`). One source and one end date for all three, never a mix; `ebit_basis` and `ebit_through` label it, and no positive EBIT means n/a. Growth is consensus +1y revenue growth (`revenue_growth_next_year`), trailing growth only as fallback. Beta is Blume adjusted. Banks, Capital Markets and Insurance (`BALANCE_SHEET_INDUSTRIES`) get no DCF (`value_ticker` returns None, dashboard shows n/a) and no EV multiples in the comps (their EV is not an enterprise value).
- The fade (`BASE_FADE`, bear 0.70, bull 0.85) is the most sensitive DCF input for fast growers and is shown on the page. `scenario_analysis` swaps the two fades when growth is below terminal growth, and shifts growth by 30% of its size: multiplying a decline by 1.3 made the bull case the worse one.
- SEC D&A tags differ per company: try the cash flow totals in `DA_CONCEPTS` order, then `Depreciation` plus `AmortizationOfIntangibleAssets` (MSFT, GOOGL). `Depreciation` alone understates AAPL and UNH. CAT's capex needs `PaymentsToAcquireEquipmentOnLease`, since its D&A covers leased equipment.
- Yahoo can miss one quarter (AMZN, June 2026) or a whole row ("Total Revenue" on 2026-12-28), so TTM operating figures and the FCF yield use `ttm_income_stmt` and `ttm_cashflow`, not a sum of quarters. A cached `quarterly_{D}.csv` without a newer column or without any revenue is refetched. Quarterly revenue falls back to gross profit plus cost of revenue, then (banks have neither) to "Operating Revenue", which is never used for a name where the two differ (META, JEF, LAZ, PJT).
- `ADVISORY_FIRMS` (LAZ, PJT) are not rated: `value_bank` returns None and the page says "Not rated".
- House rating: relative by design (thirds by rank of `value * (1 + cost of equity) / price - 1`), so an Overweight can be below its price and the page must say so. `rating` in the JSON is still the Street's; ours is `house`. Raise `MODEL_VERSION` in `calls.py` whenever a change moves the values or the rule.
- `calls.csv` is append only and permanent. Never edit, reorder or backfill it, and never commit house rows from a local run: only the refresh on `main` writes them. Local exports read it for the last ratings; test `--log-calls` with `--calls` pointing at a copy. No house rows are written when fewer than `MIN_RATED` (17) names have a value or the 10Y is the default (user decision). New columns need a migration, `append_calls` refuses a file with other columns.
- A late CI run can start while New York is trading, and Yahoo then returns a live price as the day's close. `_load_prices` cuts that day with `drop_unfinished_session` (it reads the prices' `retrieved_at`), for the export and the note.
- Yahoo can also leave out the newest day for every stock while the S&P 500 has it (2026-12-30, 02:33 UTC). `fetch_price_history` then waits a minute and downloads once more; if the stocks are still behind, `stale_close` in the export prints a warning on the Actions run. Rerun the refresh before the next New York close, or that day's calls never reach `calls.csv`.
- Industry figures (`industry.py`) are context: never use them in a value, rating, `case_lines` or `calls.csv`. Only add a FRED series whose page says "Public Domain: Citation Requested"; NFCI, Freddie Mac, ICE BofA and Realtors' series are not free to republish. Do not fake a browser user agent for FRED: it hangs or resets such requests, plain `requests` works.
- FRED leaves blanks for months that were never published (October 2025 CPI), so year over year looks up the date, never a row. `lag` in `SERIES` is each source's normal delay (checked against ALFRED vintages) and drives the "late" label. All periods are dated by their first day; FDIC quarter ends are converted.
- `industry_{D}.csv` in `data/normalized` keeps what was fetched; a second run for the same date asks only for the missing series. FDIC certificates are in `FDIC_BANKS`; the figures are for the bank subsidiary, and quarterly margins are `NIMYQ` (`NIMY` is year to date).
- Scorecard: a call counts from the first New York close after `recorded_at`, a day's return belongs to the rating at the close before it, and returns come from `market_prices_{D}.csv`, never from logged prices. `wins` stays None before `MIN_WINDOWS` (12) so no hit rate can leak. CI writes the JSON before it appends the day's rows, so today's call is in the tickers but not yet in the scorecard, which is right: it has no later close.
- The price fetch reaches back to the first row of `calls.csv`, but `_load_prices` returns the last `PRICE_DAYS` (400) unless `full=True`: Sharpe and drawdown use every row they get. `^SP500TR` is fetched with the stocks because `^GSPC` leaves out dividends.
- Holdings and conflicts: the page and docs state nothing about the project owner. That line is the owner's to write.
- Fundamentals source changes ranks: SEC and Yahoo operating profit differ for CVX, XOM and BLK, so `ebit_basis` is logged with every call.
- Benchmarks: the export reads the S&P 500 from `data/cache/us_macro_spx_{as_of}.csv` (written by the macro client during `fetch-all`) as the market column for risk beta and the `benchmarks` series; sector ETFs come from the XL* prices via `SECTOR_ETF` in `export_dashboard_data.py`. `vs_sector` medians come from `build_comps_table` over the whole US universe and exclude the stock itself.
- Yahoo drops single days per series (e.g. 09-22 for XLK and SPX but not XLE). Never count rows per series to build a window: read the closes on the window's exact first and last dates and show n/a when one is missing. `sector_block` does this over US sessions, the page's `relSeries` counts the stock's own sessions and looks up the ETF and S&P on those dates, and the 2s10s uses the last day both legs have (`spread_on_shared_dates`).
- Dashboard design system (`index.html`): one dark surface divided by 1px hairlines, no filled or rounded cards; cells carry the padding (`--gut`), rows only the line. One color per voice, everywhere: gold us, blue (`--street`) the Street, pink (`--peer`) peers, ivory the market price. Green and red mean up and down only, so ratings are plain words. Gold also marks the selected ticker. The three voice colors stay apart for color blind readers, but gold sits above the usual lightness band, so gold marks are always labeled. IBM Plex Sans for words, IBM Plex Mono for numbers and tickers, sentence case titles, 12px minimum. Breakpoints: 1199px (verdict leaves the chart, strip takes two rows) and 900px (one column). Wide tables scroll inside their cell, never the page. Missing data is an n/a line or cell, never an empty chart. No em or en dashes in visible copy. Check with the detector of the impeccable skill.
- Titles, the headline and warnings come from fixed rules in `index.html` that must work for every stock and only state numbers: check NVDA, XOM (Overweight below its price), JPM (bank, 35 runs), AMZN (runs from $3 to $527) and LAZ (not rated).
- Main chart (`buildOutlook`): two x axes side by side, dates up to today and 0 to 1 for the year ahead, on one log price axis. The axis fits the price, the Street and bear to bull; runs beyond it fade out and are counted. The sliders never move it. From 1200px up the verdict sits in the emptier corner beside the price line and the axis makes room when neither corner is tall enough. Never print how many runs land above the price: `what_if` widens its grid until it reaches the price, so that share means nothing.
- Plotly on a log axis: shapes take the raw price, annotations take its log10. An annotation on paper coordinates needs an explicit `xanchor`, `auto` shifts it by where it stands.
- `peer_prices` (valuation chart, pink rows) is context only: never in a value, a rating, `case_lines`, `calls.csv` or the note's football field.
- First screen: no valuation maths in JavaScript. The sliders look up `what_if` (flat lists, row by row over `axes`; the middle stop is the published value). For and Against lines (`for` and `watch` in the JSON) are written in `case_lines` with their thresholds, the page only prints them. When only one side has lines it takes both columns and the other side is one short line. Every model run is drawn in dim gold, above and below the price: the dashed price line shows which is which, red and green would drown the base case.
- Plotly on the page: always draw through `plot()`, which reuses one graph per box. Purging or replacing a graph while Plotly still fits its margins throws `_redrawFromAutoMarginCount` in the console. Charts inside `<details>` are drawn by `FOLDS` when opened, since a closed one has no width.
- `#MSFT` opens a name, `#company`, `#peers`, `#sector` and `#scorecard` are sections, so a ticker must never equal a section id.
- Rates: the DCF WACC uses the live 10Y (`ust_10y`, `^TNX`) and Sharpe/Sortino use the 3M bill (`tbill_3m`, `^IRX`); both fall back to 5.3% if the macro fetch fails. `ust_2y` is the real 2Y from FRED `DGS2` (it used to be `^IRX`), and FRED can lag Yahoo by a day.
- Quarters: Yahoo keeps 4 to 7 quarters, and its balance sheet reaches further back than its income statement. `quarterly_block` lists only income statement quarters and builds TTM from 4 back to back quarters that have revenue and net income.
- CI timing: the 22:00 UTC cron usually starts 2 to 4 hours late, so `AS_OF=$(date -u +%F)` labels the data with the next UTC day (the Thursday run writes Friday's date).
- README screenshots: capture with the viewport set before the page loads (resizing after load leaves Plotly charts at 700px) and crop the 6px scrollbar. Re-shoot them when the dashboard layout changes.
- JS: `new Date('YYYY-MM-DD')` is UTC midnight; `index.html` appends `T12:00` so dates do not shift a day in US timezones.
- Open a PR for every change and check its Vercel preview before merging, including changes made by bots or AI agents.
