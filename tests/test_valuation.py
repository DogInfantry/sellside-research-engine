import pandas as pd
import pytest

from trg_workbench.analytics.valuation import (EQUITY_PREMIUM, base_rate, build_comps_table, capm_cost_of_equity, derive_dcf_inputs,
                                               estimate_wacc, football_field, nopat_dcf, residual_income_value, reverse_dcf,
                                               scenario_analysis)


# a firm whose reinvestment already sits at growth / RONIC = 2.5% / 10%, so the forecast is one perpetuity
STEADY = {"nopat": 100.0, "reinvestment": 0.25, "net_debt": 0.0, "shares_outstanding": 1.0}


def test_nopat_dcf_matches_hand_computed_values():
    # growth 2.5% for ever: 102.5 x 75% / (10% - 2.5%) = 1025, times 1.1^0.5 for mid-year cash = 1075.03
    flat = nopat_dcf(**STEADY, growth=0.025, terminal_growth=0.025, wacc=0.10, fade=0.8)
    assert flat["intrinsic_value_per_share"] == pytest.approx(1075.03, abs=0.01)
    # fade 0 keeps only the first year at 10%: 110 x 75% / 7.5% = 1100, times 1.1^0.5 = 1153.69
    one_year = nopat_dcf(**STEADY, growth=0.10, terminal_growth=0.025, wacc=0.10, fade=0.0)
    assert one_year["intrinsic_value_per_share"] == pytest.approx(1153.69, abs=0.01)
    # today's reinvestment of 70% falls 5pp a year to 25% in year 10: each year loses that gap, nothing else moves
    heavy = nopat_dcf(**{**STEADY, "reinvestment": 0.70}, growth=0.025, terminal_growth=0.025, wacc=0.10, fade=0.8)
    lost = sum(100 * 1.025 ** t * (0.45 - 0.05 * (t - 1)) / 1.1 ** (t - 0.5) for t in range(1, 11))
    assert heavy["intrinsic_value_per_share"] == pytest.approx(1075.03 - lost, abs=0.02)
    bridged = nopat_dcf(**{**STEADY, "net_debt": 75.03, "shares_outstanding": 10.0}, growth=0.025, terminal_growth=0.025,
                        wacc=0.10, fade=0.8)
    assert bridged["intrinsic_value_per_share"] == pytest.approx(100.0, abs=0.01)


def test_nopat_dcf_growth_path_and_guards():
    r = nopat_dcf(**STEADY, growth=0.105, terminal_growth=0.025, wacc=0.09, fade=0.5)
    path = [0.105, 0.065, 0.045]
    assert [round(g, 4) for g in r["growth_rates"][:3]] == path and len(r["growth_rates"]) == 10
    total = 1.0
    for g in r["growth_rates"]:
        total *= 1 + g
    assert r["growth_cagr"] == pytest.approx(total ** 0.1 - 1)
    assert {"wacc_used", "tgr_used", "fade_used", "terminal_pct_of_ev"} <= set(r)
    with pytest.raises(ValueError):
        nopat_dcf(**STEADY, growth=0.05, terminal_growth=0.03, wacc=0.03, fade=0.8)


@pytest.mark.parametrize("growth", [-0.15, 0.01, 0.08, 0.45])
def test_reverse_dcf_inverts_the_forward_model(growth):
    firm = {"nopat": 100.0, "reinvestment": 0.6, "net_debt": 50.0, "shares_outstanding": 10.0}
    fwd = nopat_dcf(**firm, growth=growth, terminal_growth=0.025, wacc=0.10, fade=0.8)
    rev = reverse_dcf(current_price=fwd["equity_value"] / 10, **firm, wacc=0.10, terminal_growth=0.025)
    assert rev["implied_growth_rate"] == pytest.approx(growth, abs=1e-4)
    assert rev["implied_cagr"] == pytest.approx(fwd["growth_cagr"], abs=1e-4)
    assert rev["sensitivity"]["wacc_down_100bps"]["implied_cagr"] < rev["implied_cagr"] < rev["sensitivity"]["wacc_up_100bps"]["implied_cagr"]


def test_reverse_dcf_rejects_invalid_inputs():
    for bad in ({"wacc": 0.03, "terminal_growth": 0.03}, {"current_price": 0.0}, {"nopat": -1.0}, {"net_debt": -1000.0}):
        with pytest.raises(ValueError):
            reverse_dcf(**{"current_price": 100.0, **STEADY, "wacc": 0.10, "terminal_growth": 0.025, **bad})


@pytest.mark.parametrize("growth", [-0.20, -0.05, 0.01, 0.02, 0.03, 0.10, 0.50])
@pytest.mark.parametrize("reinvestment", [0.0, 0.4, 0.9])
@pytest.mark.parametrize("wacc", [0.075, 0.09, 0.11, 0.14])
def test_scenarios_are_ordered_bear_base_bull(growth, reinvestment, wacc):
    s = scenario_analysis(base_growth=growth, wacc=wacc, **{**STEADY, "reinvestment": reinvestment})
    bear, base, bull = (s[k]["intrinsic_value_per_share"] for k in ("Bear Case", "Base Case", "Bull Case"))
    assert bear < base < bull


def test_base_rate_uses_real_growth_and_only_the_largest_companies():
    # 13% nominal is about 10.8% real: above the 10% a year that net income passed in 22.4% of 10 year periods
    hit = base_rate(0.13, sales=200e9)
    assert (hit["threshold"], hit["share"]) == (0.10, 0.224) and hit["real_cagr"] == pytest.approx(1.13 / 1.02 - 1)
    assert base_rate(0.115, sales=200e9)["threshold"] == 0.0  # 9.3% real, not above 10%
    # the book counts in 10 point steps, so the next line up comes along: 9.3% is close to it
    near = base_rate(0.115, sales=200e9)
    assert (near["share"], near["next_threshold"], near["next_share"]) == (0.641, 0.10, 0.224)
    assert base_rate(0.50, sales=200e9)["next_share"] is None  # above the last line
    assert base_rate(0.24, sales=200e9)["share"] == 0.083
    assert base_rate(0.13, sales=52e9) is None  # $50bn in 2015 dollars is about $70bn today
    assert base_rate(0.13, sales=None) is None and base_rate(0.0, sales=200e9) is None


def test_derive_dcf_inputs_reads_snake_case_security_master():
    sm_row = {"market_cap": 500.0, "total_debt": 80.0, "total_cash": 30.0, "beta": 1.4,
              "net_income_to_common": 50.0, "revenue_growth": 0.1, "shares_outstanding": 10.0}
    operating = {"ebit": 100.0, "da": 20.0, "capex": 60.0, "through": "2026-09-30", "basis": "SEC operating income"}
    inputs = derive_dcf_inputs(sm_row, {"revenue_growth": float("nan")}, operating=operating)  # NaN as read from CSV

    assert inputs["net_debt"] == 50.0
    assert inputs["market_cap"] == 500.0
    assert inputs["wacc"] == estimate_wacc(80 / 580, beta=0.67 * 1.4 + 0.33)  # Blume adjusted, own debt weight
    assert inputs["nopat"] == pytest.approx(79.0)  # 21% tax
    assert inputs["reinvestment"] == pytest.approx(40 / 79)
    assert (inputs["ebit_basis"], inputs["ebit_through"]) == ("SEC operating income", "2026-09-30")
    # D&A above capex is no negative reinvestment, and capex far above profit stops at 90%
    assert derive_dcf_inputs(sm_row, {}, operating={**operating, "capex": 5.0})["reinvestment"] == 0
    assert derive_dcf_inputs(sm_row, {}, operating={**operating, "capex": 500.0})["reinvestment"] == 0.9
    assert derive_dcf_inputs(sm_row, {})["nopat"] is None  # no EBIT: n/a, never a proxy
    assert inputs["shares_outstanding"] == 10.0
    assert derive_dcf_inputs({**sm_row, "sector": "Financial Services"}, {})["net_debt"] == 0


def test_derive_dcf_inputs_prefers_consensus_growth_and_all_class_shares():
    # CVX style one off: trailing +53.5% (deal + oil) vs consensus -6.8%; GOOGL style SEC shares count one class
    sm_row = {"net_income_to_common": 50.0, "revenue_growth": 0.535, "revenue_growth_next_year": -0.068,
              "shares_outstanding": 12.1}
    inputs = derive_dcf_inputs(sm_row, {"revenue_growth": 0.535, "shares_outstanding": 5.87})

    assert inputs["base_growth"] == pytest.approx(-0.068)
    assert inputs["consensus_growth"] == pytest.approx(-0.068)
    assert inputs["shares_outstanding"] == 12.1


def test_build_comps_table_multiples_and_balance_sheet_names():
    eq = {"instrument_group": "us_equity", "sector": "Technology"}
    sm = pd.DataFrame([
        {**eq, "ticker": "AAA", "industry": "Semiconductors", "forward_pe": 20.0, "enterprise_value": 1000.0,
         "ebitda": 100.0, "total_revenue": 400.0, "eps_growth_next_year": 0.25, "revenue_growth_next_year": 0.2,
         "profit_margins": 0.3, "return_on_equity": 0.4, "total_debt": 300.0, "total_cash": 100.0},
        {**eq, "ticker": "BNK", "sector": "Financial Services", "industry": "Banks - Diversified", "forward_pe": 12.0,
         "enterprise_value": 50.0, "ebitda": None, "total_revenue": 100.0, "eps_growth_next_year": -0.1,
         "total_debt": 900.0, "total_cash": 10.0},
        {**eq, "ticker": "AM", "sector": "Financial Services", "industry": "Asset Management",
         "enterprise_value": 200.0, "ebitda": 20.0, "total_revenue": 50.0},
        {**eq, "ticker": "LOS", "industry": "Software", "forward_pe": -12.0, "enterprise_value": -5.0,
         "ebitda": 1.0, "total_revenue": 4.0, "eps_growth_next_year": 0.5},
        {"ticker": "XLK", "instrument_group": "sector_proxy", "forward_pe": 99.0},
    ])
    c = build_comps_table(sm).set_index("ticker")

    assert list(c.index) == ["AAA", "BNK", "AM", "LOS"]  # ETF rows are not comps
    a = c.loc["AAA"]
    assert (a.fwd_pe, a.ev_ebitda, a.ev_sales, a.net_debt_ebitda) == (20, 10, 2.5, 2)
    assert a.peg == pytest.approx(0.8)  # 20x over 25% EPS growth
    assert (a.growth, a.margin, a.roe) == (0.2, 0.3, 0.4)
    # a bank's EV is not an enterprise value, and falling EPS has no PEG
    assert c.loc["BNK", ["ev_ebitda", "ev_sales", "net_debt_ebitda", "peg"]].isna().all()
    assert c.loc["BNK", "fwd_pe"] == 12
    assert c.loc["AM", "ev_ebitda"] == 10  # asset managers keep EV multiples
    assert pd.isna(c.loc["AM", "fwd_pe"])  # missing stays missing
    # a loss maker has no P/E and a cash rich negative EV no EV multiple: n/a, not a deep discount
    assert c.loc["LOS", ["fwd_pe", "peg", "ev_ebitda", "ev_sales"]].isna().all()
    old_cache = build_comps_table(pd.DataFrame([{"ticker": "Z", "instrument_group": "us_equity"}]))
    assert old_cache[["fwd_pe", "ev_ebitda"]].isna().all(axis=None)  # no new columns yet: n/a, not KeyError


def test_live_risk_free_rate_flows_into_wacc_and_cost_of_equity():
    sm_row = {"net_income_to_common": 50.0, "shares_outstanding": 10.0, "beta": 1.0, "total_debt": 0.0, "market_cap": 500.0}
    live = derive_dcf_inputs(sm_row, {}, risk_free_rate=0.045)

    assert live["cost_of_equity"] == pytest.approx(capm_cost_of_equity(1.0, 0.045))  # Blume beta of 1 is 1
    assert live["wacc"] == estimate_wacc(0.0, beta=1.0, risk_free_rate=0.045) == round(live["cost_of_equity"], 3)  # no debt
    assert live["wacc"] < derive_dcf_inputs(sm_row, {})["wacc"]  # 4.5% Rf vs the old 5.3% default


@pytest.mark.parametrize("debt, weight, wacc", [
    (1.0, 0.01, 0.096),   # 0.99 x (5% + 4.62%) + 0.01 x 4.74% = 9.571%
    (60.0, 0.377, 0.078),  # 0.6226 x 9.62% + 0.3774 x 4.74% = 7.778%
])
def test_wacc_uses_the_companys_own_debt_weight(debt, weight, wacc):
    assert (EQUITY_PREMIUM["value"], EQUITY_PREMIUM["date"]) == (0.0462, "2026-12-01")  # the sums above rest on it
    got = derive_dcf_inputs({"beta": 1.0, "total_debt": debt, "market_cap": 99.0}, {}, risk_free_rate=0.05)
    assert got["debt_weight"] == pytest.approx(weight, abs=5e-4) and got["wacc"] == wacc


@pytest.mark.parametrize("missing", ["total_debt", "market_cap"])
def test_missing_debt_or_market_value_is_no_wacc_never_a_zero_debt_weight(missing):
    row = {"beta": 1.0, "total_debt": 60.0, "market_cap": 99.0, missing: float("nan")}
    got = derive_dcf_inputs(row, {}, risk_free_rate=0.05)
    assert got["debt_weight"] is None and got["wacc"] is None
    assert got["cost_of_equity"] == pytest.approx(0.0962)  # all a bank needs


def test_residual_income_is_book_times_justified_pb():
    ri = residual_income_value(book_value_ps=100.0, roe=0.15, cost_of_equity=0.10, growth=0.025)
    assert ri["justified_pb"] == pytest.approx(0.125 / 0.075)
    assert ri["value_per_share"] == pytest.approx(100 * 0.125 / 0.075)
    assert residual_income_value(float("nan"), 0.15, 0.10) is None  # no book value: n/a
    assert residual_income_value(100.0, 0.02, 0.10) is None  # ROE below growth: the model says nothing useful
    assert residual_income_value(100.0, 0.15, 0.028) is None  # r too close to g: value explodes


def test_football_field_uses_only_real_ranges():
    ff = football_field("X", 100.0, dcf_base=110.0, dcf_bull=140.0, dcf_bear=80.0,
                        analyst_consensus_low=90.0, analyst_consensus_mean=120.0, analyst_consensus_high=150.0,
                        fifty_two_week_low=70.0, fifty_two_week_high=130.0)
    assert list(ff["methods"]) == ["DCF Scenarios (Bear/Base/Bull)", "Analyst Consensus Target", "52-Week Range"]
    assert ff["methods"]["DCF Scenarios (Bear/Base/Bull)"] == (80.0, 110.0, 140.0)  # no padded +-5% row
    bank = football_field("B", 100.0, residual_income=(85.0, 95.0, 110.0), analyst_consensus_low=float("nan"))
    assert list(bank["methods"]) == ["Residual Income"]  # a NaN target is not a range
