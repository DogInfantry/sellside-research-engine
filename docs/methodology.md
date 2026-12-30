# Methodology

Every formula, rule and known limit behind the numbers. Back to the [README](../README.md).

- [Data sources](#data-sources)
- [Screening model](#screening-model)
- [DCF, reverse DCF and residual income](#dcf-reverse-dcf-and-residual-income)
- [First screen: peer prices, For and Against rules](#first-screen-peer-prices-for-and-against-rules)
- [House rating, Street rating and the call log](#house-rating-street-rating-and-the-call-log)
- [Scorecard: how calls are counted](#scorecard-how-calls-are-counted)
- [Industry figures](#industry-figures)
- [Risk metrics](#risk-metrics)
- [Management commentary (keyword heuristic, no LLM)](#management-commentary-keyword-heuristic-no-llm)

## Data sources

**What feeds the live site today:** Yahoo Finance for prices, estimates, targets and all company figures, because SEC refuses the scheduled job's requests: they carry no contact address. FRED, the FDIC, the Federal Reserve Board and the ECB feed the rest as listed. `fundamentals_source` in `dashboard_data.json`, the page header and the Disclosure block name the source of the company figures on every refresh, and `ebit_basis` in `calls.csv` records it for every call that rests on a DCF.

| Source | What it provides |
|---|---|
| **SEC EDGAR XBRL** (`companyfacts`) | Optional. Revenue, operating profit, net income, equity and assets from 10-K, 10-Q and 20-F filings. Used first when SEC answers, which needs a `SEC_USER_AGENT` with a contact address. Otherwise Yahoo Finance supplies them |
| **Yahoo Finance** (yfinance) | Prices, security master (shares, debt, cash, beta, EV/EBITDA, book value, short interest), EPS and revenue estimates, price targets, recommendation trend, EPS trend and revisions, earnings history, insider summary, quarterly statements, earnings dates, 10 SPDR sector ETFs, 5 European indices |
| **US macro via Yahoo** | 10Y (`^TNX`), 30Y (`^TYX`), 3M bill (`^IRX`), VIX, DXY, WTI, gold, S&P 500 (`^GSPC`), Nasdaq 100 (`^NDX`) |
| **FRED** (no key) | 2 year Treasury yield (`DGS2`) and most industry figures, republished from US agencies |
| **FDIC BankFind API** (no key) | Net interest margin and bad loans of the US banks inside JPM, BAC, GS and MS |
| **Federal Reserve Board** | Company bond spread (Gilchrist and Zakrajsek), monthly CSV |
| **ECB Data API** | EUR/USD, GBP/EUR, deposit facility rate and main refinancing rate (the dashboard shows EUR/USD) |

Missing values are written as `null` (`allow_nan=False`) and render as n/a. Known gaps: FRED can lag Yahoo by a day (the macro card shows the date), and Yahoo drops single days per series, so every return window reads closes on exact dates and shows n/a when one is missing.

## Screening model

| Factor | Signals | Weight |
|---|---|---|
| **Valuation** | P/S, P/E, percentile ranked (lower is better) | 25% |
| **Growth** | Trailing YoY revenue growth | 25% |
| **Quality** | Net margin, ROE | 25% |
| **Momentum** | 1M and 3M returns | 25% |

The composite is the equal weighted mean of the four factors. A forward view scores forward EPS growth, consensus target upside, the analyst buy ratio and its 3 month change. The research score averages the composite, forward and (v1 only) discretionary scores. The dashboard shows it as the composite; the names themselves are ordered by house rank, not by this score.

## DCF, reverse DCF and residual income

**DCF of operating profit (10 years)**
- Starts from TTM operating profit (EBIT), taxed at 21% (NOPAT). EBIT is after stock based compensation and before interest, so stock pay counts as a cost and debt is counted once, in the bridge to equity
- Source, in order: SEC operating income; SEC pretax income plus interest (CVX and XOM report no operating income; this includes affiliate and other income); Yahoo operating income (GE, and every name when SEC refuses the request, as on the live site today). EBIT, D&A and capex always come from one source and end on the same date. The page names the source and the date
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

## First screen: peer prices, For and Against rules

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

## House rating, Street rating and the call log

**House rating (relative)**
- Expected 12 month return = our value × (1 + cost of equity) / price less 1, dividends included. Our value is the DCF base case, or residual income for banks and brokers
- The names with a value are ranked by it (19 today). Top third **Overweight**, middle **Equal weight**, bottom third **Underweight**: 6, 7 and 6 of 19
- **It compares these names with each other. It is not a forecast that a stock will rise**: an Overweight can sit below its price, and the page says so when it does. Rank, our value, the gap to the price and the Street target are always shown beside it
- A rating changes only when the rank is more than one place past the cutoff. With the cutoff at 6, an Overweight stays Overweight at rank 7 and changes at 8; an Equal weight needs rank 5. So the groups can differ from 6, 7 and 6 by a name or two. A name with no earlier call gets the plain third
- LAZ and PJT, and any name without a usable value that day, are **Not rated**
- The page names the main assumption behind each value, and flags a growth input that hit our 50% cap

**Street rating**: mechanical, from the consensus mean target against the last close. BUY above +10%, SELL below -10%, HOLD in between.

**Call log, [`calls.csv`](../calls.csv)**: the weekday refresh adds one `house` and one `street` row per name and price date.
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

## Scorecard: how calls are counted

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

## Industry figures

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

## Risk metrics

- Historical VaR and CVaR at 95%, 1 day, over 252 daily log returns
- Volatility (21D and 63D), max drawdown
- Beta: 63 day OLS vs the S&P 500 (WACC uses the Blume adjusted Yahoo beta instead)
- Sharpe and Sortino with the 3M T-bill as the risk free rate
- Correlation: Pearson on 63 days of daily returns on the dashboard, Spearman in the note heatmap

## Management commentary (keyword heuristic, no LLM)

Parses SEC 8-K earnings exhibits from a local cache (`data/cache/transcripts/TICKER_latest.txt`; set `TRG_FETCH_TRANSCRIPTS=1` to fetch from EDGAR when building the note). It outputs a keyword tone score, a Q&A tone label (constructive at 0.60 and up, cautious at 0.40 and below), one guidance sentence and up to 3 risk and 3 catalyst sentences. CI has no cached transcripts, so the dashboard has no commentary card; the research note prints the section when transcripts are cached.

