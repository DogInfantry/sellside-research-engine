"""
valuation.py: Valuation framework: DCF, comps, football field.
Produces: DCF intrinsic value, sensitivity matrix, peer comps table,
football field data, bull/base/bear scenario valuations.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import brentq


TAX_RATE = 0.21
COST_OF_DEBT = 0.06
# Published once a month as "Implied ERP" (trailing 12 month, adjusted payout), on top of the 10Y Treasury. Update value
# and date together, and raise MODEL_VERSION in calls.py
EQUITY_PREMIUM = {"value": 0.0462, "date": "2026-12-01", "source": "Damodaran",
                  "url": "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/home.htm"}
FORECAST_YEARS = 10
BASE_TERMINAL_GROWTH = 0.025
BASE_FADE = 0.80  # share of the gap between this year's growth and terminal growth that is left a year later
GROWTH_CAP = 0.50  # highest year 1 growth: consensus above it says little about the next 10 years
REINVESTMENT_CAP = 0.90
MIN_RONIC = 0.10  # return on new capital after year 10, or WACC when that is higher

# Mauboussin, Callahan and Majd, The Base Rate Book (Credit Suisse, 2016), earnings growth chapter, exhibit 4, 1950 to
# 2015: share of 940 ten year periods, starting with sales above $50bn, in which net income grew faster than this a year
# after inflation. Net income, not the book's sales table: the reverse DCF asks for profit growth, and profit is far more
# spread out than sales (22.4% against 3.9% above 10% a year)
BASE_RATES_10Y = {0.40: 0.003, 0.30: 0.022, 0.20: 0.083, 0.10: 0.224, 0.0: 0.641}
BASE_RATE_MIN_SALES = 70e9  # the book's $50bn is in 2015 dollars, about $70bn today (CPI up about 40%)
INFLATION = 0.02  # the Fed's target, to turn our nominal growth into the book's real growth


# ─── WACC estimation ──────────────────────────────────────────────────────────

def capm_cost_of_equity(beta: float, risk_free_rate: float = 0.053) -> float:
    """CAPM: Re = Rf + beta x ERP."""
    return risk_free_rate + beta * EQUITY_PREMIUM["value"]


def estimate_wacc(debt_weight: float, beta: float = 1.0, risk_free_rate: float = 0.053) -> float:
    """
    CAPM-based WACC.
    WACC = (E/V) * Re + (D/V) * Rd * (1 - Tc), with debt_weight = D/V
    """
    wacc = (1 - debt_weight) * capm_cost_of_equity(beta, risk_free_rate) + debt_weight * COST_OF_DEBT * (1 - TAX_RATE)
    return round(wacc, 3)  # 0.1pp: the precision it is shown at, so grid labels and the base case agree


# ─── DCF engine ──────────────────────────────────────────────────────────────

def nopat_dcf(
    nopat: float,
    reinvestment: float,
    growth: float,
    terminal_growth: float,
    wacc: float,
    fade: float = BASE_FADE,
    net_debt: float = 0.0,
    shares_outstanding: float = 1.0,
) -> Dict:
    """
    10 year operating profit DCF, value per share.

    Growth starts at `growth` and closes in on `terminal_growth`, keeping `fade` of the gap each year. Free cash flow
    is NOPAT x (1 - reinvestment rate). That rate moves in equal steps from today's `reinvestment` in year 1 to
    terminal growth / RONIC in year 10, so a capex boom weighs on the first years and not on the terminal value
    (value driver formula). Cash arrives mid-year, the perpetuity's too.
    """
    if wacc <= terminal_growth:
        raise ValueError("wacc must be greater than terminal_growth")
    if nopat <= 0 or shares_outstanding <= 0:
        raise ValueError("nopat and shares_outstanding must be positive")
    years = np.arange(1, FORECAST_YEARS + 1)
    growth_rates = terminal_growth + (growth - terminal_growth) * fade ** (years - 1.0)
    profits = nopat * np.cumprod(1 + growth_rates)
    terminal_reinvestment = terminal_growth / max(wacc, MIN_RONIC)
    fcff = profits * (1 - np.linspace(reinvestment, terminal_reinvestment, FORECAST_YEARS))
    discount = (1 + wacc) ** (years - 0.5)
    terminal_value = profits[-1] * (1 + terminal_growth) * (1 - terminal_reinvestment) / (wacc - terminal_growth)
    pv_terminal = terminal_value / discount[-1]
    enterprise_value = float((fcff / discount).sum() + pv_terminal)
    equity_value = enterprise_value - net_debt
    return {
        "growth_rates": growth_rates.tolist(),
        "growth_cagr": float((profits[-1] / nopat) ** (1 / FORECAST_YEARS) - 1),
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "intrinsic_value_per_share": round(equity_value / shares_outstanding, 2),
        "wacc_used": wacc,
        "tgr_used": terminal_growth,
        "fade_used": fade,
        "terminal_pct_of_ev": round(float(pv_terminal) / enterprise_value, 3),
    }


def dcf_sensitivity(growth: float, wacc_range: List[float], tgr_range: List[float], **firm: float) -> pd.DataFrame:
    """Value per share: rows = WACC, columns = terminal growth. `firm` is nopat, reinvestment, net_debt and
    shares_outstanding, as in nopat_dcf."""
    df = pd.DataFrame({
        f"TGR {tgr:.1%}": {
            f"{wacc:.1%}": nopat_dcf(growth=growth, terminal_growth=tgr, wacc=wacc, **firm)["intrinsic_value_per_share"]
            if wacc > tgr else float("nan") for wacc in wacc_range}
        for tgr in tgr_range})
    df.index.name = "WACC"
    return df


def reverse_dcf(current_price: float, wacc: float, terminal_growth: float, **firm: float) -> Dict:
    """
    The same model run backwards: the year 1 growth, fading as in the base case, at which value equals the price.
    `implied_cagr` is the 10 year growth of profit that this path adds up to, to compare with our own path.
    """
    if current_price <= 0:
        raise ValueError("current_price must be positive")
    target = current_price * firm["shares_outstanding"]

    def solve(discount_rate: float) -> Dict:
        run = lambda g: nopat_dcf(growth=g, terminal_growth=terminal_growth, wacc=discount_rate, **firm)
        gap = lambda g: run(g)["equity_value"] - target
        if gap(-0.90) > 0 or gap(5.0) < 0:
            raise ValueError("no growth rate between -90% and 500% explains this price")
        g = float(brentq(gap, -0.90, 5.0))
        return {"wacc": round(discount_rate, 4), "implied_growth_rate": round(g, 4),
                "implied_cagr": round(run(g)["growth_cagr"], 4)}

    def shifted(discount_rate: float) -> Dict:
        try:
            return solve(discount_rate)
        except ValueError:
            return {"wacc": round(discount_rate, 4), "implied_growth_rate": float("nan"), "implied_cagr": float("nan")}

    base = solve(wacc)
    return {
        **base,
        "implied_ev": round(target + firm["net_debt"], 0),
        "current_price": current_price,
        "terminal_growth": terminal_growth,
        "projection_years": FORECAST_YEARS,
        "sensitivity": {"wacc_down_100bps": shifted(wacc - 0.01), "base": base, "wacc_up_100bps": shifted(wacc + 0.01)},
    }


def base_rate(nominal_cagr: float, sales: Optional[float]) -> Optional[Dict]:
    """How often the largest companies grew net income at least this fast for 10 years. None for smaller companies (the book has
    other tables for them) and when growth is below inflation."""
    if sales is None or pd.isna(sales) or sales < BASE_RATE_MIN_SALES:
        return None
    real = (1 + nominal_cagr) / (1 + INFLATION) - 1
    threshold = next((t for t in BASE_RATES_10Y if real > t), None)
    above = min((t for t in BASE_RATES_10Y if t >= real), default=None)  # the steps are 10 points wide: 9% is near 10%
    return None if threshold is None else {"real_cagr": real, "threshold": threshold, "share": BASE_RATES_10Y[threshold],
                                           "next_threshold": above, "next_share": BASE_RATES_10Y.get(above)}


# ─── comps / peer table ───────────────────────────────────────────────────────

# balance sheet businesses: debt and cash are operating items, so no DCF and no EV multiples
BALANCE_SHEET_INDUSTRIES = ("Banks", "Capital Markets", "Insurance")
# they earn fees from people, not a return on book equity, so residual income does not fit either: not rated
ADVISORY_FIRMS = ("LAZ", "PJT")


def build_comps_table(security_master: pd.DataFrame) -> pd.DataFrame:
    """
    Peer comps for the US stock universe from the yfinance security master (TTM, same basis for every name).
    Columns: ticker, sector, fwd_pe, ev_ebitda, ev_sales, peg, growth, margin, roe, net_debt_ebitda.
    Missing inputs stay NaN (shown as n/a); the page compares each metric with the sector peer median.
    """
    cols = ["ticker", "sector", "industry", "forward_pe", "enterprise_value", "ebitda", "total_revenue",
            "eps_growth_next_year", "revenue_growth_next_year", "profit_margins", "return_on_equity",
            "total_debt", "total_cash"]
    df = security_master[security_master["instrument_group"] == "us_equity"].reindex(columns=cols)
    col = lambda c: pd.to_numeric(df[c], errors="coerce")
    bank = df["industry"].astype(str).str.startswith(BALANCE_SHEET_INDUSTRIES)
    # loss makers have no P/E and cash rich names a negative EV: n/a, not a deep discount
    fwd = col("forward_pe").where(lambda s: np.isfinite(s) & (s > 0))
    ev = col("enterprise_value").mask(bank).where(lambda s: s > 0)
    ebitda = col("ebitda").where(col("ebitda") > 0)
    eps_growth = col("eps_growth_next_year")
    return pd.DataFrame({
        "ticker": df["ticker"],
        "sector": df["sector"],
        "fwd_pe": fwd,
        "ev_ebitda": ev / ebitda,
        "ev_sales": ev / col("total_revenue"),
        "peg": fwd / (eps_growth * 100).where(eps_growth > 0),
        "growth": col("revenue_growth_next_year"),
        "margin": col("profit_margins"),
        "roe": col("return_on_equity"),
        "net_debt_ebitda": (col("total_debt") - col("total_cash")).mask(bank) / ebitda,
    }).reset_index(drop=True)


def peer_prices(comps: pd.DataFrame, ticker: str, price: float) -> List[Dict]:
    """
    What the stock would cost at each sector peer's forward P/E and EV/EBITDA, one price per peer.
    Context only: it never feeds a value, a rating or the football field.
    P/E: price x peer / own. EV/EBITDA: price x (peer - nd) / (own - nd), nd = own net debt / EBITDA, so the
    stock keeps its own debt. A peer without the multiple is left out, and a method without peers returns no row.
    """
    me = comps[comps["ticker"] == ticker]
    if me.empty:
        return []
    me = me.iloc[0]
    peers = comps[(comps["sector"] == me["sector"]) & (comps["ticker"] != ticker)]
    out = []
    for method, key, nd in (("Peer P/E", "fwd_pe", 0.0), ("Peer EV/EBITDA", "ev_ebitda", me["net_debt_ebitda"])):
        equity = me[key] - nd  # the equity's own multiple, NaN when an input is missing
        if not equity > 0:
            continue
        implied = (price * (peers[key] - nd) / equity).where(lambda s: s > 0).dropna().sort_values()
        if len(implied):
            out.append({"method": method, "mid": float(implied.median()),
                        "peers": [{"ticker": peers.at[i, "ticker"], "multiple": float(peers.at[i, key]), "price": float(v)}
                                  for i, v in implied.items()]})
    return out


def football_field(
    ticker: str,
    current_price: float,
    dcf_base: Optional[float] = None,
    dcf_bull: Optional[float] = None,
    dcf_bear: Optional[float] = None,
    peer_median_pe_implied: Optional[float] = None,
    peer_low_pe_implied: Optional[float] = None,
    peer_high_pe_implied: Optional[float] = None,
    analyst_consensus_low: Optional[float] = None,
    analyst_consensus_mean: Optional[float] = None,
    analyst_consensus_high: Optional[float] = None,
    fifty_two_week_low: Optional[float] = None,
    fifty_two_week_high: Optional[float] = None,
    residual_income: Optional[Tuple[float, float, float]] = None,
) -> Dict:
    """
    Assemble football field data for visualization.
    Returns a dict of {methodology: (low, mid, high)} suitable for charting. Only real ranges: a method
    whose inputs are missing (None or NaN) is left out, never padded.
    """
    ok = lambda *xs: all(x is not None and not pd.isna(x) for x in xs)
    methods: Dict[str, Tuple[float, float, float]] = {}

    if ok(dcf_bear, dcf_base, dcf_bull):
        methods["DCF Scenarios (Bear/Base/Bull)"] = (dcf_bear, dcf_base, dcf_bull)
    if residual_income and ok(*residual_income):
        methods["Residual Income"] = tuple(residual_income)

    if ok(peer_low_pe_implied, peer_high_pe_implied):
        mid = peer_median_pe_implied or (peer_low_pe_implied + peer_high_pe_implied) / 2
        methods["Trading Comps (P/E)"] = (peer_low_pe_implied, mid, peer_high_pe_implied)

    if ok(analyst_consensus_low, analyst_consensus_high):
        mid = analyst_consensus_mean if ok(analyst_consensus_mean) else (analyst_consensus_low + analyst_consensus_high) / 2
        methods["Analyst Consensus Target"] = (analyst_consensus_low, mid, analyst_consensus_high)

    if ok(fifty_two_week_low, fifty_two_week_high):
        mid52 = (fifty_two_week_low + fifty_two_week_high) / 2
        methods["52-Week Range"] = (fifty_two_week_low, mid52, fifty_two_week_high)

    return {
        "ticker": ticker,
        "current_price": current_price,
        "methods": methods,
    }


# ─── scenario analysis ────────────────────────────────────────────────────────

def scenario_analysis(base_growth: float, wacc: float, **firm: float) -> Dict[str, Dict]:
    """
    Three-scenario DCF: bear, base, bull.
    Bull: year 1 growth 30% better, terminal growth 3.5%, WACC -0.5pp, growth above terminal lasts longer (fade 0.85)
    Base: as given, terminal growth 2.5%, fade 0.80
    Bear: year 1 growth 30% worse, terminal growth 1%, WACC +1pp, growth above terminal dies sooner (fade 0.70)
    """
    shift = 0.30 * abs(base_growth)  # a move, not a multiple: 1.3 x a decline would make the bull case the worse one

    def fade(growth: float, tgr: float, good: bool) -> float:
        # below terminal growth a slow fade hurts, so the two swap
        return 0.85 if good == (growth > tgr) else 0.70

    bear, bull = base_growth - shift, base_growth + shift
    return {
        "Bear Case": nopat_dcf(growth=bear, terminal_growth=0.010, wacc=min(wacc + 0.01, 0.15),
                               fade=fade(bear, 0.010, good=False), **firm),
        "Base Case": nopat_dcf(growth=base_growth, terminal_growth=BASE_TERMINAL_GROWTH, wacc=wacc, **firm),
        "Bull Case": nopat_dcf(growth=bull, terminal_growth=0.035, wacc=max(wacc - 0.005, 0.06),
                               fade=fade(bull, 0.035, good=True), **firm),
    }


def residual_income_value(book_value_ps: float, roe: float, cost_of_equity: float, growth: float = 0.025) -> Optional[Dict]:
    """
    Single stage residual income (CFA L2): V0 = B0 x (ROE - g) / (r - g), so the multiple is the justified P/B.
    None when book value or ROE is missing, ROE is not above g, or r is within 0.5pp of g (value explodes).
    """
    if any(x is None or pd.isna(x) for x in (book_value_ps, roe)) or book_value_ps <= 0 or roe <= growth:
        return None
    if cost_of_equity - growth < 0.005:
        return None
    justified_pb = (roe - growth) / (cost_of_equity - growth)
    return {"justified_pb": justified_pb, "value_per_share": book_value_ps * justified_pb}


def derive_dcf_inputs(ticker_meta: Dict, sec_data: Dict, risk_free_rate: float = 0.053,
                      operating: Optional[Dict] = None) -> Dict:
    """
    Derive DCF inputs from available data.
    `operating` is TTM ebit, da, capex (positive), through and basis. Without it nopat stays None: no proxy.
    EBIT is after stock compensation and before interest, so neither needs an adjustment.
    Without total debt or market value the debt weight and the WACC stay None too; the cost of equity needs neither.
    """
    def pick(d: Dict, *keys, default=None):
        # security master is snake_case; camelCase kept for raw yfinance info. Skips None/NaN.
        return next((d[k] for k in keys if d.get(k) is not None and not pd.isna(d[k])), default)

    # consensus +1y revenue growth first: trailing growth carries one offs (M&A, commodity swings) into the forecast
    consensus_growth = pick(ticker_meta, "revenue_growth_next_year")
    revenue_growth = consensus_growth or pick(sec_data, "revenue_growth") or pick(ticker_meta, "revenue_growth", "revenueGrowth", default=0.05)
    # security master shares first: it holds all share classes (GOOGL, META); SEC dei counts one class
    shares = pick(ticker_meta, "shares_outstanding", "sharesOutstanding") or pick(sec_data, "shares_outstanding", default=1)
    market_cap = pick(ticker_meta, "market_cap", "marketCap", default=0)
    total_debt = pick(ticker_meta, "total_debt", "totalDebt")  # None is unknown, not debt free
    total_cash = pick(ticker_meta, "total_cash", "totalCash", default=0)
    # ponytail: Blume adjusted beta (Bloomberg ADJ BETA), shrinks raw beta toward 1; industry betas are the upgrade
    beta_val = 0.67 * (pick(ticker_meta, "beta", default=1.0) or 1.0) + 0.33

    op = operating or {}
    nopat = op["ebit"] * (1 - TAX_RATE) if op else None
    # net investment as a share of NOPAT; acquisitions and working capital are left out
    reinvestment = min(max((op["capex"] - op["da"]) / nopat, 0.0), REINVESTMENT_CAP) if op and nopat > 0 else None
    net_debt = (total_debt or 0) - (total_cash or 0)
    # ponytail: bank debt/cash is operating balance sheet (JEF cash > 6x mcap), so no bridge for financials; also zeroes BLK/LAZ small corporate net debt
    if ticker_meta.get("sector") == "Financial Services":
        net_debt = 0
    debt_weight = total_debt / (total_debt + market_cap) if total_debt is not None and market_cap > 0 else None

    return {
        "nopat": nopat,
        "reinvestment": reinvestment,
        "ebit": op.get("ebit"), "da": op.get("da"), "capex": op.get("capex"),
        "ebit_basis": op.get("basis"), "ebit_through": op.get("through"),
        "base_growth": min(max(float(revenue_growth or 0.05), -0.20), GROWTH_CAP),
        "consensus_growth": consensus_growth,
        "debt_weight": debt_weight,
        "wacc": None if debt_weight is None else estimate_wacc(debt_weight, beta_val, risk_free_rate),
        "net_debt": net_debt,
        "shares_outstanding": max(float(shares or 1), 1),
        "market_cap": market_cap,
        "risk_free_rate": risk_free_rate,
        "equity_premium": EQUITY_PREMIUM,
        "cost_of_equity": capm_cost_of_equity(beta_val, risk_free_rate),
    }
