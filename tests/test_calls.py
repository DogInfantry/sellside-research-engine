import csv

import pandas as pd
import pytest

from export_dashboard_data import house_block, main_assumption
from trg_workbench.calls import (COLUMNS, append_calls, call_rows, expected_return, house_ratings,
                                 last_house_ratings)
from trg_workbench.pipeline_v2 import drop_unfinished_session

OW, EW, UW, NR = "Overweight", "Equal weight", "Underweight", "Not rated"
NAMES = [f"T{i:02d}" for i in range(1, 20)]  # T01 ranks 1 of 19


def ranked(names=NAMES):
    return {t: -float(i) for i, t in enumerate(names)}


def at_rank(rank, last):
    """Rating of a name at this rank of 19, whose last logged rating is `last`."""
    return house_ratings(ranked(), {NAMES[rank - 1]: last} if last else {})[NAMES[rank - 1]]


# ─── the rating rule ─────────────────────────────────────────────────────────

def test_expected_return_includes_the_cost_of_equity_and_dividends():
    assert expected_return(value=110.0, cost_of_equity=0.10, price=100.0) == pytest.approx(0.21)
    assert expected_return(value=50.0, cost_of_equity=0.08, price=100.0) == pytest.approx(-0.46)


def test_nineteen_names_split_six_seven_six_without_earlier_calls():
    got = house_ratings(ranked(), {})
    assert [got[t] for t in NAMES] == [(i, OW if i <= 6 else EW if i <= 13 else UW) for i in range(1, 20)]


def test_rank_follows_expected_return_not_input_order():
    got = house_ratings({"LOW": -0.5, "TOP": 0.4, "MID": -0.1}, {})
    assert got == {"TOP": (1, OW), "MID": (2, EW), "LOW": (3, UW)}


@pytest.mark.parametrize("last, rank, rating", [
    # cutoff 6 between Overweight and Equal weight: one place past it is not enough, in either direction
    (OW, 6, OW), (OW, 7, OW), (OW, 8, EW),
    (EW, 7, EW), (EW, 6, EW), (EW, 5, OW),
    # cutoff 13 between Equal weight and Underweight
    (EW, 13, EW), (EW, 14, EW), (EW, 15, UW),
    (UW, 14, UW), (UW, 13, UW), (UW, 12, EW),
    # a big move crosses both cutoffs, and each must be cleared by more than one place
    (OW, 14, EW), (OW, 15, UW), (UW, 6, EW), (UW, 5, OW),
    # no earlier call: plain thirds
    (None, 6, OW), (None, 7, EW), (None, 13, EW), (None, 14, UW),
])
def test_a_rating_changes_only_more_than_one_place_past_the_cutoff(last, rank, rating):
    assert at_rank(rank, last) == (rank, rating)


# ─── the export: values, gap and assumption ──────────────────────────────────

def dcf_case(growth=0.08, consensus=0.08, reinvestment=0.2):
    case = lambda v: {"intrinsic_value_per_share": v}
    return {"inputs": {"cost_of_equity": 0.10, "base_growth": growth, "consensus_growth": consensus,
                       "reinvestment": reinvestment},
            "scenarios": {"Bear Case": case(60.0), "Base Case": case(90.0), "Bull Case": case(130.0)},
            "fade_values": {0.70: 77.0, 0.80: 90.0, 0.85: 99.0}}


BANK = {"value_per_share": 80.0, "cost_of_equity": 0.11, "roe": 0.17, "growth": 0.025,
        "football_field": {"methods": {"Residual Income": (70.0, 80.0, 95.0)}}}


def test_house_block_shows_rank_value_gap_and_return():
    b = house_block(100.0, dcf_case(), None, (3, OW), of=19)
    assert (b["rating"], b["rank"], b["of"], b["value"], b["bear"], b["bull"]) == (OW, 3, 19, 90.0, 60.0, 130.0)
    assert (b["gap"], b["expected_return"], b["cost_of_equity"]) == (-10.0, -1.0, 10.0)  # Overweight, below its price
    bank = house_block(100.0, None, BANK, (9, EW), of=19)
    assert (bank["value"], bank["bear"], bank["bull"], bank["expected_return"]) == (80.0, 70.0, 95.0, -11.2)


def test_a_name_without_a_value_is_not_rated():
    b = house_block(100.0, None, None, None, of=19)
    assert b["rating"] == NR and b["rank"] is None and b["value"] is None and b["expected_return"] is None


def test_main_assumption_flags_a_capped_growth_input():
    text, capped = main_assumption(dcf_case(growth=0.50, consensus=0.717, reinvestment=0.032), None)
    assert capped and "50% cap" in text and "71.7%" in text and "3%" in text
    assert "$77" in text and "0.70" in text  # the value if growth fades fastest
    text, capped = main_assumption(dcf_case(), None)
    assert not capped and "8.0%" in text and "$77" not in text
    assert "90%" in main_assumption(dcf_case(reinvestment=0.90), None)[0]
    assert "17.0%" in main_assumption(None, BANK)[0]


def test_a_session_still_trading_at_fetch_time_is_not_a_close():
    def prices(retrieved):
        return pd.DataFrame({"date": pd.to_datetime(["2026-12-24", "2026-12-28"]), "ticker": "AAA",
                             "close": [1.0, 2.0], "retrieved_at": retrieved})
    last = lambda p: str(drop_unfinished_session(p)["date"].max().date())
    assert last(prices("2026-12-28T17:45:00+00:00")) == "2026-12-24"  # 12:45 in New York
    assert last(prices("2026-12-28T22:05:00+00:00")) == "2026-12-28"  # after the close
    assert last(prices("2026-12-29T02:00:00+00:00")) == "2026-12-28"  # 21:00 in New York, next day in UTC
    assert last(prices("2026-12-29T15:00:00+00:00")) == "2026-12-28"  # next session open, yesterday's bar is final


# ─── the call log ────────────────────────────────────────────────────────────

def dashboard(day="2026-12-24", stale=(), value=90.0, generated="2026-12-26T02:09:13+00:00", of=19, rf="UST 10Y"):
    """Two rated names (a DCF and a bank) and one unrated, as build_dashboard returns them."""
    def block(t, house, dcf=None, ri=None):
        last = "2026-12-23" if t in stale else day
        return {"price": 100.0, "rating": "BUY", "price_target": 120.0, "house": house,
                "price_history": [{"date": "2026-12-22", "price": 99.0}, {"date": last, "price": 100.0}],
                "dcf": dcf or dict.fromkeys(["wacc", "growth", "ebit_b", "ebit_basis"]), "residual_income": ri,
                "financials": {"eps_next_yr": 5.5}}
    val = dcf_case()
    val["scenarios"]["Base Case"]["intrinsic_value_per_share"] = value
    return {"generated_at": generated, "rates": {"dcf_rf_source": rf}, "tickers": {
        "AAA": block("AAA", house_block(100.0, val, None, (1, OW), of),
                     {"wacc": 9.1, "growth": 8.0, "ebit_b": 12.345, "ebit_basis": "Yahoo operating income"}),
        "BNK": block("BNK", house_block(100.0, None, BANK, (2, UW), of), ri={"growth": 2.5}),
        "LAZ": block("LAZ", house_block(100.0, None, None, None, of)),
    }}


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_call_rows_hold_house_and_street_side_by_side(tmp_path):
    log = tmp_path / "calls.csv"
    assert append_calls(log, call_rows(dashboard())) == 6
    rows = {(r["ticker"], r["source"]): r for r in read(log)}
    assert list(rows["AAA", "house"]) == COLUMNS
    h, s, b, n = (rows[k] for k in [("AAA", "house"), ("AAA", "street"), ("BNK", "house"), ("LAZ", "house")])
    assert (h["price_date"], h["recorded_at"]) == ("2026-12-24", "2026-12-26T02:09:13+00:00")
    assert (h["price"], h["value"], h["bear"], h["bull"], h["rank"], h["rating"]) == ("100.0", "90.0", "60.0", "130.0", "1", OW)
    assert (h["expected_return_pct"], h["cost_of_equity_pct"], h["wacc_pct"], h["growth_pct"]) == ("-1.0", "10.0", "9.1", "8.0")
    assert (h["ebit_usd_b"], h["ebit_basis"], h["eps_next_year"]) == ("12.345", "Yahoo operating income", "5.5")
    assert h["model_version"]
    assert (s["value"], s["rating"], s["price"], s["eps_next_year"]) == ("120.0", "BUY", "100.0", "5.5")
    model_only = ["model_version", "bear", "bull", "expected_return_pct", "rank", "cost_of_equity_pct", "wacc_pct",
                  "growth_pct", "ebit_usd_b", "ebit_basis"]
    assert all(s[c] == "" for c in model_only)
    assert (b["cost_of_equity_pct"], b["wacc_pct"], b["growth_pct"], b["ebit_usd_b"]) == ("11.0", "", "2.5", "")
    assert (n["rating"], n["value"], n["rank"]) == (NR, "", "")


def test_a_rerun_adds_nothing_and_changes_nothing(tmp_path):
    log = tmp_path / "calls.csv"
    append_calls(log, call_rows(dashboard()))
    before = log.read_bytes()
    # a holiday run: a new export, other model values, but still the same last close
    assert append_calls(log, call_rows(dashboard(value=300.0, generated="2026-12-27T02:00:00+00:00"))) == 0
    assert log.read_bytes() == before
    assert append_calls(log, call_rows(dashboard(day="2026-12-28"))) == 6
    assert log.read_bytes().startswith(before)  # new rows only at the end


def test_a_name_with_a_stale_close_gets_no_row(tmp_path):
    rows = call_rows(dashboard(stale=["BNK"]))
    assert {r["ticker"] for r in rows} == {"AAA", "LAZ"} and {r["price_date"] for r in rows} == {"2026-12-24"}


@pytest.mark.parametrize("broken, sources", [
    ({"of": 17}, {"house", "street"}), ({"of": 16}, {"street"}), ({"rf": "default"}, {"street"})])
def test_a_run_with_missing_data_logs_no_house_calls(broken, sources):
    assert {r["source"] for r in call_rows(dashboard(**broken))} == sources


def test_house_rows_join_a_date_that_only_has_street_rows(tmp_path):
    log = tmp_path / "calls.csv"
    rows = call_rows(dashboard())
    append_calls(log, [r for r in rows if r["source"] == "street"])
    assert append_calls(log, rows) == 3
    assert {r["source"] for r in read(log)[3:]} == {"house"}


def test_append_keeps_a_log_without_a_final_newline_and_refuses_other_columns(tmp_path):
    log = tmp_path / "calls.csv"
    append_calls(log, call_rows(dashboard()))
    log.write_bytes(log.read_bytes().rstrip(b"\n"))
    append_calls(log, call_rows(dashboard(day="2026-12-28")))
    assert len(read(log)) == 12
    log.write_text("ticker,price\nAAA,1\n")
    with pytest.raises(ValueError):
        append_calls(log, call_rows(dashboard()))


def test_last_house_rating_is_the_newest_real_one(tmp_path):
    log = tmp_path / "calls.csv"
    assert last_house_ratings(log) == {}  # no file yet: plain thirds
    row = lambda day, t, source, rating: {**dict.fromkeys(COLUMNS, ""), "price_date": day, "ticker": t,
                                          "source": source, "rating": rating}
    append_calls(log, [row("2026-12-22", "AAA", "house", OW), row("2026-12-23", "AAA", "house", EW),
                       row("2026-12-23", "AAA", "street", "BUY"), row("2026-12-22", "BBB", "house", UW),
                       row("2026-12-23", "BBB", "house", NR), row("2026-12-23", "CCC", "street", "HOLD")])
    assert last_house_ratings(log) == {"AAA": EW, "BBB": UW}  # one day without a value does not erase the last rating
