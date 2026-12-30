"""The first screen's numbers: the slider grid, the For and Against lines and the peer prices."""
import copy
import json

import numpy as np
import pandas as pd
import pytest

from export_dashboard_data import case_lines, stale_close, what_if
from trg_workbench.analytics.valuation import nopat_dcf, peer_prices
from trg_workbench.pipeline_v2 import value_bank, value_ticker
from trg_workbench.sources import market


def dcf_name(price=100.0, growth=0.083, rate=0.045, beta=1.2):
    sm = pd.DataFrame([{"ticker": "AAA", "shares_outstanding": 1e8, "beta": beta, "revenue_growth_next_year": growth}])
    sec = pd.DataFrame([{"ticker": "AAA", "ebit_ttm": 1e9, "da_ttm": 1e8, "capex_ttm": 2e8, "ebit_basis": "SEC operating income"}])
    return value_ticker("AAA", sm, sec, pd.DataFrame({"AAA": [price, price]}), risk_free_rate=rate)


def bank_name(price=300.0):
    sm = pd.DataFrame([{"ticker": "BNK", "industry": "Banks - Diversified", "book_value": 100.0,
                        "return_on_equity": 0.15, "beta": 1.0}])
    return value_bank("BNK", sm, pd.DataFrame({"BNK": [price, price]}), risk_free_rate=0.045)


# ─── what you must believe ───────────────────────────────────────────────────

def at(grid, name, *idx):
    """Cell of a flat, row by row table over the grid's axes (`path` has no WACC axis)."""
    sizes = [len(v) for v in grid["axes"].values()]
    shape = {"values": sizes, "needs": sizes[1:], "path": [sizes[0], *sizes[2:]]}[name]
    return np.array(grid[name], dtype=float).reshape(shape)[idx]


@pytest.mark.parametrize("price", [20.0, 100.0, 900.0])
def test_the_centre_of_the_grid_is_the_published_value_exactly(price):
    val = dcf_name(price)
    g = what_if(price, val, None)
    assert [len(v) for v in g["axes"].values()] == [7, 5, 3] and len(g["values"]) == 105
    assert at(g, "values", 3, 2, 1) == val["scenarios"]["Base Case"]["intrinsic_value_per_share"]
    assert (g["axes"]["growth"][3], g["axes"]["wacc"][2], g["axes"]["fade"][1]) == (8.3, round(val["inputs"]["wacc"] * 100, 1), 80)
    assert at(g, "path", 3, 1) == round(val["reverse_dcf"]["own_cagr"] * 100, 1)
    assert at(g, "needs", 2, 1) == round(val["reverse_dcf"]["implied_cagr"] * 100, 1)


def test_every_cell_is_the_one_dcf_function():
    val = dcf_name()
    g, i = what_if(100.0, val, None), val["inputs"]
    step = (g["axes"]["growth"][4] - g["axes"]["growth"][3]) / 100
    run = nopat_dcf(growth=i["base_growth"] + 2 * step, terminal_growth=0.025, wacc=i["wacc"] - 0.01, fade=0.85, **val["firm"])
    assert at(g, "values", 5, 1, 2) == pytest.approx(run["intrinsic_value_per_share"])
    assert at(g, "path", 5, 2) == round(run["growth_cagr"] * 100, 1)
    assert at(g, "values", 6, 2, 1) > at(g, "values", 0, 2, 1) and at(g, "values", 3, 0, 1) > at(g, "values", 3, 4, 1)


def test_the_growth_axis_reaches_what_the_price_needs_but_moves_10pp_a_stop_at_most():
    near, far = what_if(260.0, dcf_name(260.0), None), what_if(5000.0, dcf_name(5000.0), None)
    assert at(near, "values", 6, 2, 1) >= 260.0
    assert far["axes"]["growth"][4] - far["axes"]["growth"][3] == pytest.approx(10.0)


def test_a_bank_moves_return_on_equity_and_cost_of_equity():
    bank = bank_name()
    g = what_if(300.0, None, bank)
    assert list(g["axes"]) == ["roe", "coe"] and at(g, "values", 3, 2) == round(bank["value_per_share"], 2)
    need = at(g, "needs", 2) / 100  # the return on equity at which book value x justified P/B is the price
    assert 100.0 * (need - 0.025) / (bank["cost_of_equity"] - 0.025) == pytest.approx(300.0, abs=1.0)
    json.dumps(g, allow_nan=False)


def test_a_bank_cell_with_a_return_below_growth_is_na():
    bank = {**bank_name(), "roe": 0.05}
    assert what_if(300.0, None, bank)["values"][0] is None


def test_low_rates_leave_na_cells_and_do_not_stop_the_export():
    g = what_if(100.0, dcf_name(rate=0.01, beta=0.1), None)  # WACC 3.6%, so the lowest stop is under terminal growth
    assert g["axes"]["wacc"][0] < 2.5 and at(g, "values", 3, 2, 1) > 0
    assert np.isnan(at(g, "values", 3, 0, 1)) and np.isnan(at(g, "needs", 0, 1)) and None not in g["path"]


def test_no_grid_without_a_value():
    assert what_if(100.0, None, None) is None


# ─── For and Watch ───────────────────────────────────────────────────────────

BLOCK = {
    "price": 100.0,
    "reverse_dcf": {"implied_cagr": 14.8, "own_cagr": 10.5, "base_rate": {"real_cagr": 12.5, "threshold": 10.0, "profit_share": 22.4}},
    "residual_income": None, "what_if": None,
    "vs_sector": {"fwd_pe": 19.0, "fwd_pe_median": 25.0, "peers": 6},
    "sentiment": {"rev_90d": 2.9, "up_30d": 25, "down_30d": 3, "short": {"pct_float": 1.0, "change_pct": 9.0}},
    "quality": {"cfo_ni": 1.37},
    "football": [{"method": "52-Week Range", "low": 80.0, "mid": 110.0, "high": 140.0}],
}


def lines(**over):
    return case_lines({**copy.deepcopy(BLOCK), **over})


def has(rows, *words):
    return any(all(w in r for w in words) for r in rows)


def test_each_line_carries_its_number():
    got = lines()
    assert has(got["for"], "2.9%", "25 up, 3 down") and has(got["for"], "1.37×") and has(got["for"], "24%", "19.0×", "25.0×")
    assert has(got["watch"], "14.8%", "10.5%") and has(got["watch"], "22.4% had profit growing more than 10%", "12.5% after inflation") and has(got["watch"], "29%", "$140")
    assert len(got["for"]) == 3 and len(got["watch"]) == 3
    assert all(any(c.isdigit() for c in r) for r in got["for"] + got["watch"])


def test_the_other_side_of_each_rule():
    got = lines(reverse_dcf={"implied_cagr": 11.6, "own_cagr": 23.0, "base_rate": {"real_cagr": 9.5, "threshold": 0.0, "profit_share": 64.1}},
                vs_sector={"fwd_pe": 32.5, "fwd_pe_median": 13.8, "peers": 1}, quality={"cfo_ni": 0.6}, football=[],
                sentiment={"rev_90d": -6.9, "up_30d": None, "down_30d": 1, "short": {"pct_float": 9.6, "change_pct": None}})
    assert len(got["for"]) == 1 and has(got["for"], "11.6%", "23.0%")
    assert has(got["watch"], "cut", "6.9%") and has(got["watch"], "136%", "only sector peer") and has(got["watch"], "0.60×") and has(got["watch"], "9.6%")
    assert not has(got["watch"], "None") and not has(got["watch"], "10 year periods")  # most of them grew that fast


def test_only_a_growth_rate_few_companies_kept_is_called_rare():
    assert not has(lines()["watch"], "rare")  # 22.4% of the periods did it
    got = lines(reverse_dcf={"implied_cagr": 35.0, "own_cagr": 9.0, "base_rate": {"real_cagr": 32.4, "threshold": 30.0, "profit_share": 2.2}})
    assert has(got["watch"], "rare", "2.2%", "30%")


def test_a_bank_compares_return_on_equity():
    bank = bank_name(300.0)
    got = lines(reverse_dcf={"implied_cagr": None, "own_cagr": None, "base_rate": None},
                residual_income={"roe": 15.0}, what_if=what_if(300.0, None, bank))
    assert has(got["watch"], "return on equity", "15.0%")


def test_lines_disappear_with_their_data():
    empty = case_lines({"price": 100.0, "reverse_dcf": {"implied_cagr": None, "own_cagr": None, "base_rate": None},
                        "residual_income": None, "what_if": None, "vs_sector": {"fwd_pe": None, "fwd_pe_median": None, "peers": 0},
                        "sentiment": {"rev_90d": None, "up_30d": None, "down_30d": None, "short": {"pct_float": None, "change_pct": None}},
                        "quality": {"cfo_ni": None}, "football": []})
    assert empty == {"for": [], "watch": []}


def test_small_moves_say_nothing():
    got = lines(reverse_dcf={"implied_cagr": 10.9, "own_cagr": 10.5, "base_rate": None}, vs_sector={"fwd_pe": 24.0, "fwd_pe_median": 25.0, "peers": 6},
                quality={"cfo_ni": 1.0}, football=[{"method": "52-Week Range", "low": 80.0, "mid": 95.0, "high": 110.0}],
                sentiment={"rev_90d": 0.4, "up_30d": 5, "down_30d": 4, "short": {"pct_float": 1.0, "change_pct": 60.0}})
    assert got == {"for": [], "watch": []}


def test_no_advice_and_no_dashes():
    text = " ".join(sum((r for c in (lines(), lines(quality={"cfo_ni": 0.5})) for r in c.values()), [])).lower()
    assert not any(w in text for w in ("buy", "sell ", "should", "recommend", "\u2013", "\u2014"))


@pytest.mark.parametrize("change, up, down, side", [
    (2.8, 0, 2, None), (-4.0, 5, 1, None),         # the last 30 days point the other way: neither For nor Watch
    (2.8, 2, 0, "for"), (-4.0, 1, 5, "watch"),
    (2.8, 2, 2, "for"), (2.8, None, 2, "for"),     # no conflict to see
])
def test_estimate_changes_that_have_turned_around_are_not_listed(change, up, down, side):
    got = lines(sentiment={"rev_90d": change, "up_30d": up, "down_30d": down, "short": {"pct_float": None, "change_pct": None}})
    assert [k for k in ("for", "watch") if has(got[k], "EPS estimate")] == ([side] if side else [])


def peer_comps():
    nan = float("nan")
    rows = [("OWN", "Tech", 10.0, 14.0, -1.0), ("AAA", "Tech", 20.0, 17.0, 3.0), ("BBB", "Tech", 30.0, nan, nan),
            ("LOW", "Tech", nan, -5.0, 0.0), ("BNK", "Fin", 9.0, nan, nan), ("BK2", "Fin", 12.0, nan, nan), ("ONE", "Alone", 15.0, 9.0, 1.0)]
    return pd.DataFrame(rows, columns=["ticker", "sector", "fwd_pe", "ev_ebitda", "net_debt_ebitda"])


def test_peer_prices_use_the_stocks_own_earnings_and_debt():
    pe, ev = peer_prices(peer_comps(), "OWN", 100.0)
    assert pe["method"] == "Peer P/E" and [(p["ticker"], p["price"]) for p in pe["peers"]] == [("AAA", 200.0), ("BBB", 300.0)]
    assert pe["mid"] == 250.0
    # 100 x (17 + 1) / (14 + 1): net cash stays with the shareholders, the peer's own debt plays no part.
    # LOW would give a price below zero and BBB has no multiple: both are left out
    assert [(p["ticker"], p["multiple"]) for p in ev["peers"]] == [("AAA", 17.0)]
    assert ev["peers"][0]["price"] == ev["mid"] == pytest.approx(120.0)


def test_peer_prices_leave_out_a_method_instead_of_inventing_one():
    comps = peer_comps()
    assert [m["method"] for m in peer_prices(comps, "BNK", 50.0)] == ["Peer P/E"]  # no EV multiple for a bank
    assert peer_prices(comps, "ONE", 50.0) == []   # no sector peer
    assert peer_prices(comps, "GONE", 50.0) == []  # not in the comps
    assert [m["method"] for m in peer_prices(comps, "BBB", 50.0)] == ["Peer P/E"]  # its own EV multiple is missing


# ─── stale prices ────────────────────────────────────────────────────────────

def test_stale_close_compares_the_newest_stock_with_the_market():
    def data(stock, market):
        return {"tickers": {"AAA": {"price_history": [{"date": "2026-12-24"}]}, "BBB": {"price_history": [{"date": stock}]}},
                "benchmarks": {"SPX": [{"date": "2026-12-24"}, {"date": market}]} if market else {}}
    assert stale_close(data("2026-12-28", "2026-12-29")) == ("2026-12-28", "2026-12-29")
    assert stale_close(data("2026-12-29", "2026-12-29")) is None  # one stock without a close is not a stale run
    assert stale_close(data("2026-12-29", None)) is None


@pytest.mark.parametrize("late,calls", [(True, 2), (False, 1)])
def test_price_fetch_tries_once_more_when_yahoo_leaves_out_the_stocks(tmp_path, monkeypatch, late, calls):
    days = pd.DatetimeIndex(["2026-12-28", "2026-12-29"], name="Date")
    def answer(aapl):
        return pd.concat({k: pd.DataFrame({"AAPL": aapl, market.SP500_TOTAL_RETURN: [9.0, 9.1]}, index=days) for k in ("Close", "Volume")}, axis=1)
    asked, waits = [], []
    def download(**kw):
        asked.append(kw)
        return answer([1.0, np.nan] if late and len(asked) == 1 else [1.0, 2.0])
    monkeypatch.setattr(market.yf, "download", download)
    monkeypatch.setattr(market.time, "sleep", waits.append)
    got = market.MarketDataClient(cache_dir=tmp_path).fetch_price_history(pd.Timestamp("2026-12-30").date())
    assert len(asked) == calls and len(waits) == calls - 1
    assert got.loc[got["ticker"] == "AAPL", "close"].tolist() == [1.0, 2.0]
