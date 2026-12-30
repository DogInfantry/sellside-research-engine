"""
export_dashboard_data.py: write dashboard_data.json for the Vercel dashboard (index.html).

Reuses the v2 pipeline (screening, value_ticker, risk, catalysts). Missing values are
written as null and shown as n/a on the page; nothing is invented.

Usage:
    python main_v2.py fetch-all --as-of 2026-09-22
    python export_dashboard_data.py --as-of 2026-09-22 --skip-fetch
CI adds --log-calls, which appends the day's calls to calls.csv. Local runs only read that file.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from trg_workbench.analytics.screening import RETURN_WINDOWS, build_research_dataset
from trg_workbench.analytics.summaries import build_catalyst_calendar
from trg_workbench.analytics.valuation import (ADVISORY_FIRMS, BALANCE_SHEET_INDUSTRIES, EQUITY_PREMIUM, GROWTH_CAP, REINVESTMENT_CAP,
                                                build_comps_table, football_field, nopat_dcf, peer_prices, residual_income_value,
                                                reverse_dcf)
from trg_workbench.calls import (NOT_RATED, append_calls, call_rows, expected_return, house_calls_complete, house_row,
                                 last_house_ratings, read_calls, street_rating, street_row)
from trg_workbench.config import CACHE_DIR, CALLS_PATH, NORMALIZED_DIR, SP500_TOTAL_RETURN, US_SECTOR_PROXIES
from trg_workbench.industry import industry_block
from trg_workbench.io_utils import load_dataframe
from trg_workbench.pipeline_v2 import (
    _load_ecb,
    _load_fundamentals,
    _load_industry,
    _load_prices,
    _load_quarterly,
    ttm_quarters,
    _load_security_master,
    _load_sentiment,
    _market_ranges,
    _prices_wide,
    fetch_data_v2,
    house_value,
    risk_with_market,
    value_universe,
)
from trg_workbench.scorecard import BASKETS, last_street_change, rating_marks, scorecard, what_changed

WACC_STEPS = [-2, -1, 0, 1, 2]  # pct points around each ticker's own WACC
TGS = [1.5, 2.0, 2.5, 3.0]
FACTORS = {"valuation": "valuation_score", "growth": "growth_score", "quality": "quality_score",
           "momentum": "momentum_score", "consensus": "forward_score"}
# yfinance sector -> SPDR sector ETF already fetched with the prices (no XLB: Basic Materials shows n/a)
SECTOR_ETF = {"Technology": "XLK", "Communication Services": "XLC", "Consumer Cyclical": "XLY",
              "Consumer Defensive": "XLP", "Financial Services": "XLF", "Healthcare": "XLV", "Energy": "XLE",
              "Industrials": "XLI", "Real Estate": "XLRE", "Utilities": "XLU"}
# comps column -> display scale (100 = shown in %)
VS_SECTOR = {"fwd_pe": 1, "ev_ebitda": 1, "ev_sales": 1, "peg": 1, "fcf_yield": 100, "growth": 100,
             "margin": 100, "roe": 100, "net_debt_ebitda": 1}


def num(x, scale: float = 1.0, nd: int = 2):
    """Finite float rounded to nd places, else None (JSON null)."""
    try:
        v = float(x) * scale
    except (TypeError, ValueError):
        return None
    return round(v, nd) if math.isfinite(v) else None


def implied_cagr(price: float, firm: dict, wacc: float, tg: float):
    try:
        return reverse_dcf(price, wacc, tg, **firm)["implied_cagr"]
    except ValueError:
        return None


def fcf_ttm(q: pd.DataFrame) -> float | None:
    """Real TTM free cash flow (operating cash flow less capex), negative or not; None when Yahoo has no TTM."""
    return num(q["ttm_ocf"].iloc[0] + q["ttm_capex"].iloc[0]) if len(q) and "ttm_ocf" in q else None


def sector_context(comps: pd.DataFrame, ticker: str) -> dict:
    """Stock vs the median of its sector peers in the fetched US universe (the stock itself excluded)."""
    me = comps[comps["ticker"] == ticker]
    sector = me["sector"].iloc[0] if len(me) else None
    peers = comps[(comps["sector"] == sector) & (comps["ticker"] != ticker)]
    out = {"etf": SECTOR_ETF.get(sector), "peers": len(peers)}
    for key, scale in VS_SECTOR.items():
        has = key in comps
        vals = peers[key].dropna() if has else peers.iloc[:0]
        out[key] = num(me[key].iloc[0], scale) if has and len(me) else None
        # a median needs at least half the peers: one asset manager is not the median of seven banks and brokers
        out[f"{key}_median"] = num(vals.median(), scale) if len(vals) and 2 * len(vals) >= len(peers) else None
    return out


def sector_block(wide: pd.DataFrame) -> dict:
    """Sector ETF and S&P 500 returns over US sessions (days any of them has a close). Yahoo drops single days
    per series (09-22 for XLK and SPX but not XLE): a window missing its start or end close is n/a, never
    stretched back to an earlier close, so every value covers exactly its window."""
    px = wide[[c for c in [*US_SECTOR_PROXIES, "SPX"] if c in wide]].dropna(how="all")
    if len(px) < 64:
        return {"as_of": None, "rows": []}
    rets = {k: px.iloc[-1] / px.iloc[-1 - n] - 1 for k, n in RETURN_WINDOWS.items()}  # NaN if a close is missing
    rets["ret_ytd"] = px.iloc[-1] / px[px.index.year < px.index[-1].year].iloc[-1] - 1
    rets["prior_2m"] = px.iloc[-22] / px.iloc[-64] - 1  # 3M to 1M ago: does not overlap the last month
    return {"as_of": px.index[-1].strftime("%Y-%m-%d"), "rows": [
        {"etf": t, "name": US_SECTOR_PROXIES.get(t, "S&P 500"), **{k: num(r[t], 100, 1) for k, r in rets.items()}}
        for t in px.columns]}


def pe_growth_fit(comps: pd.DataFrame) -> dict | None:
    """OLS line of forward P/E on consensus revenue growth (pp) across the universe; None under 3 names."""
    d = comps[(comps["fwd_pe"] > 0) & comps["growth"].notna()]
    if len(d) < 3:
        return None
    x, y = d["growth"] * 100, d["fwd_pe"]
    slope, intercept = np.polyfit(x, y, 1)
    return {"slope": num(slope, nd=3), "intercept": num(intercept), "r2": num(np.corrcoef(x, y)[0, 1] ** 2), "n": len(d)}


def quarterly_block(q: pd.DataFrame, bank: bool) -> dict:
    """Reported quarters (Yahoo keeps 4 to 7; up to 8 shown), plus TTM DuPont ROE and earnings quality from the
    last 4 quarters and the latest balance sheet. Under 4 quarters there is no TTM. Earnings quality and the dollar
    totals from sales to free cash flow (`cash`) are n/a for banks, brokers and insurers: their operating cash flow
    is funding, not earnings."""
    cols = ["revenue", "eps", "net_income", "operating_income", "ocf", "capex", "total_assets", "equity"]
    q = q.reindex(columns=["period_end", *cols]).dropna(subset=["period_end"]).sort_values("period_end").copy()
    q[cols] = q[cols].apply(pd.to_numeric, errors="coerce")
    ratio = lambda a, b, scale=1, nd=2: num(a / b, scale, nd) if b else None  # NaN in, None out
    bs = q.dropna(subset=["total_assets", "equity"])
    # Yahoo's balance sheet reaches further back than its income statement: those dates are not quarters
    q = q.dropna(subset=["revenue", "eps", "net_income"], how="all").tail(8)
    full = ttm_quarters(q)
    ttm_ok = full is not None
    t = full[["revenue", "operating_income", "net_income", "ocf", "capex"]].sum(min_count=4) if ttm_ok else {}
    rev, op, ni, ocf, capex = (t.get(k, float("nan")) for k in ["revenue", "operating_income", "net_income", "ocf", "capex"])
    if ttm_ok:
        bs = bs[bs["period_end"] <= full["period_end"].iloc[-1]]
    through = full["period_end"].iloc[-1].strftime("%Y-%m-%d") if ttm_ok else None
    assets, equity = (bs["total_assets"].iloc[-1], bs["equity"].iloc[-1]) if len(bs) else (float("nan"),) * 2
    return {
        "quarters": [{"period": r.period_end.strftime("%Y-%m-%d"), "revenue_b": num(r.revenue, 1e-9), "eps": num(r.eps),
                      # a broker's "operating income" leaves out interest expense, its main cost: not comparable
                      "op_margin": None if bank else ratio(r.operating_income, r.revenue, 100, 1)} for r in q.itertuples()],
        "dupont": {"net_margin": ratio(ni, rev, 100, 1), "asset_turnover": ratio(rev, assets, nd=3),
                   "equity_multiplier": ratio(assets, equity), "roe": ratio(ni, equity, 100, 1),
                   "through": through},
        "cash": None if bank else {"sales_b": num(rev, 1e-9), "operating_profit_b": num(op, 1e-9), "net_profit_b": num(ni, 1e-9),
                                   "operating_cash_b": num(ocf, 1e-9), "free_cash_b": num(ocf + capex, 1e-9), "through": through},
        "quality": {"cfo_ni": ratio(ocf, ni) if not bank and ni > 0 else None,
                    "capex_pct_revenue": None if bank else ratio(-capex, rev, 100, 1),
                    "fcf_margin": None if bank else ratio(ocf + capex, rev, 100, 1)},
    }


def spread_on_shared_dates(ten: pd.Series, two: pd.Series) -> tuple:
    """10Y minus 2Y on the last day both have a value, and its change since the previous shared day.
    FRED's 2Y lags Yahoo's 10Y by a day and each skips days the other has."""
    both = pd.concat([ten, two], axis=1, sort=True).dropna()
    if len(both) < 2:
        return None, None, None
    s = both.iloc[:, 0] - both.iloc[:, 1]
    return both.index[-1].strftime("%Y-%m-%d"), round(float(s.iloc[-1]), 3), round(float(s.iloc[-1] - s.iloc[-2]), 4)


def sentiment_block(s: dict | None, sm_row: dict) -> dict:
    """Next fiscal year EPS revisions, the last 4 earnings surprises, the recommendation trend, 6 month insider
    activity and short interest. Missing pieces stay None (n/a); a % change needs a positive base."""
    s = s or {}
    chg = lambda a, b: num((a / b - 1) * 100, nd=1) if num(a) is not None and num(b) is not None and b > 0 else None
    count = lambda v: int(v) if num(v) is not None else None
    trend = (s.get("eps_trend") or {}).get("+1y") or {}
    revs = (s.get("eps_revisions") or {}).get("+1y") or {}
    ins = s.get("insider") or {}
    net, held = num(ins.get("net_shares")), num(ins.get("held"))
    before = held - net if net is not None and held is not None else None  # insider holdings 6 months ago
    return {
        "eps_next_fy": num(trend.get("current")),
        "rev_30d": chg(trend.get("current"), trend.get("30daysAgo")),
        "rev_90d": chg(trend.get("current"), trend.get("90daysAgo")),
        "up_30d": count(revs.get("upLast30days")), "down_30d": count(revs.get("downLast30days")),
        "surprises": [{"quarter": q.get("quarter"), "actual": num(q.get("actual")), "estimate": num(q.get("estimate")),
                       "surprise_pct": num(q.get("surprise_pct"), 100, 1)} for q in (s.get("surprises") or [])][-4:],
        "recommendations": [{"period": r.get("period"), **{k: count(r.get(k)) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}}
                            for r in (s.get("recommendations") or [])],
        "insider": {"purchases": count(ins.get("purchases")), "sales": count(ins.get("sales")),
                    "net_shares": count(ins.get("net_shares")),
                    # computed here: Yahoo's own % can carry the wrong sign
                    "net_pct": num(net / before * 100, nd=1) if before and before > 0 else None},
        "short": {"pct_float": num(sm_row.get("short_pct_float"), 100, 2), "days_to_cover": num(sm_row.get("short_ratio"), nd=1),
                  "change_pct": chg(sm_row.get("shares_short"), sm_row.get("shares_short_prior"))},
    }


def main_assumption(val: dict | None, bank: dict | None) -> tuple[str | None, bool]:
    """The input the value leans on most, in words, and whether the growth input hit our cap."""
    if bank:
        return (f"Return on equity stays at {bank['roe']:.1%} for good, against a cost of equity of "
                f"{bank['cost_of_equity']:.1%} and {bank['growth']:.1%} growth."), False
    if not val:
        return None, False
    i = val["inputs"]
    g, consensus = i["base_growth"], num(i["consensus_growth"])
    if g >= GROWTH_CAP:
        source = f"consensus is {i['consensus_growth']:.1%}" if consensus else "no consensus"
        return (f"Growth starts at our {GROWTH_CAP:.0%} cap ({source}) and only {i['reinvestment']:.0%} of after tax profit "
                f"is reinvested today. If that growth fades fastest (0.70), the value is ${val['fade_values'][0.70]:,.0f}."), True
    text = (f"Growth starts at {g:.1%} ({"next year's revenue consensus" if consensus else 'no consensus estimate'}) "
            f"and moves toward 2.5%.")
    if i["reinvestment"] >= REINVESTMENT_CAP:
        text += f" Reinvestment eases from {REINVESTMENT_CAP:.0%} of after tax profit (our cap) to a normal rate by year 10."
    return text, False


def house_block(price: float, val: dict | None, bank: dict | None, call: tuple[int, str] | None, of: int) -> dict:
    """Our relative rating with what it rests on: rank, value, gap to price, 12 month return, main assumption."""
    if not call:
        return {**dict.fromkeys(["rank", "value", "bear", "bull", "gap", "expected_return",
                                 "cost_of_equity", "assumption"]),
                "rating": NOT_RATED, "of": of, "growth_capped": False}
    value, ke = house_value(val, bank)
    bear, bull = ((val["scenarios"][f"{k} Case"]["intrinsic_value_per_share"] for k in ("Bear", "Bull")) if val
                  else bank["football_field"]["methods"]["Residual Income"][::2])
    text, capped = main_assumption(val, bank)
    return {"rating": call[1], "rank": call[0], "of": of, "value": num(value), "bear": num(bear), "bull": num(bull),
            "gap": num(value / price - 1, 100, 1),
            "expected_return": num(expected_return(value, ke, price), 100, 1), "cost_of_equity": num(ke, 100),
            "assumption": text, "growth_capped": capped}


def what_if(price: float, val: dict | None, bank: dict | None) -> dict | None:
    """The values behind the page's sliders, so the page only looks numbers up. Flat lists, row by row over `axes`:
    `values` per share, `needs` (what today's price takes) over every axis but the first, and for a DCF `path`, our
    10 year growth over growth and fade. The middle stop of each axis is the published case."""
    # 7 stops that reach what the price needs, in whole points; past 10 points a stop the slider would skip too much
    def stops(own, need):
        step = min(max(math.ceil(abs(need - own) * 100 / 3), 1), 10) / 100 if need is not None else 0.05
        return [own + k * step for k in range(-3, 4)]

    if val:
        i, firm = val["inputs"], val["firm"]
        tg = val["scenarios"]["Base Case"]["tgr_used"]
        growth = stops(i["base_growth"], (val["reverse_dcf"] or {}).get("implied_growth_rate"))
        waccs, fades = val["sensitivity_axes"]["wacc"], list(val["fade_values"])
        # no value at a WACC that is not above terminal growth (low rates and a low beta): n/a, not a failed export
        run = lambda g, w, f: nopat_dcf(growth=g, terminal_growth=tg, wacc=w, fade=f, **firm) if w > tg else {}
        return {"axes": {"growth": [num(g, 100, 1) for g in growth], "wacc": [num(w, 100, 1) for w in waccs],
                         "fade": [num(f, 100, 0) for f in fades]},
                "values": [num(run(g, w, f).get("intrinsic_value_per_share")) for g in growth for w in waccs for f in fades],
                "needs": [num(implied_cagr(price, {**firm, "fade": f}, w, tg), 100, 1) for w in waccs for f in fades],
                "path": [num(run(g, waccs[-1], f)["growth_cagr"], 100, 1) for g in growth for f in fades]}
    if bank:
        g, book, r = bank["growth"], bank["book_value"], bank["cost_of_equity"]
        need = lambda coe: g + price / book * (coe - g)  # residual income solved for the return on equity
        roes, coes = stops(bank["roe"], need(r)), [r + d for d in (-0.02, -0.01, 0.0, 0.01, 0.02)]
        cells = [residual_income_value(book, roe, coe, g) for roe in roes for coe in coes]
        return {"axes": {"roe": [num(x, 100, 1) for x in roes], "coe": [num(x, 100, 1) for x in coes]},
                "values": [num(c["value_per_share"]) if c else None for c in cells],
                "needs": [num(need(c), 100, 1) if c > g else None for c in coes]}
    return None


def case_lines(b: dict) -> dict:
    """The For and Watch lines of the first screen: fixed rules on exported fields, each with its number. A rule
    whose data is missing, or whose number is unremarkable, says nothing."""
    out = {"for": [], "watch": []}
    say = lambda good, text: out["for" if good else "watch"].append(text)

    rd, ri, wi = b["reverse_dcf"], b["residual_income"], b["what_if"]
    need, own = rd["implied_cagr"], rd["own_cagr"]
    if need is not None and own is not None and abs(need - own) >= 1:
        say(need < own, f"The price needs profit growth of {need:.1f}% a year for 10 years. Our model has {own:.1f}%.")
    elif ri and wi and ri["roe"] is not None:
        need, own = wi["needs"][len(wi["needs"]) // 2], ri["roe"]
        if need is not None and abs(need - own) >= 1:
            say(need < own, f"The price needs a return on equity of {need:.1f}% for good. The last 12 months had {own:.1f}%.")
    rate = rd["profit_base_rate"]
    if rate and rate["share"] < 5:
        say(False, f"Growing {need:.1f}% a year is {rate['real_cagr']:.1f}% after inflation, which is rare: of 10 year periods that began with sales above $50B, "
                   f"{rate['share']:.1f}% had net income growing more than {rate['threshold']:.0f}% a year after inflation.")

    pe, peers, n = (b["vs_sector"][k] for k in ("fwd_pe", "fwd_pe_median", "peers"))
    if pe and peers and abs(pe / peers - 1) >= 0.15:
        who = "the sector peer median" if n > 1 else "its only sector peer here"
        say(pe < peers, f"Forward P/E of {pe:.1f}× is {abs(pe / peers - 1):.0%} {'below' if pe < peers else 'above'} {who}, {peers:.1f}×.")

    s = b["sentiment"]
    rev, up, down = s["rev_90d"], s["up_30d"], s["down_30d"]
    turned = up is not None and down is not None and (down > up if (rev or 0) > 0 else up > down)
    if rev is not None and abs(rev) >= 2 and not turned:  # the last 30 days contradict the 90 day change: say nothing
        counts = f" In the last 30 days: {up} up, {down} down." if up is not None and down is not None else ""
        say(rev > 0, f"Analysts {'raised' if rev > 0 else 'cut'} next fiscal year's EPS estimate by {abs(rev):.1f}% in 90 days.{counts}")

    cash = b["quality"]["cfo_ni"]
    if cash is not None and (cash >= 1.2 or cash < 0.8):
        say(cash >= 1.2, f"Operating cash flow is {cash:.2f}× net income over the last 12 months.")

    short, change = s["short"]["pct_float"], s["short"]["change_pct"]
    if short is not None and short >= 5:
        say(False, f"{short:.1f}% of the float is sold short" + (f", {change:+.1f}% on the month before." if change is not None else "."))

    high = next((m["high"] for m in b["football"] if m["method"] == "52-Week Range"), None)
    if high and b["price"] / high <= 0.75:
        say(False, f"The price is {1 - b['price'] / high:.0%} below its 52 week high of ${high:,.0f}.")
    return out


def ticker_block(row: pd.Series, px: pd.Series, val: dict | None, risk: pd.Series | None,
                 commentary: dict | None, bank: dict | None = None, market_ff: dict | None = None) -> dict:
    price = float(px.iloc[-1])
    prev = float(px.iloc[-2]) if len(px) > 1 else price
    target = num(row.get("target_mean"))

    dcf = {**dict.fromkeys(["bear", "base", "bull", "wacc", "debt_weight", "terminal_growth", "rf", "ebit_b", "ebit_basis", "ebit_through",
                            "reinvestment", "growth", "terminal_share", "fades"]), "fade_values": [], "grid": []}
    rdcf = {"implied_cagr": None, "own_cagr": None, "consensus_growth": None, "profit_base_rate": None, "sensitivity": []}
    if val:
        inputs = val["inputs"]
        cases = {k: val["scenarios"][f"{k.title()} Case"] for k in ("bear", "base", "bull")}
        dcf = {
            **{k: num(c["intrinsic_value_per_share"]) for k, c in cases.items()},
            "wacc": num(inputs["wacc"], 100, 1), "debt_weight": num(inputs["debt_weight"], 100, 1),
            "terminal_growth": num(cases["base"]["tgr_used"], 100, 1),
            "rf": num(inputs["risk_free_rate"], 100),
            "ebit_b": num(inputs["ebit"], 1e-9, 3), "ebit_basis": inputs["ebit_basis"], "ebit_through": inputs["ebit_through"],
            "reinvestment": num(inputs["reinvestment"], 100, 0), "growth": num(inputs["base_growth"], 100, 1),
            "terminal_share": num(cases["base"]["terminal_pct_of_ev"], 100, 0),
            # how much of the growth gap is left after each year, and the base value if only that changes
            "fades": {k: num(c["fade_used"], 100, 0) for k, c in cases.items()},
            "fade_values": [{"fade": num(k, 100, 0), "value": num(v)} for k, v in val["fade_values"].items()],
            # value per share across WACC and terminal growth, centred on this ticker's WACC and 2.5%
            "grid": [{"wacc": num(w, 100, 1), "tg": num(g, 100, 1), "value": num(val["sensitivity_df"].iat[i, j])}
                     for j, g in enumerate(val["sensitivity_axes"]["tg"]) for i, w in enumerate(val["sensitivity_axes"]["wacc"])],
        }
        # same consensus revenue growth the DCF starts from; n/a when there is no estimate
        rdcf["consensus_growth"] = num(inputs.get("consensus_growth"), 100, 1)
        if val["reverse_dcf"]:
            rev, rate = val["reverse_dcf"], val["reverse_dcf"]["base_rate"]
            rdcf.update(implied_cagr=num(rev["implied_cagr"], 100, 1), own_cagr=num(rev["own_cagr"], 100, 1),
                        profit_base_rate=rate and {k: num(v, 100, 1) for k, v in rate.items()})
        waccs = [round(dcf["wacc"] + s, 1) for s in WACC_STEPS]
        rdcf["sensitivity"] = [
            {"wacc": w, "tg": tg, "implied": num(implied_cagr(price, val["firm"], w / 100, tg / 100), 100, 1)}
            for tg in TGS for w in waccs
        ]

    r = risk if risk is not None else {}
    ff = (val or bank or {}).get("football_field") or market_ff
    return {
        "name": row.get("long_name") if isinstance(row.get("long_name"), str) else row.get("company_name"),
        "sector": row.get("sector") if isinstance(row.get("sector"), str) else None,
        "price": num(price),
        "price_change": num(price - prev),
        "price_change_pct": num((price / prev - 1) * 100) if prev else None,
        "market_cap_b": num(row.get("market_cap"), 1e-9, 0),
        "rating": street_rating(target, price),  # the Street's, against the close shown; ours is `house`
        "price_target": num(row.get("target_mean")),
        "composite_score": num(row.get("research_score"), 100, 0),
        "dcf": dcf,
        "reverse_dcf": rdcf,
        "football": [{"method": k, "low": num(lo), "mid": num(mid), "high": num(hi)}
                     for k, (lo, mid, hi) in ff["methods"].items()] if ff else [],
        "residual_income": None if not bank else {
            "value": num(bank["value_per_share"]), "justified_pb": num(bank["justified_pb"]),
            "actual_pb": num(bank["actual_pb"]), "roe": num(bank["roe"], 100, 1), "book_value": num(bank["book_value"]),
            "cost_of_equity": num(bank["cost_of_equity"], 100, 1), "growth": num(bank["growth"], 100, 1)},
        "factors": {k: num(row.get(col), 100, 0) for k, col in FACTORS.items()},
        "risk": {
            "var_95": num(r.get("var_95_1d"), -100), "cvar": num(r.get("cvar_95_1d"), -100),
            "beta": num(r.get("beta")), "sharpe": num(r.get("sharpe")), "sortino": num(r.get("sortino")),
            "max_drawdown": num(r.get("max_drawdown"), 100),
            "vol_21d": num(r.get("vol_21d"), 100, 1), "vol_63d": num(r.get("vol_63d"), 100, 1),
        },
        "price_history": [{"date": d.strftime("%Y-%m-%d"), "price": num(p)} for d, p in px.tail(126).items()],
        "commentary": None if not commentary else {
            "tone": str(commentary.get("analyst_qa_tone", "")).upper() or None,
            "tone_score": num(commentary.get("tone_score")),
            "guidance": commentary.get("guidance_summary"),
            "themes": commentary.get("catalyst_flags") or [],
            "risk_flags": commentary.get("key_risks") or [],
        },
        "financials": {
            "revenue_growth_yoy": num(row.get("revenue_growth"), 100, 1),
            "net_margin": num(row.get("net_margin"), 100, 1),
            "pe_ttm": num(row.get("pe_ratio"), nd=1),
            "eps_next_yr": num(row.get("eps_avg_next_year")),
        },
    }


def macro_block(as_of: str) -> tuple[dict, dict, dict]:
    """Latest values, preformatted 1-day changes (bps for yields, % for commodities) and each series' last date.
    The 2Y comes from FRED and can lag Yahoo's 10Y by a day, so the page shows its date."""
    path = NORMALIZED_DIR / f"us_macro_{as_of}.csv"
    m = load_dataframe(path).set_index("key") if path.exists() else pd.DataFrame()
    val = lambda k: num(m.at[k, "value"], nd=3) if k in m.index else None
    chg = lambda k: num(m.at[k, "chg_1d"], nd=4) if k in m.index else None

    def fmt(c, unit):
        if c is None:
            return None
        if unit:  # yields are in pct points (x100 = bps); commodity chg is a fraction (x100 = %)
            c *= 100
        return f"{c:+.{1 if unit else 2}f}{unit}"

    macro = {k: val(k) for k in ["ust_10y", "ust_2y", "tbill_3m", "ust_30y", "vix", "dxy", "wti"]}
    changes = {"ust_10y": fmt(chg("ust_10y"), "bps"), "ust_2y": fmt(chg("ust_2y"), "bps"),
               "tbill_3m": fmt(chg("tbill_3m"), "bps"),
               "vix": fmt(chg("vix"), ""), "dxy": fmt(chg("dxy"), ""), "wti": fmt(chg("wti"), "%")}
    dates = {k: str(m.at[k, "as_of"]) for k in macro if k in m.index and "as_of" in m}
    # the spread on the last day both legs have (never a stale 2Y against today's 10Y), from the series caches
    legs = [CACHE_DIR / f"us_macro_{k}_{as_of}.csv" for k in ("ust_10y", "ust_2y")]
    if all(p.exists() for p in legs):
        ten, two = (load_dataframe(p, parse_dates=["date"]).set_index("date")["value"] for p in legs)
        dates["spread_2s10s"], macro["spread_2s10s"], change = spread_on_shared_dates(ten, two)
        changes["spread_2s10s"] = fmt(change, "bps")

    fx = _load_ecb(as_of)
    fx = fx.loc[fx["label"] == "EURUSD"].sort_values("date") if not fx.empty else fx
    macro["eurusd"] = num(fx["value"].iloc[-1], nd=4) if len(fx) else None
    if len(fx) > 1:
        changes["eurusd"] = f"{fx['value'].iloc[-1] - fx['value'].iloc[-2]:+.4f}"
    return macro, changes, dates


def stale_close(data: dict) -> tuple[str, str] | None:
    """(newest stock close, newest S&P 500 close) when the stocks are behind: Yahoo can leave out a day for every stock."""
    stocks = max(b["price_history"][-1]["date"] for b in data["tickers"].values())
    market = max((p["date"] for p in data["benchmarks"].get("SPX", [])), default="")
    return (stocks, market) if stocks < market else None


def scorecard_block(log: list[dict], as_of: str, blocks: dict, spx: pd.Series | None) -> dict:
    """House and Street track record from the call log, and today's spread of ratings."""
    full = _prices_wide(_load_prices(as_of, full=True))
    # stock prices include dividends, so the market should too; the price index is a labelled stand-in
    tr = SP500_TOTAL_RETURN in full
    market = full[SP500_TOTAL_RETURN] if tr else spx
    px = full[[t for t in sorted({c["ticker"] for c in log}) if t in full]]  # also names no longer covered
    # no "N/A" among the Street's labels: a name without a target is Not rated, as in the log
    today = {"house": [b["house"]["rating"] for b in blocks.values()],
             "street": [NOT_RATED if b["rating"] == "N/A" else b["rating"] for b in blocks.values()]}
    return {"market_name": "S&P 500 total return" if tr else "S&P 500, without dividends",
            "house": scorecard(log, px, market, "house"), "street": scorecard(log, px, market, "street"),
            "distribution": {who: [{"rating": r, "count": got.count(r), "share": num(got.count(r) / len(got), 100, 0)}
                                   for r in [*BASKETS[who][0], NOT_RATED]] for who, got in today.items() if got}}


def build_dashboard(as_of: str, calls_path: Path | str = CALLS_PATH) -> dict:
    as_of_date = date.fromisoformat(as_of)
    prices = _load_prices(as_of)
    fundamentals = _load_fundamentals(as_of)
    security_master = _load_security_master(as_of)
    if prices.empty or fundamentals.empty:
        raise SystemExit(f"No normalized data for {as_of}. Run: python main_v2.py fetch-all --as-of {as_of}")

    wide = _prices_wide(prices)
    macro, macro_chg, macro_as_of = macro_block(as_of)
    # live rates: 10Y for the DCF discount rate, 3M bill for Sharpe/Sortino; without them the old 5.3% default stays
    dcf_rf = macro["ust_10y"] / 100 if macro["ust_10y"] is not None else 0.053
    cash_rf = macro["tbill_3m"] / 100 if macro["tbill_3m"] is not None else 0.053
    research = build_research_dataset(fundamentals, prices, security_master, as_of_date)
    universe = [t for t in research["ticker"] if t in wide.columns]
    risk = risk_with_market(wide, universe, as_of, cash_rf)

    commentary = {}
    try:
        from trg_workbench.llm.pipeline import build_management_commentary
        commentary = {c["ticker"]: c for c in build_management_commentary(universe, as_of_date)}
    except Exception:  # noqa: BLE001  cached transcripts are optional
        pass

    quarterly = _load_quarterly(as_of)
    vals, bank_vals, calls = value_universe(universe, security_master, fundamentals, wide, quarterly, dcf_rf,
                                            last_house_ratings(calls_path))
    close = {t: float(wide[t].dropna().iloc[-1]) for t in universe}
    # house rank first, then the names without a value in research score order (sorted is stable)
    order = sorted(universe, key=lambda t: calls[t][0] if t in calls else len(universe) + 1)
    comps = build_comps_table(security_master).merge(
        research[["ticker", "market_cap", "ret_3m"]], on="ticker", how="left")
    comps["vol_63d"] = comps["ticker"].map(risk["vol_63d"])
    # n/a for banks, brokers and insurers: their operating cash flow is funding
    banks = set(security_master.loc[security_master["industry"].astype(str).str.startswith(BALANCE_SHEET_INDUSTRIES), "ticker"])
    fcf = pd.to_numeric(comps["ticker"].map(
        lambda t: None if t in banks or quarterly.empty else fcf_ttm(quarterly[quarterly["ticker"] == t])))
    comps["fcf_yield"] = fcf / comps["market_cap"].where(comps["market_cap"] > 0)

    sm_rows = security_master.drop_duplicates("ticker").set_index("ticker")
    sentiment = _load_sentiment(as_of)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    log = read_calls(calls_path)
    blocks = {}
    rows = research.set_index("ticker", drop=False)
    for t in order:
        bank = bank_vals[t]
        # analyst and 52 week ranges need no model: keep them when neither valuation applies
        market = None if vals[t] or bank else football_field(
            t, close[t], **_market_ranges(sm_rows.loc[t].to_dict() if t in sm_rows.index else {}))
        blocks[t] = ticker_block(rows.loc[t], wide[t].dropna(), vals[t], risk.loc[t] if t in risk.index else None,
                                 commentary.get(t), bank, market)
        blocks[t]["not_rated"] = t in ADVISORY_FIRMS
        blocks[t]["house"] = house_block(close[t], vals[t], bank, calls.get(t), of=len(calls))
        blocks[t]["vs_sector"] = sector_context(comps, t)
        blocks[t]["dcf"]["fcf_yield"] = blocks[t]["vs_sector"]["fcf_yield"]
        # context for the valuation chart: never in a value, a rating, case_lines or calls.csv
        blocks[t]["peer_prices"] = [
            {"method": m["method"], "mid": num(m["mid"]), "gap": num(m["mid"] / close[t] - 1, 100, 1),
             "peers": [{"ticker": p["ticker"], "multiple": num(p["multiple"], nd=1), "price": num(p["price"])} for p in m["peers"]]}
            for m in peer_prices(comps, t, close[t])]
        blocks[t]["sentiment"] = sentiment_block(sentiment.get(t), sm_rows.loc[t].to_dict() if t in sm_rows.index else {})
        own = quarterly[quarterly["ticker"] == t] if len(quarterly) else quarterly
        blocks[t].update(quarterly_block(own, t in banks))
        # the end of Yahoo's own trailing 12 months (net margin, FCF yield): can be a quarter ahead of ours (NVDA)
        through = own["ttm_through"].dropna() if "ttm_through" in own else []
        blocks[t]["financials"]["through"] = str(through.iloc[0])[:10] if len(through) else None
        blocks[t]["what_if"] = what_if(close[t], vals[t], bank)
        blocks[t]["case"] = case_lines(blocks[t])
        blocks[t]["track"] = {"marks": rating_marks(log, t, wide[t]), "street_change": last_street_change(log, street_row(t, blocks[t], generated_at)),
                              "changed": what_changed(log, house_row(t, blocks[t], generated_at), wide[t])}

    # same shape and window as price_history, so the page can rebase stock, sector and market together
    bench = {"SPX"} | {b["vs_sector"]["etf"] for b in blocks.values()}
    benchmarks = {c: [{"date": d.strftime("%Y-%m-%d"), "price": num(p)} for d, p in wide[c].dropna().tail(126).items()]
                  for c in sorted(b for b in bench if b in wide)}

    corr_t = list(blocks)
    corr = wide[corr_t].pct_change().tail(63).corr()

    return {
        "generated_at": generated_at,
        "as_of": as_of,
        "macro": macro,
        "macro_chg": macro_chg,
        "macro_as_of": macro_as_of,
        "rates": {"dcf_rf": num(dcf_rf, 100), "dcf_rf_source": "UST 10Y" if macro["ust_10y"] is not None else "default",
                  "cash_rf": num(cash_rf, 100), "cash_rf_source": "UST 3M bill" if macro["tbill_3m"] is not None else "default",
                  "equity_premium": {**EQUITY_PREMIUM, "value": num(EQUITY_PREMIUM["value"], 100)}},
        # "SEC", or the Yahoo fallback when SEC refuses the request: the page header shows which one was used
        "fundamentals_source": ", ".join(sorted(fundamentals["source"].dropna().unique())) if "source" in fundamentals else None,
        "tickers": blocks,
        "industry": industry_block(_load_industry(as_of), as_of, order, sm_rows["industry"].to_dict()),
        "scorecard": scorecard_block(log, as_of, blocks, wide.get("SPX")),
        "benchmarks": benchmarks,
        "comps": {c["ticker"]: {
            "sector": c["sector"] if isinstance(c["sector"], str) else None,
            **{k: num(c[k], scale) for k, scale in VS_SECTOR.items()},
            "vol_63d": num(c["vol_63d"], 100, 1), "ret_3m": num(c["ret_3m"], 100, 1),
        } for _, c in comps.iterrows()},
        "pe_growth_fit": pe_growth_fit(comps),
        "sectors": sector_block(wide),
        "correlation_matrix": {"tickers": corr_t,
                               "values": [[num(corr.at[a, b]) for b in corr_t] for a in corr_t]},
        "catalysts": [
            {"date": pd.Timestamp(c["next_earnings_date"]).strftime("%Y-%m-%d"), "ticker": c["ticker"],
             "event": "Earnings" + (f" (EPS est ${num(c['calendar_earnings_average']):.2f})"
                                    if num(c.get("calendar_earnings_average")) is not None else ""),
             "type": "EARNINGS", "conviction": None}
            for c in build_catalyst_calendar(research, as_of_date, limit=len(research)) if c["ticker"] in blocks
        ],
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Export dashboard_data.json")
    p.add_argument("--as-of", default=date.today().isoformat(), type=lambda s: date.fromisoformat(s).isoformat())
    p.add_argument("--output", default="dashboard_data.json")
    p.add_argument("--skip-fetch", action="store_true", help="use existing data/normalized files")
    p.add_argument("--calls", default="calls.csv", help="call log, read for the last ratings and the scorecard")
    p.add_argument("--log-calls", action="store_true", help="append today's calls to the log (CI on main only)")
    args = p.parse_args()

    if not args.skip_fetch:
        fetch_data_v2(args.as_of)
    data = build_dashboard(args.as_of, args.calls)
    if not data["tickers"]:
        print("ERROR: no tickers exported", file=sys.stderr)
        return 1
    # allow_nan=False: a NaN that slipped past num() fails here, not in the browser
    Path(args.output).write_text(json.dumps(data, indent=1, allow_nan=False, ensure_ascii=False), encoding="utf-8")
    if args.log_calls:
        print(f"[OK] {args.calls}: {append_calls(args.calls, call_rows(data))} new rows")
        if not house_calls_complete(data):
            print("::warning::No house calls logged: too few names have a value, or the live 10Y rate is missing.")
    if stale := stale_close(data):
        print(f"::warning::Stock prices are stale: the newest close is {stale[0]}, the S&P 500 has {stale[1]}. Run the refresh again later.")
    if data["fundamentals_source"] != "SEC":  # ::warning:: shows on the GitHub Actions run page
        print(f"::warning::Fundamentals came from {data['fundamentals_source']}, not SEC. Check SEC_USER_AGENT (SEC needs a contact).")
    print(f"[OK] {args.output}: {len(data['tickers'])} tickers as of {args.as_of}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
