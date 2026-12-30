<h1 align="center">Sellside Research Engine</h1>

<p align="center">
  <b>An open stock model that says where it disagrees with Wall Street and the market,<br/>
  then keeps score in public.</b>
</p>

<p align="center">
  <a href="https://sellside-research-engine.vercel.app"><b>Open the live dashboard</b></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#methodology">Methodology</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <a href="https://sellside-research-engine.vercel.app/#MSFT"><img src="docs/img/hero.png" width="100%" alt="First screen for Microsoft at the December 29, 2026 close. The headline reads: We say $326. The Street says $635. The market pays $462. Below it, six months of price open into every run of the model, with the bear, base and bull case beside the range of analyst targets."/></a>
</p>

Sellside Research Engine is open source equity research and stock valuation in Python. Analysts publish a target. The market sets a price. This project adds a third number: what an open model, for most stocks a discounted cash flow (DCF), says the stock is worth. Every weekday it values 19 US stocks, shows the gap to the other two numbers, and writes each rating to a log that is never edited.

- **Open.** Every value comes from code in this repository. Move the sliders on the page and see what you would have to believe.
- **Takes a side.** Our value stands next to the Street's target and the price, for every stock, even where that looks odd.
- **Keeps score.** Each call goes into [`calls.csv`](calls.csv) and counts from the first close after it was recorded, misses included.

> [!NOTE]
> For research and education, not investment advice. The first calls date from December 28, 2026, so it is far too early to say whether the model is any good. The [scorecard](https://sellside-research-engine.vercel.app/#scorecard) judges nothing before about a year of calls.

## A quick look

### Where we disagree

All 21 stocks in our rank order. Gold is our value against the price, blue is the average analyst target.

<img src="docs/img/disagree.png" width="100%" alt="Bar chart of 21 stocks. The average analyst target is above the price for all 21. Our value is above the price for 1 of 19, Nvidia, and below it for the rest. Lazard and PJT are not rated."/>

### What you must believe

Drag growth, the discount rate and how fast growth fades. The value and the white dashed line follow, and the page says what growth today's price needs.

<img src="docs/img/demo.gif" width="100%" alt="The Apple chart while the growth slider moves up, the discount rate moves down and growth fades more slowly: a dashed line marked Yours climbs away from the model's base case"/>

### One company in depth

How sales turn into free cash flow, and which part of return on equity sets a company apart. Further up the same page: reasons for and against, and every valuation method on one axis.

<img src="docs/img/company-depth.png" width="100%" alt="Microsoft: a flow from $346.4B in sales to $60.0B in free cash flow over 12 months, then net margin, asset turnover and leverage as dots against the other stocks"/>

### Scorecard

What the logged calls earned, ours and the Street's. Each box is 21 trading days, and it takes 12 full boxes before the page draws a conclusion.

<img src="docs/img/scorecard.png" width="100%" alt="Scorecard with the title Too early to judge: 0 of 12 windows for our ratings, 3 of 12 for the Street's, with the return of each rating so far"/>

<details>
<summary>Peers: what you pay for growth, what risk brought in return, and which stocks move together</summary>

<img src="docs/img/peers.png" width="100%" alt="Two bubble charts for all 21 stocks, forward P/E against expected sales growth and three month return against volatility, above bars that show how closely each stock moves with Microsoft"/>

</details>

<details>
<summary>On a phone</summary>

<p align="center">
  <img src="docs/img/mobile.png" width="320" alt="The first screen for Microsoft on a phone: the rank of all 21 stocks, the three numbers, the rating and the chart in one column"/>
</p>

</details>

## Quick start

Python 3.12, no API keys.

```bash
git clone https://github.com/DogInfantry/sellside-research-engine.git && cd sellside-research-engine
pip install -r requirements.txt
python export_dashboard_data.py     # fetch live data, write dashboard_data.json
python -m http.server 8000          # open http://localhost:8000
```

The research note as HTML or PDF, all options, your own stock list and your own deployment: [docs/running.md](docs/running.md).

## How it works

```mermaid
flowchart LR
  Y[Yahoo Finance] --> F[Fetch]
  M[FRED, FDIC, Fed, ECB] --> F
  S[SEC filings] -. optional .-> F
  F --> V[Value and rank]
  V --> D[Dashboard]
  V --> C[(calls.csv)]
  C --> K[Scorecard]
  K --> D
  V --> N[Research note]
```

1. **Fetch.** GitHub Actions runs every weekday after the New York close.
2. **Value.** Most stocks get a discounted cash flow model on 10 years of operating profit. Banks and brokers get a model on their return on equity. Two advisory firms, LAZ and PJT, fit neither and are not rated.
3. **Rank.** The 19 values are ordered by the return they imply. Top third Overweight, middle third Equal weight, bottom third Underweight.
4. **Log and publish.** The calls are added to `calls.csv`, the numbers go to `dashboard_data.json`, and Vercel publishes the page.

**Where the data comes from today.** Prices, estimates, targets and company figures: Yahoo Finance. Interest rates: Yahoo Finance and FRED. Industry figures: FRED, the FDIC and the Federal Reserve Board. Euro rate: ECB. The code can read company figures from SEC filings, but the live site does not get them at the moment, because SEC refuses requests without a contact address. The top of the page says so when that is the case.

## Methodology

Every formula, rule, default and known limit is in [docs/methodology.md](docs/methodology.md): [the DCF and its limits](docs/methodology.md#dcf-reverse-dcf-and-residual-income), [the rating rule and the call log](docs/methodology.md#house-rating-street-rating-and-the-call-log), [how calls are counted](docs/methodology.md#scorecard-how-calls-are-counted) and [data sources](docs/methodology.md#data-sources).

Missing data shows as n/a and is never filled with a guess. A few model inputs have a stated default when a source has no figure, such as 5% growth.

## FAQ

**Which stocks does it cover?**
AAPL, AMZN, BAC, BLK, CAT, CVX, GE, GOOGL, GS, HD, JEF, JPM, META, MS, MSFT, NVDA, PG, UNH and XOM. LAZ and PJT are shown but not rated.

**What does Overweight mean here?**
The stock ranks in the top third of the ones we rate. It is a comparison, not a forecast that the stock will rise. An Overweight can be worth less than its price, and the page says so when it is.

**Why is the model's value so often below the price?**
It starts from one year of profit and lets growth fade toward 2.5% a year. Prices often assume faster growth for longer. The order of the stocks says more than the size of a gap.

**What is a reverse DCF?**
The same model run backwards. It starts from today's price and asks how fast profit has to grow for that price to be right.

**Does it use an LLM?**
No. Every value and rating comes from fixed rules in the code.

**Can I use the data?**
[`dashboard_data.json`](https://sellside-research-engine.vercel.app/dashboard_data.json) holds every number on the page and [`calls.csv`](https://raw.githubusercontent.com/DogInfantry/sellside-research-engine/main/calls.csv) every logged call. The [columns](docs/methodology.md#house-rating-street-rating-and-the-call-log) are documented. The figures come from the sources above, whose own terms apply.

## Contributing

Bug reports, questions and ideas go in [Issues](https://github.com/DogInfantry/sellside-research-engine/issues). For code, read [CONTRIBUTING.md](CONTRIBUTING.md) first. What changed and what may come next is in the [changelog](docs/changelog.md).

## License and citation

The code is under the Apache License 2.0, see [LICENSE](LICENSE). Copies must keep the license and the [NOTICE](NOTICE) file. `NOTICE` also asks for credit to the original repository. To cite the project, use "Cite this repository" in the sidebar, which reads [CITATION.cff](CITATION.cff).
