<h1 align="center">Sellside Research Engine</h1>

<p align="center">
  <b>Open source equity research dashboard and Python pipeline.</b><br/>
  DCF, reverse DCF, residual income, peer comps, factor screening and risk analytics on live SEC EDGAR, Yahoo Finance, FRED, FDIC and ECB data, refreshed every weekday.
</p>

<p align="center">
  <a href="https://sellside-research-engine.vercel.app"><img alt="Live dashboard" src="https://img.shields.io/badge/live-dashboard-C9A84C?style=flat-square"/></a>
  <a href="https://github.com/DogInfantry/sellside-research-engine/actions/workflows/refresh-data.yml"><img alt="Weekday data refresh" src="https://img.shields.io/github/actions/workflow/status/DogInfantry/sellside-research-engine/refresh-data.yml?label=data%20refresh&style=flat-square"/></a>
  <a href="https://github.com/DogInfantry/sellside-research-engine/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/DogInfantry/sellside-research-engine?style=flat-square"/></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-3776AB?style=flat-square"/>
  <a href="LICENSE"><img alt="License: Apache 2.0" src="https://img.shields.io/badge/license-Apache%202.0-blue?style=flat-square"/></a>
</p>

<p align="center">
  <a href="https://sellside-research-engine.vercel.app"><b>Live dashboard</b></a> ·
  <a href="#dashboard-tour">Tour</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <a href="https://sellside-research-engine.vercel.app"><img src="docs/img/hero.png" width="880" alt="Sellside Research Engine first screen for MSFT: house rating and value, reasons for and against with their numbers, a price chart that fans out to bear, base and bull cases next to the Street range, and sliders for growth, WACC and fade"/></a>
</p>

> [!NOTE]
> A research and education tool, not investment advice. Every number comes from a public source and anything missing shows as n/a. The few model defaults (5% growth, 5.3% risk free fallback, beta 1.0) are listed under Methodology.

## What it is

**Sellside Research Engine** is an open source Python pipeline and web dashboard that automates the core sell side analyst loop. It pulls audited fundamentals from SEC EDGAR, prices and consensus estimates from Yahoo Finance and rates from Yahoo Finance, FRED and the ECB. It screens 21 US stocks, values them with a DCF, a reverse DCF or residual income, ranks them into its own relative rating, logs every daily call, and publishes the result to a static dashboard that GitHub Actions refreshes every weekday.

| At a glance | |
|---|---|
| **Universe** | 21 US stocks in 8 sectors (`DEFAULT_US_TICKERS` in `trg_workbench/config.py`) |
| **Dashboard** | All 21 names in house rank order; the 2 advisory firms (LAZ, PJT) are not rated |
| **House rating** | Overweight, Equal weight or Underweight by rank of our expected 12 month return, next to the Street rating. Every daily call is kept in [`calls.csv`](calls.csv) |
| **Scorecard** | What the logged calls earned since their first close, ours and the Street's, with a rule against judging early |
| **Valuation** | Bear/base/bull DCF of 10 years of operating profit, reverse DCF (the profit growth the price needs) with a base rate check, residual income and justified P/B for banks and brokers, football field, peer multiples, and sliders that show what you must believe for the price to be right |
| **Risk** | VaR and CVaR (95%, 1 day), volatility, beta vs the S&P 500, Sharpe, Sortino, max drawdown, correlation matrix |
| **Sentiment** | EPS revisions, earnings surprises, recommendation trend, short interest, insider activity |
| **Sector and macro** | 10 SPDR sector ETFs vs the S&P 500, rotation view, live 10Y, 2Y, 3M bill, VIX, DXY, WTI, EUR/USD |
| **Industry** | 1 to 4 official outside figures per industry (bank margins, oil, chip demand and so on) with date, trend and source, or a plain "no free figure we trust". Context only |
| **Data** | SEC EDGAR XBRL, Yahoo Finance, FRED, FDIC, ECB. No API keys needed |
| **Refresh** | Weekdays at 22:00 UTC via GitHub Actions; each data commit redeploys on Vercel |
| **Stack** | Python 3.12, pandas, scipy, yfinance; vanilla JS, Plotly; Vercel static hosting |
| **License** | Apache 2.0 |

## Dashboard tour

<p align="center">
  <img src="docs/img/demo.gif" width="720" alt="The first screen for MSFT, then with the WACC slider moved, then for the bank JPM and for NVDA"/>
</p>

Screenshots of the [live dashboard](https://sellside-research-engine.vercel.app), data as of 2026-12-28. Link straight to a name with its ticker, for example [#MSFT](https://sellside-research-engine.vercel.app/#MSFT), and use the left and right arrow keys to switch.

### Company

<img src="docs/img/company-depth.png" alt="Every valuation method on one dollar axis with the price line, the DCF value and reverse DCF tables, and relative performance against the sector ETF and the S&P 500"/>

- **Rank strip**: all 21 stocks in our order, brighter gold for a higher rank, with our value against the price
- **One headline**: what we say, what the Street says and what the market pays, then our rating, its rank and any warning
- **For and Against**: short lines from fixed rules, each tied to a number. A line disappears when its data is missing (rules under Methodology)
- **Main chart**: 6 months of price opening into every saved run of our model, with bear, base and bull next to the Street's range. What if runs, not probabilities
- **What you must believe**: sliders for growth, WACC and fade (return on equity and cost of equity for banks) show the value they lead to and the growth today's price needs
- **Every method on one axis**: each model run, the Street's targets, the price at each sector peer's forward P/E and EV/EBITDA, and the daily closes
- Relative performance vs the sector ETF and the S&P 500, reported quarters with margin and earnings surprises, analyst ratings and estimate revisions, sales to free cash flow, return on equity and its parts against every other name, risk with drawdown
- **Industry**: the outside figures a specialist looks at first, each with its period, change vs a year ago, source and why it matters ([list and method](#methodology))
- Folded away until opened: valuation tables, short interest and insider trades
- **What changed** since our last call: rating, rank, value, price and inputs. A new data source or model version is named first. New ratings and value moves of 5% or more are marked on the price chart, at the close they count from

<img src="docs/img/industry.png" alt="The Industry card for the bank JPM, the oil company XOM, and AAPL, where no free industry figure is good enough to show"/>

### Where we disagree

- **Us, the Street and the price**: every stock in our rank order, our value today and the Street's 12 month target on either side of the price
- **What the price needs**: 10 years of profit growth against what we model, return on equity for banks and brokers, and how often large companies grew that fast
- **Market map**: area is market value, brighter gold is a higher rank, the number is our value against the price

### Peers and sector

<img src="docs/img/peers.png" alt="Forward P/E against expected sales growth and risk against return with every stock named and sized by market value, and the stocks that move most and least with the open one"/>

- Forward P/E against expected sales growth and risk against return, every stock named and sized by market value
- Which stocks move most and least with the open one
- Folded: correlation of every pair, comps against the sector peer median, the screener with its five factor scores, sector ETF returns and rotation, earnings dates and a macro snapshot

### Scorecard

<img src="docs/img/scorecard.png" alt="Scorecard: our ratings with no counted return yet and too early to judge, the Street's BUY and HOLD baskets so far, today's ratings distribution, how the counting works and the disclosure"/>

- What the logged calls earned: our Overweight, Equal weight and Underweight baskets against all rated names and the S&P 500, and the Street's Buy and Hold beside them
- "Too early to judge" until there are 12 windows of 21 sessions, about a year. No hit rate is computed or exported before that (rules under Methodology)
- Ratings distribution, a plain disclosure, and links to the call log and its history

### On mobile

<p align="center">
  <img src="docs/img/mobile.png" width="320" alt="Mobile layout at 375 px: ticker strip, section nav, the verdict and its reasons, with no horizontal scroll"/>
</p>

<details>
<summary><b>More: a bank (JPM) and the screener</b></summary>

<br/>
<img src="docs/img/residual-income.png" alt="First screen for JPM: a residual income value, with sliders for return on equity and cost of equity"/>
<img src="docs/img/factors-screener.png" alt="Screener of 21 stocks by house rank, with a heatmap of the five factor scores"/>

</details>

## Quick start

```bash
git clone https://github.com/DogInfantry/sellside-research-engine.git && cd sellside-research-engine
pip install -r requirements.txt     # Python 3.12
python export_dashboard_data.py     # fetch live data, write dashboard_data.json
python -m http.server 8000          # open http://localhost:8000
```

<details>
<summary><b>Research note, CLI options, Windows and deploying your own copy</b></summary>

<br/>

**Virtual environment and SEC contact.** Use a venv (`python -m venv .venv`, then `source .venv/bin/activate` or `.venv\Scripts\activate` on Windows). SEC asks API users for contact details: `export SEC_USER_AGENT="Your Name you@example.com"` (PowerShell: `$env:SEC_USER_AGENT="Your Name you@example.com"`). Without it a generic agent is used.

**Research note.** `python main_v2.py build-all --as-of 2026-09-24` fetches data and writes the HTML note, PDF and Markdown note to `outputs/`. Options: `--dry-run` checks the date, `SEC_USER_AGENT`, the output dir and the WeasyPrint/Plotly installs without fetching; `--quiet` hides progress bars; `--formats html,pdf,markdown` picks outputs. Without WeasyPrint the PDF falls back to HTML.

**Two step dashboard build.** `python main_v2.py fetch-all --as-of D` then `python export_dashboard_data.py --as-of D --skip-fetch`. `--as-of` defaults to today.

**Deploy your own copy.**
1. Fork the repo.
2. Import the fork in Vercel. `vercel.json` makes it a static site with no build step.
3. Enable Actions in the fork so `refresh-data.yml` commits fresh data every weekday (an optional `SEC_USER_AGENT` secret is used when set).

Forks and redistributions must keep the [NOTICE](NOTICE) file and credit the original repository.

</details>

## How it works

```mermaid
flowchart LR
  SEC[SEC EDGAR XBRL] --> F
  YF[Yahoo Finance] --> F
  FRED[FRED, FDIC] --> F
  ECB[ECB Data API] --> F
  GA[GitHub Actions<br/>weekdays 22:00 UTC] -. runs .-> F
  F[main_v2.py fetch-all] --> N[(data/normalized)]
  N --> E[export_dashboard_data.py]
  E --> J[dashboard_data.json]
  E --> C[(calls.csv)]
  C -. last ratings, scorecard .-> E
  J --> V[Vercel] --> D[index.html dashboard]
  N --> R[main_v2.py build-report] --> O[HTML, PDF and Markdown note]
```

- **One valuation path.** `trg_workbench/pipeline_v2.py::value_ticker()` (operating profit DCF) and `value_bank()` (residual income) feed both the research note and the dashboard with the same live risk free rate.
- **Refresh and deploy.** The weekday workflow fetches, exports, validates the JSON and commits `dashboard_data.json` and `calls.csv` as `github-actions[bot]` only when they changed. The Vercel Git integration deploys every push to `main` and a preview for every PR.

<details>
<summary><b>File map</b></summary>

<br/>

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

</details>

## Methodology

<details>
<summary><b>Data sources</b></summary>

<br/>

| Source | What it provides |
|---|---|
| **SEC EDGAR XBRL** (`companyfacts`) | Audited revenue, net income, equity and assets from 10-K and 20-F filings |
| **Yahoo Finance** (yfinance) | Prices, security master (shares, debt, cash, beta, EV/EBITDA, book value, short interest), EPS and revenue estimates, price targets, recommendation trend, EPS trend and revisions, earnings history, insider summary, quarterly statements, earnings dates, 10 SPDR sector ETFs, 5 European indices |
| **US macro via Yahoo** | 10Y (`^TNX`), 30Y (`^TYX`), 3M bill (`^IRX`), VIX, DXY, WTI, gold, S&P 500 (`^GSPC`), Nasdaq 100 (`^NDX`) |
| **FRED** (no key) | 2 year Treasury yield (`DGS2`) and most industry figures, republished from US agencies |
| **FDIC BankFind API** (no key) | Net interest margin and bad loans of the US banks inside JPM, BAC, GS and MS |
| **Federal Reserve Board** | Company bond spread (Gilchrist and Zakrajsek), monthly CSV |
| **ECB Data API** | EUR/USD, GBP/EUR, deposit facility rate and main refinancing rate (the dashboard shows EUR/USD) |

Missing values are written as `null` (`allow_nan=False`) and render as n/a. Known gaps: FRED can lag Yahoo by a day (the macro card shows the date), and Yahoo drops single days per series, so every return window reads closes on exact dates and shows n/a when one is missing.

</details>

<details>
<summary><b>Screening model</b></summary>

<br/>

| Factor | Signals | Weight |
|---|---|---|
| **Valuation** | P/S, P/E, percentile ranked (lower is better) | 25% |
| **Growth** | Trailing YoY revenue growth (SEC) | 25% |
| **Quality** | Net margin, ROE | 25% |
| **Momentum** | 1M and 3M returns | 25% |

The composite is the equal weighted mean of the four factors. A forward view scores forward EPS growth, consensus target upside, the analyst buy ratio and its 3 month change. The research score averages the composite, forward and (v1 only) discretionary scores. The dashboard shows it as the composite; the names themselves are ordered by house rank, not by this score.

</details>

<details>
<summary><b>DCF, reverse DCF and residual income</b></summary>

<br/>

**DCF of operating profit (10 years)**
- Starts from TTM operating profit (EBIT), taxed at 21% (NOPAT). EBIT is after stock based compensation and before interest, so stock pay counts as a cost and debt is counted once, in the bridge to equity
- Source, in order: SEC operating income; SEC pretax income plus interest (CVX and XOM report no operating income; this includes affiliate and other income); Yahoo operating income (GE, and every name when SEC refuses the request). EBIT, D&A and capex always come from one source and end on the same date. The page names the source and the date
- TTM from SEC filings = full year + year to date less prior year to date. No usable or positive EBIT means n/a, never a proxy
- Growth in year t = 2.5% + (g0 less 2.5%) × 0.80^(t less 1). g0 = consensus +1y revenue growth, trailing growth as fallback, 5% when neither exists, clamped to the range -20% to 50%. Margins stay constant
- **Fade (0.80) is the most sensitive input for fast growers** and barely matters when growth is near 2.5%. The page shows the base value at 0.70, 0.80 and 0.85
- Free cash flow = NOPAT × (1 less reinvestment rate). The rate moves in equal steps from today's (capex less D&A) / NOPAT, kept between 0% and 90%, to terminal growth / RONIC in year 10. RONIC, the return on new capital, is WACC or 10%, whichever is higher
- Terminal value = year 11 NOPAT × (1 less g / RONIC) / (WACC less g), with mid-year discounting
- WACC = E/V × (Rf + Blume adjusted β × equity premium) + D/V × 6% × (1 less 21% tax), rounded to 0.1pp. Rf is the live 10Y Treasury; 5.3% only if the macro fetch fails. Blume beta = 0.67 × Yahoo beta + 0.33 (Yahoo beta 1.0 when missing)
- **Equity premium: 4.62%**, the implied premium [Damodaran](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/home.htm) publishes for 2026-12-01 (trailing 12 month, adjusted payout), on top of the 10Y Treasury. It is a constant with its date (`EQUITY_PREMIUM`), updated by hand, and applies to every name, banks included
- D/V is each company's own total debt / (total debt + market value), both from Yahoo. When either is missing there is no WACC and the value is n/a, never a debt weight of zero
- Scenarios: Bear (g0 30% worse, fade 0.70, terminal growth 1%, WACC +1pp, capped at 15%), Base, Bull (g0 30% better, fade 0.85, terminal growth 3.5%, WACC -0.5pp, floored at 6%). When growth is below the terminal rate the two fades swap, because a slow recovery is then the bad case
- Shares from the security master (`impliedSharesOutstanding`, all share classes)
- Dashboard only: a value grid of the ticker's own WACC ±2pp × terminal growth 1.5% to 3.5%, the sliders and the price at each peer's multiple
- Sliders: 7 growth × 5 WACC (own ±2pp) × 3 fade stops per name, all computed by the same Python function and only looked up by the page. The middle stop is the published value. The growth step is 1 to 10 points, wide enough to reach the growth today's price needs where 3 steps of 10 points can. Terminal growth stays at 2.5%
- Known limits: one year of profit is the base, so a cyclical peak (oil) or a one off charge carries through; acquisitions and working capital are not in reinvestment; heavy capex lowers value without raising growth, so names above the 90% cap (AMZN, GOOGL, META) depend on how fast their spending normalizes; a flat 21% tax rate

**Reverse DCF**: the same model run backwards. It solves for g0 at which value equals the price and reports the 10 year profit growth that path adds up to, next to our own 10 year growth. The note shows it at WACC ±100bps, the dashboard over a WACC × terminal growth grid. For companies with sales above about $70bn it adds a reality check from [The Base Rate Book](https://sorfis.com/wp-content/uploads/2021/09/The-Base-Rate-Book-Integrating-the-Past-to-Better-Anticipate-the-Future-September-2016.pdf) (Mauboussin, Callahan and Majd, Credit Suisse, 2016, earnings growth chapter, exhibit 4): of 940 ten year periods from 1950 to 2015 that began with sales above $50bn in 2015 dollars, 22.4% had net income growing more than 10% a year after inflation and 8.3% more than 20%. Periods that begin or end with a loss are left out, and net income is the closest the book has to operating profit. Our nominal growth is turned into real growth with 2% inflation.

**FCF yield**: real TTM operating cash flow less capex over market cap, from Yahoo's trailing statement. It can be negative and is n/a for banks, brokers and insurers.

**Residual income**: banks, capital markets firms and insurers get no DCF (their debt is operating). On the dashboard they get a single stage residual income value and justified P/B = (ROE less g) / (r less g) vs actual P/B, with g = 2.5% and a CAPM cost of equity (same Rf, beta and equity premium as above, no debt weight). In the current universe that covers BAC, JPM, GS, JEF and MS. The note skips these names. LAZ and PJT are **not rated**: advisory firms earn fees from people, not a return on book equity, so neither model fits.

</details>

<details>
<summary><b>First screen: peer prices, For and Against rules</b></summary>

<br/>

**Peer prices** (`peer_prices()`): what the stock would cost at each sector peer's multiple. Forward P/E: price × peer / own. EV/EBITDA: price × (peer less nd) / (own less nd), where nd is the stock's own net debt / EBITDA. A peer without the multiple is left out. Context only: they never feed a value, a rating or the call log.

**For and Against** are fixed rules in `case_lines()`, not opinions. Small differences say nothing.

| Rule | For | Against |
|---|---|---|
| 10 year profit growth the price needs vs our model (banks: return on equity needed vs the last 12 months) | 1 point or more below ours | 1 point or more above ours |
| Base rate for that growth, companies with sales above about $70bn | | Under 5% of the periods grew that fast |
| Forward P/E vs the sector peer median | 15% or more below | 15% or more above |
| Next fiscal year EPS estimate over 90 days. No line when more analysts moved the other way in the last 30 days | Up 2% or more | Down 2% or more |
| Operating cash flow / net income, TTM (not banks) | 1.2× or more | Under 0.8× |
| Short interest | | 5% of the float or more |
| Price vs the 52 week high | | 25% or more below |

</details>

<details>
<summary><b>House rating, Street rating and the call log</b></summary>

<br/>

**House rating (relative)**
- Expected 12 month return = our value × (1 + cost of equity) / price less 1, dividends included. Our value is the DCF base case, or residual income for banks and brokers
- The names with a value are ranked by it (19 today). Top third **Overweight**, middle **Equal weight**, bottom third **Underweight**: 6, 7 and 6 of 19
- **It compares these names with each other. It is not a forecast that a stock will rise**: an Overweight can sit below its price, and the page says so when it does. Rank, our value, the gap to the price and the Street target are always shown beside it
- A rating changes only when the rank is more than one place past the cutoff. With the cutoff at 6, an Overweight stays Overweight at rank 7 and changes at 8; an Equal weight needs rank 5. So the groups can differ from 6, 7 and 6 by a name or two. A name with no earlier call gets the plain third
- LAZ and PJT, and any name without a usable value that day, are **Not rated**
- The page names the main assumption behind each value, and flags a growth input that hit our 50% cap

**Street rating**: mechanical, from the consensus mean target against the last close. BUY above +10%, SELL below -10%, HOLD in between.

**Call log, [`calls.csv`](calls.csv)**: the weekday refresh adds one `house` and one `street` row per name and price date.
- **Append only.** A row that exists for a price date, ticker and source is never changed, so a holiday or repeat run adds nothing
- **Past house calls are never added.** House rows are written only by the refresh on `main`, when it runs. Working them out for earlier dates would be hindsight. Street rows from 2026-09-21 to 2026-12-24 were filled in once from the dashboard files already committed to this repository. They cover the 10 or so names shown on each day, leave out files made during trading hours, and keep the rating as it was published
- **Broken days are left out.** When fewer than 17 names have a value, or the live 10Y rate is missing, no house rows are added: a rank among a handful of names would mislead and could never be corrected. Street rows are still added
- The price date is the last finished New York session, not the run date. A name whose last close is older than the others' gets no row that day
- **Compute returns from one current price series, never from the stored prices.** Prices are adjusted for dividends and splits, so older closes shift over time; `price` is what we saw that day
- **Start the clock at `recorded_at`, not at the price date.** The refresh can run hours late, and Yahoo can be a session behind, so a call may use estimates newer than its price. Measure it from the first close after `recorded_at`

| Column | Meaning |
|---|---|
| `price_date`, `ticker`, `source` | The key. `source` is `house` or `street` |
| `recorded_at` | When the export ran, UTC |
| `model_version` | Raised when the valuation or the rating rule changes |
| `price` | Close on the price date, in USD |
| `value` | Our value per share, or the mean target for Street rows |
| `bear`, `bull` | Our range: DCF scenarios, or residual income with the cost of equity 1pp higher and lower |
| `expected_return_pct`, `rank`, `rating` | As above; the Street rating is BUY, HOLD or SELL. `Not rated` when there is no value or target |
| `cost_of_equity_pct`, `wacc_pct` | Discount rates. Banks and brokers have no WACC |
| `growth_pct` | Year 1 growth in the DCF, or long run growth in residual income |
| `ebit_usd_b`, `ebit_basis` | TTM operating profit in USD billions and its source, so a switch between SEC and Yahoo data is visible |
| `eps_next_year` | Consensus EPS for the next fiscal year |

Street rows leave the model columns blank. Percentages are in percent: 12.5 means 12.5%.

</details>

<details>
<summary><b>Scorecard: how calls are counted</b></summary>

<br/>

Computed in `trg_workbench/scorecard.py` from `calls.csv` and one current price series. The page only prints it.

- **No hindsight.** A call counts from the first New York close after `recorded_at` (16:00, or 13:00 on July 3, Christmas Eve and the day after Thanksgiving), never from its price date. It stands until the next call for that name reaches its own first later close
- **Baskets.** Each rating is one basket, equal weighted and reset daily. A day's return belongs to the rating held at the close before it. No trading costs
- **Benchmarks.** All rated names equal weighted, the fair test for a relative rating, and the S&P 500 total return index (`^SP500TR`), because the stock prices include dividends too. If Yahoo does not send it, the price index stands in and is labelled
- **Headline.** Overweight less Underweight. For the Street BUY less HOLD, since it almost never says SELL
- **Missing closes.** A name needs a close on both ends of a day, or it is left out for that day and counted as left out. A day that most names miss is not a session. A name that leaves the universe keeps its history and its last call
- **Too early to judge.** Windows are 21 sessions back to back, and one counts only when both baskets have a return on every day of it. Under 12 of them the page shows raw figures "so far" and the export holds no hit rate. From 12 on it shows in how many windows Overweight beat Underweight, misses included. With about 20 names, telling skill from luck still takes years
- **Two limits.** The Street's label is ours, from the mean target, and until 2026-12-28 only about 10 screened names a day were logged. The price fetch reaches back to the first logged call; if Yahoo sends less, the page says older calls were cut
- **For scale**: 38% of analysts' 12 month price targets were met at the end of the year, 2000 to 2009 ([Bradshaw, Brown and Huang, 2013](https://ideas.repec.org/a/spr/reaccs/v18y2013i4d10.1007_s11142-012-9216-5.html))

**What changed** compares today with our last call for another price date. When `ebit_basis` or `model_version` differs, the page says so first, because the change is then about data or method.

**Disclosure.** The block on the page borrows its topics from [FINRA Rule 2241](https://www.finra.org/rules-guidance/rulebooks/finra-rules/2241). It does not claim to meet that rule.

</details>

<details>
<summary><b>Industry figures</b></summary>

<br/>

One table, `SERIES` and `INDUSTRIES` in `trg_workbench/industry.py`, maps each industry to the few official numbers someone covering it looks at first. **Context only**: they never feed a value, a rating, the For and Watch lines or `calls.csv`.

| Industry | Names | Figures (FRED id unless noted) |
|---|---|---|
| Banks | BAC, JPM | Net interest margin and bad loans of the bank itself (FDIC), all US bank loans (`LOANS`), card loans past due (`DRCCLACBS`) |
| Capital markets | GS, JEF, LAZ, MS, PJT | Proxies only: company bond spread (Federal Reserve Board), company bonds outstanding (`CBLBSNNCB`). GS and MS also show the net interest margin of their US bank (FDIC) |
| Asset management | BLK | Assets in US ETFs (`BOGZ1LM564090005Q`) and mutual funds (`BOGZ1LM654090000Q`) |
| Integrated oil | CVX, XOM | Brent (`DCOILBRENTEU`), Henry Hub gas (`DHHNGSP`), refining margin (ours, from `DGASNYH`, `DDFUELNYH`, `DCOILWTICO`) |
| Semiconductors | NVDA | Company spending on computers (`B935RC1Q027SBEA`), US chip output (`IPG3344S`) |
| Software | MSFT | Company spending on software (`B985RC1Q027SBEA`), hosting and data processing revenue (`REV518TMSA`) |
| Internet content | GOOGL, META | Price of online ads (`WPU366`) |
| Internet retail | AMZN | Nonstore retail sales (`RSNSR`), online share of retail (`ECOMPCTSA`), hosting and data processing revenue (`REV518TMSA`) |
| Home improvement | HD | Building supply dealers' sales (`MRTSSM4441USS`), house prices (`HPIPONM226S`), homes started (`HOUST`) |
| Household products | PG | Personal care prices (`CUUR0000SEGB`), wood pulp (`WPU0911`), plastic resin (`WPU0662`) |
| Health plans | UNH | Spending on health care services (`DHLCRC1Q027SBEA`), hospital prices (`PCU622622`) |
| Aerospace | GE | Civil aircraft order backlog (`ANAPUO`), air travel (`AIRRPMTSID11`) |
| Heavy machinery | CAT | Construction machinery orders (`A33CNO`), nonresidential construction (`TLNRESCONS`) |
| Consumer electronics | AAPL | None. No free figure is good enough |

- **Change** compares the same month or quarter a year earlier, looked up by date. A month that was never published gives n/a. Daily prices compare with the same date, or the last price in the 6 days before it. Rates and shares change in points, the refining margin in dollars
- **Dates.** Every figure shows the period it covers. It is marked late when the next one should already be out, given how long that source normally takes
- **Bank figures cover the US bank subsidiary**, not the listed group. FDIC certificates: JPMorgan Chase Bank 628, Bank of America 3510, Goldman Sachs Bank USA 33124, Morgan Stanley Bank 32992. Morgan Stanley's second, smaller US bank is not included
- **Refining margin** = (2 barrels of gasoline + 1 of diesel, New York Harbor, less 3 of WTI) / 3, on days with all three prices. It leaves out every refinery cost
- **Licensing.** Every FRED series used here carries FRED's "Public Domain: Citation Requested" tag. Left out because their owners restrict republishing: ICE BofA spreads, Freddie Mac mortgage rates, home resales from the Realtors' association, the Chicago Fed's financial conditions index
- **If a source fails** the refresh logs it and the page shows n/a. One try per series, 8 at a time

</details>

<details>
<summary><b>Risk metrics</b></summary>

<br/>

- Historical VaR and CVaR at 95%, 1 day, over 252 daily log returns
- Volatility (21D and 63D), max drawdown
- Beta: 63 day OLS vs the S&P 500 (WACC uses the Blume adjusted Yahoo beta instead)
- Sharpe and Sortino with the 3M T-bill as the risk free rate
- Correlation: Pearson on 63 days of daily returns on the dashboard, Spearman in the note heatmap

</details>

<details>
<summary><b>Management commentary (keyword heuristic, no LLM)</b></summary>

<br/>

Parses SEC 8-K earnings exhibits from a local cache (`data/cache/transcripts/TICKER_latest.txt`; set `TRG_FETCH_TRANSCRIPTS=1` to fetch from EDGAR when building the note). It outputs a keyword tone score, a Q&A tone label (constructive at 0.60 and up, cautious at 0.40 and below), one guidance sentence and up to 3 risk and 3 catalyst sentences. CI has no cached transcripts, so the dashboard has no commentary card; the research note prints the section when transcripts are cached.

</details>

<details>
<summary><b>Outputs</b></summary>

<br/>

- **Dashboard JSON**: `dashboard_data.json`, read by the live dashboard
- **HTML research note**: navy and gold template. The v2 pipeline fills the summary, macro, ECB, sectors, risk, the screen with house and Street ratings, stock highlights, valuation, earnings dates and takeaways, and commentary when transcripts are cached
- **PDF**: WeasyPrint, with an HTML fallback
- **Markdown note**: macro, sectors, ECB, screen leaders with both ratings, earnings dates, reverse DCF, takeaways, and commentary when cached
- **PNG charts** (150 DPI) in `outputs/charts/`

</details>

<details>
<summary><b>Customization and analyst overlays</b></summary>

<br/>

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

</details>

<details>
<summary><b>Testing</b></summary>

<br/>

```bash
pytest -q
```

Covers SEC XBRL extraction, ECB normalization, screening, TTM operating profit, DCF inputs and scenarios, reverse DCF and base rates, residual income, comps and sector peer medians, the football field, exact date return windows, quarterly TTM and DuPont, sentiment, the house rating rule, the call log, the scorecard and its no hindsight rule, the industry figures (exact year ago periods, late and missing data, a failing source), the dashboard JSON export, commentary extraction, templates and charts. They run on every pull request (`.github/workflows/tests.yml`).

</details>

## FAQ

### What is Sellside Research Engine?
An open source Python pipeline and static web dashboard that values 21 US stocks with a DCF, a reverse DCF or residual income and ranks them into its own relative rating, using only public data. The live dashboard is at [sellside-research-engine.vercel.app](https://sellside-research-engine.vercel.app).

### Where does the data come from?
Audited fundamentals from SEC EDGAR XBRL; prices, consensus estimates, price targets, quarterly statements and positioning from Yahoo Finance via yfinance; the 2 year Treasury and most industry figures from FRED; bank ratios from the FDIC; EUR/USD from the ECB. Missing values stay `null` and show as n/a.

### How often is it refreshed?
Every weekday at 22:00 UTC a GitHub Actions workflow rebuilds `dashboard_data.json` and commits it only if the data changed; that commit triggers a Vercel deploy. The dashboard header shows the as of date.

### Which stocks does it cover?
AAPL, AMZN, BAC, BLK, CAT, CVX, GE, GOOGL, GS, HD, JEF, JPM, LAZ, META, MS, MSFT, NVDA, PJT, PG, UNH and XOM. The dashboard shows all of them in house rank order. LAZ and PJT are shown but not rated.

### How is fair value estimated?
A bear/base/bull DCF of 10 years of after tax operating profit, with growth that fades, reinvestment that returns to a normal rate and a CAPM WACC on the live 10Y. A reverse DCF runs the same model backwards to show the growth the price needs. Banks and capital markets firms get residual income and justified P/B instead; the advisory firms LAZ and PJT are not rated.

### What do Overweight, Equal weight and Underweight mean here?
They are our own relative rating: the top, middle and bottom third of the rated names by expected 12 month return on our value. An Overweight only ranks above the others. Its value can still be below its price, and the page says so. They are not recommendations.

### What do BUY, HOLD and SELL mean here?
They are the Street's view, turned into a label mechanically: BUY when the consensus price target is more than 10% above the price, SELL when it is more than 10% below, HOLD otherwise. They are not recommendations.

### How good are the calls?
Too early to say. The [Scorecard](https://sellside-research-engine.vercel.app/#scorecard) shows what they earned so far, misses included, and judges nothing before 12 windows of 21 sessions. Our first calls were logged on 2026-12-28. Every call is in [`calls.csv`](calls.csv), and its [history](https://github.com/DogInfantry/sellside-research-engine/commits/main/calls.csv) shows that rows are only added.

### Does it use an LLM?
No. The only text analysis is a keyword heuristic over SEC 8-K earnings exhibits, used in the research note when transcripts are cached.

### Can I run or deploy my own copy?
Yes. See [Quick start](#quick-start): four commands run it locally, and a fork plus a Vercel import deploys it. The license is Apache 2.0; keep the NOTICE file and credit the original repository.

### Is this investment advice?
No. It is a research and education tool. Its outputs are model estimates from public data that can be delayed or missing.

## Roadmap

See the [Issues tab](https://github.com/DogInfantry/sellside-research-engine/issues) for specs and acceptance criteria.

- **Filings and estimates**: 10-K/10-Q intelligence ([#19](https://github.com/DogInfantry/sellside-research-engine/issues/19)); revision tracking and target drift ([#20](https://github.com/DogInfantry/sellside-research-engine/issues/20), revisions and surprises shipped in #62); Form 4 parser ([#25](https://github.com/DogInfantry/sellside-research-engine/issues/25), Yahoo insider summary shipped); FRED CPI, PCE and spreads ([#8](https://github.com/DogInfantry/sellside-research-engine/issues/8), the 2Y shipped)
- **Valuation**: P/E based value for the advisory firms (LAZ, PJT); EV bridge and Monte Carlo ranges on the operating profit DCF ([#23](https://github.com/DogInfantry/sellside-research-engine/issues/23)); historical multiple bands for the comps ([#24](https://github.com/DogInfantry/sellside-research-engine/issues/24)); Piotroski and Altman scores ([#7](https://github.com/DogInfantry/sellside-research-engine/issues/7))
- **Industry figures**: shipped for 13 of 14 industries. Still wanted from a free and reusable source: a count of merger deals, data center construction, a figure for consumer electronics
- **Note quality**: executive summary ([#21](https://github.com/DogInfantry/sellside-research-engine/issues/21)); audit trail ([#22](https://github.com/DogInfantry/sellside-research-engine/issues/22)); what changed since the last note, the dashboard has it since the last call ([#26](https://github.com/DogInfantry/sellside-research-engine/issues/26))
- **New outputs**: tearsheet ([#30](https://github.com/DogInfantry/sellside-research-engine/issues/30), #33 to #36); sector watchlists ([#31](https://github.com/DogInfantry/sellside-research-engine/issues/31), #37 to #40); PowerPoint export ([#32](https://github.com/DogInfantry/sellside-research-engine/issues/32), #41 to #46)
- **Engineering**: Docker ([#11](https://github.com/DogInfantry/sellside-research-engine/issues/11)); `config.yaml` ([#27](https://github.com/DogInfantry/sellside-research-engine/issues/27)); mocked API tests ([#28](https://github.com/DogInfantry/sellside-research-engine/issues/28)); notebooks and demo artifacts ([#29](https://github.com/DogInfantry/sellside-research-engine/issues/29)); catalyst calendar tests ([#2](https://github.com/DogInfantry/sellside-research-engine/issues/2))

<details>
<summary><b>Backlog</b></summary>

<br/>

- NTM EV/EBITDA in the comps (forward P/E already ships)
- LBO model stub, event study module, ranking explainability
- OpenBB as an optional source layer; SEDAR+ and Companies House filings; news catalyst detection
- Excel DCF export with live formulas
- Async fetching, a cache layer with TTL, a pluggable LLM backend to replace the keyword heuristic

Open an issue to discuss scope before building.

</details>

## Contributing

Contributions are welcome from equity researchers, quants, data engineers and Python developers. Read [CONTRIBUTING.md](CONTRIBUTING.md), open a PR for every change and check its Vercel preview before merging, including changes made by bots or AI agents. Questions and ideas go in [Issues](https://github.com/DogInfantry/sellside-research-engine/issues).

## Changelog

<details>
<summary><b>Release history</b></summary>

<br/>

**Since v1.4.0**
- **feat**: Where we disagree: every stock by our value, the Street's target and the price, the growth each price needs against what we model, and a market map by our rank. Peers show every stock by name and size, standard tables fold away, and the scorecard shows how much counts so far
- **feat**: Company charts: sales to free cash flow, return on equity and its parts, quarters and analyst ratings ([#77](https://github.com/DogInfantry/sellside-research-engine/pull/77))
- **fix**: The discount rate takes its inputs from sources: Damodaran's published equity premium (4.62% on 2026-12-01) instead of 5.5%, and each company's own debt weight instead of 23% for everyone. Model version 2
- **fix**: The reverse DCF's reality check compares the profit growth a price needs with the history of profit growth. It used sales growth, which made that growth look rarer than it was (3.9% instead of 22.4% of large companies above 10% a year)
- **feat**: New look and first screen: a rank strip instead of the price tape, one headline for us, the Street and the market, price history that opens into every model run, and a valuation chart with peer prices
- **feat**: Industry card: 1 to 4 official outside figures per industry with date, change vs a year ago, 3 year trend and source, for context only. The research note lists the same figures ([#73](https://github.com/DogInfantry/sellside-research-engine/pull/73))
- **feat**: Scorecard: what our logged calls and the Street's earned, with no hindsight and no judgement before 12 windows; what changed since the last call; ratings distribution and a plain disclosure. The commentary card is gone. The research note's blank sections are filled and show the house rating next to the Street's ([#72](https://github.com/DogInfantry/sellside-research-engine/pull/72))
- **feat**: New first screen: one verdict per company, reasons for and against from fixed rules, a bear, base and bull chart next to the Street range, and sliders for what you must believe. The KPI tiles and the radar are gone, secondary tables fold away ([#71](https://github.com/DogInfantry/sellside-research-engine/pull/71))
- **feat**: our own relative house rating for all 21 names, and `calls.csv`, an append only log of daily house and Street calls ([#70](https://github.com/DogInfantry/sellside-research-engine/pull/70))
- **feat**: DCF of 10 years of operating profit instead of 5 years of free cash flow, so a capex boom no longer sets the terminal value; reverse DCF on the same model with a base rate check; LAZ and PJT not rated ([#68](https://github.com/DogInfantry/sellside-research-engine/pull/68))
- **feat**: DCF base is real TTM free cash flow (CFO less capex) instead of net income × 0.8; n/a when it is not positive ([#66](https://github.com/DogInfantry/sellside-research-engine/pull/66))
- **feat**: Sentiment and positioning: EPS revisions, surprises, recommendation trend, short interest, insiders ([#62](https://github.com/DogInfantry/sellside-research-engine/pull/62))
- **feat**: Company depth: live rates in WACC and Sharpe, residual income for banks and brokers, reported quarters, DuPont, drawdown and volatility ([#61](https://github.com/DogInfantry/sellside-research-engine/pull/61))
- **feat**: Peers and Sector views: comps vs peer median, P/E vs growth, risk vs return, sector ETF heatmap and rotation ([#60](https://github.com/DogInfantry/sellside-research-engine/pull/60))
- **feat**: Each stock vs its sector ETF and the S&P 500 ([#59](https://github.com/DogInfantry/sellside-research-engine/pull/59)); legibility pass ([#58](https://github.com/DogInfantry/sellside-research-engine/pull/58)); screen bars by ticker ([#57](https://github.com/DogInfantry/sellside-research-engine/pull/57))
- **fix**: DCF inputs: all share classes, consensus +1y growth, Blume beta, no FCF DCF for banks ([#55](https://github.com/DogInfantry/sellside-research-engine/pull/55)); snake_case security master columns ([#52](https://github.com/DogInfantry/sellside-research-engine/pull/52)); note heatmap and radar ([#56](https://github.com/DogInfantry/sellside-research-engine/pull/56)); dates no longer shift a day in US timezones ([#51](https://github.com/DogInfantry/sellside-research-engine/pull/51))
- **feat**: Dashboard on live pipeline data plus the weekday refresh workflow ([#50](https://github.com/DogInfantry/sellside-research-engine/pull/50))
- **docs**: CLAUDE.md project notes (#53, #54, #63); this README

**v1.4.0, June 1, 2026**: research dashboard on Vercel with DCF, reverse DCF, screener and risk; Plotly chart mode in `charts.py`; v1.4 and v1.5 roadmap issues; license moved from MIT to Apache 2.0 with a NOTICE file

**v1.3.0, April 12, 2026**: reverse DCF; management commentary heuristic; `--dry-run`, `--quiet` and progress bars; HTML fallback when WeasyPrint is missing

**v1.2.0, April 11, 2026**: CLI refactor, quiet mode, PDF fallback, chart integration, session outputs

**v1.1.0, April 11, 2026**: `--dry-run` and progress bars

**v1.0.0, April 7, 2026**: initial public release

</details>

## License, citation and credits

Apache 2.0, see [LICENSE](LICENSE). Forks and redistributions must keep the [NOTICE](NOTICE) file and credit the original author. To cite this project, use the "Cite this repository" button (from [CITATION.cff](CITATION.cff)).

**Data**: SEC EDGAR · Yahoo Finance (yfinance) · FRED · FDIC · ECB Data API<br/>
**Stack**: Python · pandas · numpy · scipy · matplotlib · seaborn · plotly · Jinja2 · WeasyPrint · yfinance · requests · tqdm<br/>
**Dashboard**: vanilla JS · Plotly · Vercel · GitHub Actions
