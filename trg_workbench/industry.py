"""
industry.py: a few outside figures per industry, for context only.

They never feed the valuation, the rating, the For and Watch lines or calls.csv. Every FRED series here carries
FRED's "Public Domain: Citation Requested" tag. Left out on purpose because their owners restrict republishing:
ICE BofA spreads, Freddie Mac mortgage rates, Realtors' home resales, the Chicago Fed's conditions index.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple, Optional

import pandas as pd

from trg_workbench.sources import macro_us

logger = logging.getLogger(__name__)

TIMEOUT = (4, 10)  # seconds to connect and to answer, one try: the nightly refresh must not wait for one source
FRED = "https://fred.stlouisfed.org/series/"
EBP_CSV = "https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv"
EBP_PAGE = "https://www.federalreserve.gov/econres/notes/feds-notes/updating-the-recession-risk-and-the-excess-bond-premium-20161006.html"
FDIC_API = "https://api.fdic.gov/banks/financials"
FDIC_PAGE = "https://banks.data.fdic.gov/bankfind-suite/bankfind/details/"
# FDIC certificate of the (largest) US bank inside each group. JEF, LAZ and PJT have none
FDIC_BANKS = {"JPM": (628, "JPMorgan Chase Bank, N.A."), "BAC": (3510, "Bank of America, N.A."),
              "GS": (33124, "Goldman Sachs Bank USA"), "MS": (32992, "Morgan Stanley Bank, N.A.")}


class Series(NamedTuple):
    label: str
    freq: str     # D, M or Q
    scale: float  # source unit to shown unit
    fmt: str
    change: str   # "%" vs a year ago, "pts" for rates and shares, "$" for a margin that can be near zero
    lag: int      # days after the period ends by which it is normally out, with about 10 days to spare
    owner: str
    why: str
    url: Optional[str] = None


CENSUS, BLS, BEA, BOARD, EIA = ("US Census Bureau via FRED", "US Bureau of Labor Statistics via FRED",
                                "US Bureau of Economic Analysis via FRED", "Federal Reserve Board via FRED",
                                "US Energy Information Administration via FRED")
SERIES = {
    # banks
    "LOANS": Series("Loans at all US banks", "M", 1e-3, "${:,.2f}T", "%", 25, BOARD,
                    "Loans are what banks earn most of their interest on."),
    "DRCCLACBS": Series("Credit card loans past due", "Q", 1, "{:.2f}%", "pts", 75, BOARD,
                        "Share of card loans at US banks at least 30 days late. Cards have no collateral, so lenders watch them for stress among households."),
    # capital markets
    "GZ": Series("Company bond spread (proxy)", "M", 1, "{:.2f}% over Treasuries", "pts", 30, "Federal Reserve Board",
                 "The extra yield companies pay to borrow. Cheaper credit makes it easier to sell bonds and to fund deals.", EBP_PAGE),
    "CBLBSNNCB": Series("Company bonds outstanding (proxy)", "Q", 1e-6, "${:,.2f}T", "%", 85, BOARD,
                        "All bonds of US nonfinancial companies. It grows when companies issue more bonds than they repay."),
    # asset management
    "BOGZ1LM564090005Q": Series("Assets in US ETFs", "Q", 1e-6, "${:,.2f}T", "%", 85, BOARD,
                                "Fund fees are a share of assets. The total moves with markets as well as with new money."),
    "BOGZ1LM654090000Q": Series("Assets in US mutual funds", "Q", 1e-6, "${:,.2f}T", "%", 85, BOARD,
                                "Fund assets outside ETFs and money market funds, so the two together show where savings go."),
    # integrated oil
    "DCOILBRENTEU": Series("Brent crude oil", "D", 1, "${:,.2f} a barrel", "%", 12, EIA,
                           "The benchmark that most traded crude is priced against. Income from pumping oil moves with it."),
    "DHHNGSP": Series("Natural gas, Henry Hub, per million BTU", "D", 1, "${:,.2f}", "%", 12, EIA,
                      "The US benchmark for gas, the other main product these companies pump."),
    "MARGIN": Series("Refining margin (our calculation)", "D", 1, "${:,.2f} a barrel", "$", 12, EIA,
                     "Two barrels of gasoline and one of diesel in New York Harbor, less three of WTI crude, per barrel. A rough guide to what refineries earn.",
                     FRED + "DGASNYH"),
    # chips and software
    "B935RC1Q027SBEA": Series("Company spending on computers", "Q", 1, "${:,.1f}B annual rate", "%", 45, BEA,
                              "What US companies invest in servers and other computers, imports included. The closest official measure of demand for data center chips."),
    "IPG3344S": Series("US chip and component output", "M", 1, "index {:,.1f}", "%", 30, BOARD,
                       "Output of plants in the US. It shows the cycle but misses plants abroad, where most advanced chips are made."),
    "B985RC1Q027SBEA": Series("Company spending on software", "Q", 1, "${:,.1f}B annual rate", "%", 45, BEA,
                              "What US companies invest in software, bought or written in house. The closest official measure of business demand."),
    "REV518TMSA": Series("Hosting and data processing revenue", "Q", 1e-3, "${:,.1f}B", "%", 85, CENSUS,
                         "Quarterly US revenue of companies that rent out computing power or process data. Cloud hosting is part of it."),
    # internet
    "WPU366": Series("Price of online ads", "M", 1, "index {:,.1f}", "%", 30, BLS,
                     "What sellers of online ads charge in the US. Ads are the main income of search and social sites."),
    "RSNSR": Series("Sales of nonstore retailers", "M", 1e-3, "${:,.1f}B", "%", 30, CENSUS,
                    "Monthly US sales of sellers without shops, most of them online. The newest month is an early estimate."),
    "ECOMPCTSA": Series("Online share of retail sales", "Q", 1, "{:.1f}%", "pts", 65, CENSUS,
                        "Shows whether US shopping is still moving online."),
    # home improvement
    "MRTSSM4441USS": Series("Sales of building supply dealers", "M", 1e-3, "${:,.1f}B", "%", 60, CENSUS,
                            "Monthly US sales of home centers, hardware stores and similar shops: the industry itself."),
    "HPIPONM226S": Series("US house prices", "M", 1, "index {:,.1f}", "%", 70, "US Federal Housing Finance Agency via FRED",
                          "Home equity pays for many renovations, so home improvement retailers follow it."),
    "HOUST": Series("Homes started", "M", 1e-3, "{:,.2f}M homes, annual rate", "%", 30, "US Census Bureau and HUD via FRED",
                    "New homes need building materials."),
    # household products
    "CUUR0000SEGB": Series("Shop prices of personal care products", "M", 1, "index {:,.1f}", "%", 30, BLS,
                           "What US shoppers pay for items such as shampoo and toothpaste. It shows how fast the category raises prices."),
    "WPU0911": Series("Wood pulp, producer price", "M", 1, "index {:,.1f}", "%", 30, BLS,
                      "A main raw material of tissue, paper towels and diapers."),
    "WPU0662": Series("Plastic resin, producer price", "M", 1, "index {:,.1f}", "%", 30, BLS,
                      "A main raw material of bottles, caps and packs."),
    # health plans
    "DHLCRC1Q027SBEA": Series("US spending on health care services", "Q", 1e-3, "${:,.2f}T annual rate", "%", 45, BEA,
                              "Doctors, hospitals and other care, whoever pays. Care is the largest cost of a health insurer."),
    "PCU622622": Series("Hospital prices", "M", 1, "index {:,.1f}", "%", 30, BLS,
                        "What US hospitals get paid for care, a large part of what insurers pay out."),
    # aerospace and machinery
    "ANAPUO": Series("Order backlog, civil aircraft and parts", "M", 1e-3, "${:,.1f}B", "%", 45, CENSUS,
                     "Orders US factories have booked and not yet delivered. It shows how much work is waiting."),
    "AIRRPMTSID11": Series("Air travel on US airlines", "M", 1e-6, "{:,.1f}B passenger miles", "%", 125,
                           "US Bureau of Transportation Statistics via FRED",
                           "Miles flown by paying passengers in the month. Engines are serviced by use, and service is a large part of engine makers' sales."),
    "A33CNO": Series("New orders, construction machinery", "M", 1e-3, "${:,.2f}B", "%", 50, CENSUS,
                     "Orders at US makers of excavators, loaders and similar machines. Orders come before sales."),
    "TLNRESCONS": Series("Nonresidential construction", "M", 1e-6, "${:,.2f}T annual rate", "%", 45, CENSUS,
                         "US spending on roads, plants, offices and the like, the work heavy machines are bought for."),
}
MARGIN_PARTS = ("DGASNYH", "DDFUELNYH", "DCOILWTICO")
for _cert, _bank in FDIC_BANKS.values():
    SERIES[f"NIMYQ:{_cert}"] = Series("Net interest margin", "Q", 1, "{:.2f}%", "pts", 75, f"FDIC, {_bank} only",
                                      "Interest earned less interest paid, as a share of the assets that earn it, at an annual rate. It shows what lending earns.",
                                      f"{FDIC_PAGE}{_cert}")
    SERIES[f"NCLNLSR:{_cert}"] = Series("Bad loans", "Q", 1, "{:.2f}%", "pts", 75, f"FDIC, {_bank} only",
                                        "Share of the bank's loans 90 days or more late, or no longer earning interest. It shows the health of the loan book.",
                                        f"{FDIC_PAGE}{_cert}")

NONE = "No free industry figure we trust."
SUBSIDIARY = "FDIC figures cover the US bank inside the group, not the listed company."
# Yahoo's industry -> what someone covering it looks at first, and what the card has to admit
INDUSTRIES = {
    "Banks - Diversified": (["NIMYQ", "NCLNLSR", "LOANS", "DRCCLACBS"], SUBSIDIARY),
    "Capital Markets": (["GZ", "CBLBSNNCB", "NIMYQ"], "There is no free official count of deals. The two proxies show conditions for selling bonds and funding deals, not fees earned."),
    "Asset Management": (["BOGZ1LM564090005Q", "BOGZ1LM654090000Q"], "US funds only. Monthly flows by manager belong to private data firms."),
    "Oil & Gas Integrated": (["DCOILBRENTEU", "DHHNGSP", "MARGIN"], "Spot prices. What a company gets for its oil and gas differs by place and contract."),
    "Semiconductors": (["B935RC1Q027SBEA", "IPG3344S"], "US only. Worldwide chip sales are published by an industry group that restricts reuse."),
    "Software - Infrastructure": (["B985RC1Q027SBEA", "REV518TMSA"], "US only. No free official figure shows cloud services alone."),
    "Consumer Electronics": ([], f"{NONE} Counts of phones and computers sold belong to private research firms."),
    "Internet Content & Information": (["WPU366"], "This is a price only. There is no free and current official count of online ad spending."),
    "Internet Retail": (["RSNSR", "ECOMPCTSA", "REV518TMSA"], "US only. No free official figure shows cloud services alone."),
    "Home Improvement Retail": (["MRTSSM4441USS", "HPIPONM226S", "HOUST"], "Home resales and mortgage rates matter too, but their owners restrict reuse."),
    "Household & Personal Products": (["CUUR0000SEGB", "WPU0911", "WPU0662"], "US prices only. Market shares belong to private data firms."),
    "Healthcare Plans": (["DHLCRC1Q027SBEA", "PCU622622"], "These cover all US patients, not the members of one insurer."),
    "Aerospace & Defense": (["ANAPUO", "AIRRPMTSID11"], "US factories and US airlines only."),
    "Farm & Heavy Construction Machinery": (["A33CNO", "TLNRESCONS"], "US only. Neither covers mining or power equipment."),
}


def _fdic(start: str) -> dict[str, pd.Series]:
    """Quarterly ratios of every bank in one request, dated by the first day of the quarter like FRED."""
    certs = " OR ".join(str(c) for c, _ in FDIC_BANKS.values())
    resp = macro_us.requests.get(FDIC_API, timeout=TIMEOUT, params={
        "filters": f"CERT:({certs}) AND REPDTE:[{start.replace('-', '')} TO 99991231]",
        "fields": "CERT,REPDTE,NIMYQ,NCLNLSR", "limit": 200, "format": "json"})
    resp.raise_for_status()
    d = pd.DataFrame([r["data"] for r in resp.json()["data"]])
    d.index = pd.to_datetime(d["REPDTE"].astype(str)).dt.to_period("Q").dt.start_time
    return {f"{k}:{c}": pd.to_numeric(g[k], errors="coerce") for c, g in d.groupby("CERT") for k in ("NIMYQ", "NCLNLSR")}


def fetch_industry(as_of: str, have: pd.DataFrame | None = None) -> pd.DataFrame:
    """Every series as rows of series, date, value. A source that fails is logged and left out (n/a on the page);
    `have` is what an earlier run for the same date got, so only the missing series are asked for again."""
    start = f"{int(as_of[:4]) - 4}-01-01"
    done = set(have["series"]) if have is not None else set()
    jobs = {i: (lambda i=i: {i: macro_us.fred_series(i, start, TIMEOUT)})
            for i in [*SERIES, *MARGIN_PARTS] if ":" not in i and i not in ("GZ", "MARGIN")}
    jobs["GZ"] = lambda: {"GZ": macro_us.csv_series(EBP_CSV, "gz_spread", TIMEOUT)[start:]}
    jobs = {k: v for k, v in jobs.items() if k not in done}
    if not {i for i in SERIES if ":" in i} <= done:
        jobs["FDIC"] = lambda: _fdic(start)

    def run(item):
        try:
            return item[1]()
        except Exception as exc:  # noqa: BLE001  context only: never worth failing the refresh
            logger.warning("Industry figure %s not fetched: %s", item[0], str(exc)[:200])
            return {}

    with ThreadPoolExecutor(8) as pool:
        # no gaps, no infinities, one value a date: the export must never trip over a source
        got = {k: s[(s.abs() < float("inf")) & ~s.index.duplicated(keep="last")] for part in pool.map(run, jobs.items()) for k, s in part.items()}
    new = [pd.DataFrame({"series": k, "date": s.index, "value": s.values}) for k, s in got.items() if len(s)]
    parts = [*([have] if done else []), *new]
    return pd.concat(parts, ignore_index=True).drop_duplicates(["series", "date"], keep="last") if parts else pd.DataFrame(columns=["series", "date", "value"])


def figure(s: pd.Series, spec: Series, as_of: str) -> dict:
    """Latest value, its period, the change on the same calendar period a year earlier (never a row count) and
    about 3 years of history with gaps as None. Unknown parts are None and print as n/a."""
    out = {"label": spec.label, "value": None, "period": None, "change": None, "late": False, "history": [],
           "why": spec.why, "source": spec.owner, "url": spec.url}
    today, daily = pd.Timestamp(as_of), spec.freq == "D"
    s = s.dropna().sort_index() * spec.scale
    s = s[s.index <= today]
    if s.empty:
        return out
    last, value, step = s.index[-1], float(s.iloc[-1]), pd.DateOffset(months=3 if spec.freq == "Q" else 1)
    year_ago = last - pd.DateOffset(years=1)
    # markets close on different days each year: the last price in the week up to the same date
    prior = s[year_ago - pd.Timedelta(days=6 if daily else 0):year_ago]
    if len(prior):
        old = float(prior.iloc[-1])
        out["change"] = (f"{(value / old - 1) * 100:+.1f}%" if spec.change == "%" and old > 0
                         else f"{value - old:+.2f} pts" if spec.change == "pts"
                         else f"{'-' if value < old else '+'}${abs(value - old):.2f}" if spec.change == "$" else None)
    due = last if daily else last + step + step  # the day after the next period ends
    grid = s.resample("MS").last() if daily else s
    grid = grid.reindex([grid.index[-1] - k * step for k in range(12 if spec.freq == "Q" else 36, -1, -1)])
    return {**out, "value": spec.fmt.format(value), "late": bool(today > due + pd.Timedelta(days=spec.lag)),
            "period": (f"{last:%b} {last.day}, {last.year}" if daily else f"Q{last.quarter} {last.year}" if spec.freq == "Q" else f"{last:%b %Y}"),
            "history": [None if pd.isna(v) else float(f"{v:.4g}") for v in grid]}


def industry_block(obs: pd.DataFrame, as_of: str, tickers: list[str], industries: dict[str, str]) -> dict:
    """`series`: each figure once. `tickers`: which of them each name shows, so names in one industry share them."""
    by_id = {k: g.set_index("date")["value"] for k, g in obs.groupby("series")}
    if all(k in by_id for k in MARGIN_PARTS):
        gas, diesel, crude = (by_id[k] for k in MARGIN_PARTS)
        by_id["MARGIN"] = (42 * (2 * gas + diesel) / 3 - crude).dropna()  # 42 gallons a barrel; only days with all three
    out = {}
    for t in tickers:
        name = industries.get(t)
        ids, note = INDUSTRIES.get(name, ([], NONE))
        cert = FDIC_BANKS.get(t, (None,))[0]
        ids = [f"{i}:{cert}" if i in ("NIMYQ", "NCLNLSR") else i for i in ids if cert or i not in ("NIMYQ", "NCLNLSR")]
        out[t] = {"industry": name if isinstance(name, str) else None, "series": ids,
                  "note": f"{note} {SUBSIDIARY}" if cert and SUBSIDIARY not in note else note}
    used = dict.fromkeys(i for v in out.values() for i in v["series"])
    empty = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    return {"tickers": out, "series": {i: {**figure(by_id.get(i, empty), SERIES[i], as_of), "url": SERIES[i].url or FRED + i} for i in used}}
