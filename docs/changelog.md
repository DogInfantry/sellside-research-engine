# Changelog

Back to the [README](../README.md).

## v1.5.0, December 31, 2026

The model, the house rating, the public call log and the whole page are new since v1.4.0.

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
- **fix**: `LICENSE` is now the official Apache License 2.0 text. The old file had shortened and reworded clauses, so GitHub did not recognize it
- **docs**: CLAUDE.md project notes (#53, #54, #63). README rewritten, with the methodology and this changelog in `docs/`, and an About section on the page that reads without JavaScript

## v1.4.0, June 1, 2026

Research dashboard on Vercel with DCF, reverse DCF, screener and risk; Plotly chart mode in `charts.py`; v1.4 and v1.5 roadmap issues; license moved from MIT to Apache 2.0 with a NOTICE file

## v1.3.0, April 12, 2026

Reverse DCF; management commentary heuristic; `--dry-run`, `--quiet` and progress bars; HTML fallback when WeasyPrint is missing

## v1.2.0, April 11, 2026

CLI refactor, quiet mode, PDF fallback, chart integration, session outputs

## v1.1.0, April 11, 2026

`--dry-run` and progress bars

## v1.0.0, April 7, 2026

Initial public release

## What may come next

See the [Issues tab](https://github.com/DogInfantry/sellside-research-engine/issues) for specs and acceptance criteria.

- **Filings and estimates**: 10-K/10-Q intelligence ([#19](https://github.com/DogInfantry/sellside-research-engine/issues/19)); revision tracking and target drift ([#20](https://github.com/DogInfantry/sellside-research-engine/issues/20), revisions and surprises shipped in #62); Form 4 parser ([#25](https://github.com/DogInfantry/sellside-research-engine/issues/25), Yahoo insider summary shipped); FRED CPI, PCE and spreads ([#8](https://github.com/DogInfantry/sellside-research-engine/issues/8), the 2Y shipped)
- **Valuation**: P/E based value for the advisory firms (LAZ, PJT); EV bridge and Monte Carlo ranges on the operating profit DCF ([#23](https://github.com/DogInfantry/sellside-research-engine/issues/23)); historical multiple bands for the comps ([#24](https://github.com/DogInfantry/sellside-research-engine/issues/24)); Piotroski and Altman scores ([#7](https://github.com/DogInfantry/sellside-research-engine/issues/7))
- **Industry figures**: shipped for 13 of 14 industries. Still wanted from a free and reusable source: a count of merger deals, data center construction, a figure for consumer electronics
- **Note quality**: executive summary ([#21](https://github.com/DogInfantry/sellside-research-engine/issues/21)); audit trail ([#22](https://github.com/DogInfantry/sellside-research-engine/issues/22)); what changed since the last note, the dashboard has it since the last call ([#26](https://github.com/DogInfantry/sellside-research-engine/issues/26))
- **New outputs**: tearsheet ([#30](https://github.com/DogInfantry/sellside-research-engine/issues/30), #33 to #36); sector watchlists ([#31](https://github.com/DogInfantry/sellside-research-engine/issues/31), #37 to #40); PowerPoint export ([#32](https://github.com/DogInfantry/sellside-research-engine/issues/32), #41 to #46)
- **Engineering**: Docker ([#11](https://github.com/DogInfantry/sellside-research-engine/issues/11)); `config.yaml` ([#27](https://github.com/DogInfantry/sellside-research-engine/issues/27)); mocked API tests ([#28](https://github.com/DogInfantry/sellside-research-engine/issues/28)); notebooks and demo artifacts ([#29](https://github.com/DogInfantry/sellside-research-engine/issues/29)); catalyst calendar tests ([#2](https://github.com/DogInfantry/sellside-research-engine/issues/2))

### Backlog

- NTM EV/EBITDA in the comps (forward P/E already ships)
- LBO model stub, event study module, ranking explainability
- OpenBB as an optional source layer; SEDAR+ and Companies House filings; news catalyst detection
- Excel DCF export with live formulas
- Async fetching, a cache layer with TTL, a pluggable LLM backend to replace the keyword heuristic

Open an issue to discuss scope before building.
