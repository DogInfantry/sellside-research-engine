"""The scorecard's rules: when a call starts to count, what a basket earns, when the page may judge, what changed."""
import json

import pandas as pd
import pytest

from trg_workbench.calls import COLUMNS
from trg_workbench.scorecard import MIN_WINDOWS, WINDOW, first_close_after, last_street_change, rating_marks, scorecard, what_changed

OW, EW, UW, NR = "Overweight", "Equal weight", "Underweight", "Not rated"
# New York sessions around Christmas 2026: the 25th is a holiday, 26 and 27 a weekend
DAYS = pd.to_datetime(["2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30"])


def call(ticker, rating, recorded, price_date="2026-12-22", source="house", **extra):
    return {**dict.fromkeys(COLUMNS, ""), "ticker": ticker, "rating": rating, "recorded_at": recorded,
            "price_date": price_date, "source": source, **extra}


def prices(days=DAYS, **series):
    return pd.DataFrame(series, index=days, dtype=float)


# ─── the first close after recorded_at ───────────────────────────────────────

@pytest.mark.parametrize("recorded, counts_from", [
    ("2026-12-28T13:00:00+00:00", "2026-12-28"),  # 08:00 in New York, before the session
    ("2026-12-28T19:07:42+00:00", "2026-12-28"),  # 14:07, during the session: that close is still ahead
    ("2026-12-28T20:59:59+00:00", "2026-12-28"),  # one second before the close
    ("2026-12-28T21:00:00+00:00", "2026-12-29"),  # at the close: too late for it
    ("2026-12-29T02:00:00+00:00", "2026-12-29"),  # 21:00 on the 28th in New York, the next day in UTC
    ("2026-12-25T15:00:00+00:00", "2026-12-28"),  # a holiday
    ("2026-12-27T15:00:00+00:00", "2026-12-28"),  # a weekend
    ("2026-12-24T17:00:00+00:00", "2026-12-24"),  # 12:00 on a half day, closing at 13:00
    ("2026-12-24T19:00:00+00:00", "2026-12-28"),  # 14:00 on a half day: the close is already known
    ("2026-12-30T23:00:00+00:00", None),          # no later close yet
])
def test_a_call_counts_from_the_first_close_after_it_was_recorded(recorded, counts_from):
    got = first_close_after(recorded, DAYS)
    assert got == (pd.Timestamp(counts_from) if counts_from else None)


def test_summer_time_moves_the_close_in_utc():
    days = pd.to_datetime(["2026-07-07", "2026-07-08"])
    assert first_close_after("2026-07-07T19:59:00+00:00", days) == days[0]  # 15:59 in New York
    assert first_close_after("2026-07-07T20:30:00+00:00", days) == days[1]


# ─── returns ─────────────────────────────────────────────────────────────────

def test_no_hindsight_the_move_before_the_first_counted_close_is_not_earned():
    # priced on the 22nd at 100, recorded on the 24th after the close: the jump to 200 came first
    px = prices(AAA=[100, 150, 200, 200, 220, 220])
    got = scorecard([call("AAA", OW, "2026-12-26T02:00:00+00:00", price="100")], px, None, "house")
    assert (got["start"], got["sessions"]) == ("2026-12-28", 2)
    assert got["baskets"][0]["ret"] == pytest.approx(10.0)


def test_baskets_are_equal_weighted_and_measured_against_all_rated_names():
    calls = [call(t, r, "2026-12-22T13:00:00+00:00") for t, r in [("A", OW), ("B", OW), ("C", EW), ("D", UW), ("L", NR)]]
    px = prices(DAYS[:2], A=[10, 12], B=[10, 10], C=[10, 10], D=[10, 9], L=[10, 90])
    got = scorecard(calls, px, pd.Series([100.0, 101.0], DAYS[:2]), "house")
    assert [(b["name"], b["names"], b["ret"]) for b in got["baskets"]] == [(OW, 2, 10.0), (EW, 1, 0.0), (UW, 1, -10.0)]
    assert got["all"] == pytest.approx(2.5)  # the four rated names; Not rated is in no basket
    assert (got["market"], got["spread"]) == (1.0, 20.0)
    assert got["series"]["dates"] == ["2026-12-22", "2026-12-23"] and got["series"][OW] == [0.0, 10.0]


def test_a_new_call_replaces_the_old_one_from_its_own_later_close():
    px = prices(A=[100, 110, 121, 121, 60.5, 60.5], B=[100, 100, 100, 100, 100, 100])
    calls = [call("A", OW, "2026-12-22T13:00:00+00:00"), call("B", UW, "2026-12-22T13:00:00+00:00"),
             # recorded on the evening of the 28th: A is still Overweight when it halves into the 29th's close
             call("A", UW, "2026-12-29T01:00:00+00:00", "2026-12-28")]
    got = scorecard(calls, px, None, "house")
    assert got["series"][OW] == [0.0, 10.0, 21.0, 21.0, -39.5, -39.5]
    assert got["series"][UW] == [0.0] * 6
    assert [b["names"] for b in got["baskets"]] == [0, 0, 2]  # who is in each basket now


def test_not_rated_takes_a_name_out():
    px = prices(DAYS[:3], A=[100, 110, 220], B=[100, 100, 100])
    calls = [call("A", OW, "2026-12-22T13:00:00+00:00"), call("B", OW, "2026-12-22T13:00:00+00:00"),
             call("A", NR, "2026-12-23T13:00:00+00:00", "2026-12-23")]
    assert scorecard(calls, px, None, "house")["baskets"][0]["ret"] == pytest.approx(5.0)


def test_the_last_call_recorded_before_a_close_is_the_one_that_counts():
    # a weekend backfill: two calls first count on the same close, in either file order
    calls = [call("A", UW, "2026-12-27T10:00:00+00:00", "2026-12-24"), call("A", OW, "2026-12-26T10:00:00+00:00", "2026-12-23")]
    for order in (calls, calls[::-1]):
        got = scorecard(order, prices(A=[1, 1, 1, 100, 110, 110]), None, "house")
        assert [b["names"] for b in got["baskets"]] == [0, 0, 1]


def test_a_missing_close_leaves_the_name_out_and_stretches_nothing():
    n = float("nan")
    px = prices(A=[100, 100, n, 130, 143, 143], B=[100, 100, 110, 110, 110, 110], C=[1, 1, 1, 1, 1, 1])
    calls = [call(t, OW, "2026-12-22T13:00:00+00:00") for t in ("A", "B", "C")]
    got = scorecard(calls, px, None, "house")
    # the 24th: B and C only (+5%); the 28th: B and C only, A's 30% over two days is not counted; the 29th: A is back
    assert got["series"][OW] == pytest.approx([0.0, 0.0, 5.0, 5.0, 8.5, 8.5])
    assert got["left_out"] == 2


def test_a_day_when_yahoo_dropped_most_names_is_no_session():
    n = float("nan")
    px = prices(A=[100, n, 121, 121, 121, 121], B=[100, 100, 100, 100, 100, 100], C=[100, n, 100, 100, 100, 100])
    got = scorecard([call(t, OW, "2026-12-22T13:00:00+00:00") for t in "ABC"], px, None, "house")
    assert got["sessions"] == 4 and got["baskets"][0]["ret"] == pytest.approx(7.0)  # the 22nd to the 24th in one step, for all


def test_a_name_that_left_the_price_file_is_counted_as_left_out():
    calls = [call("A", OW, "2026-12-22T13:00:00+00:00"), call("GONE", OW, "2026-12-22T13:00:00+00:00")]
    got = scorecard(calls, prices(DAYS[:3], A=[1, 1, 1]), None, "house")
    assert got["left_out"] == 2 and got["baskets"][0]["names"] == 2


def test_no_prices_at_all_is_not_a_zero_return():
    got = scorecard([call("GONE", OW, "2026-12-22T13:00:00+00:00")], prices(DAYS[:3], A=[1, 1, 1]), None, "house")
    assert got["all"] is None and got["spread"] is None and got["left_out"] == 2


def test_street_and_house_calls_never_mix():
    calls = [call("A", OW, "2026-12-22T13:00:00+00:00"), call("A", "HOLD", "2026-12-22T13:00:00+00:00", source="street"),
             call("B", "BUY", "2026-12-22T13:00:00+00:00", source="street")]
    got = scorecard(calls, prices(DAYS[:2], A=[10, 11], B=[10, 12]), None, "street")
    assert [(b["name"], b["ret"]) for b in got["baskets"]] == [("BUY", 20.0), ("HOLD", 10.0), ("SELL", None)]
    assert got["spread"] == pytest.approx(10.0)  # BUY less HOLD


def test_a_basket_without_names_on_some_days_compares_only_the_shared_days():
    px = prices(A=[100, 200, 200, 200, 220, 220], B=[100, 100, 100, 100, 105, 105])
    calls = [call("A", "BUY", "2026-12-22T13:00:00+00:00", source="street"),
             call("B", "HOLD", "2026-12-28T13:00:00+00:00", "2026-12-24", source="street")]
    got = scorecard(calls, px, None, "street")
    hold = got["baskets"][1]
    assert (hold["ret"], hold["days"], got["sessions"]) == (5.0, 2, 5)
    assert hold["vs_all"] == pytest.approx(5.0 - 7.5)  # all rated on the same two days, not over all five
    assert got["spread"] == pytest.approx(5.0)  # 10% less 5% since HOLD has a name, not 120% less 5%
    assert got["series"]["HOLD"] == [None, None, None, 0.0, 5.0, 5.0]


# ─── before there is anything to measure ─────────────────────────────────────

def test_no_counted_return_yet_says_when_the_clock_starts():
    calls = [call("A", OW, "2026-12-28T19:07:42+00:00", "2026-12-24")]
    before = scorecard(calls, prices(DAYS[:3], A=[1, 2, 3]), None, "house")
    assert (before["start"], before["sessions"], before["first_call"]) == (None, 0, "2026-12-28T19:07:42+00:00")
    assert before["spread"] is None and all(b["ret"] is None for b in before["baskets"]) and before["series"] is None
    first_day = scorecard(calls, prices(DAYS[:4], A=[1, 2, 3, 4]), None, "house")
    assert (first_day["start"], first_day["sessions"], first_day["spread"]) == ("2026-12-28", 0, None)


def test_an_empty_log_gives_no_scorecard():
    assert scorecard([], prices(A=[1] * 6), None, "house") is None


def test_calls_older_than_the_prices_are_reported_not_dropped_silently():
    got = scorecard([call("A", OW, "2026-10-01T13:00:00+00:00", "2026-09-30")], prices(A=[1] * 6), None, "house")
    assert got["start"] == "2026-12-22" and got["cut_short"] is True
    assert scorecard([call("A", OW, "2026-12-22T13:00:00+00:00")], prices(A=[1] * 6), None, "house")["cut_short"] is False


# ─── the honesty rule ────────────────────────────────────────────────────────

def long_run(windows, extra=0, losses=()):
    """Overweight gains 1% in each window and Underweight nothing, except in `losses`."""
    n = windows * WINDOW + extra
    days = pd.bdate_range("2025-01-02", periods=n + 1)
    a, level = [100.0], 100.0
    for i in range(n):
        if i % WINDOW == 0:
            level *= 0.99 if i // WINDOW in losses else 1.01
        a.append(level)
    calls = [call("A", OW, "2025-01-02T13:00:00+00:00"), call("B", UW, "2025-01-02T13:00:00+00:00")]
    return scorecard(calls, prices(days, A=a, B=[50.0] * (n + 1)), None, "house")


@pytest.mark.parametrize("windows, extra, counted", [(0, 20, 0), (1, 0, 1), (1, 20, 1), (2, 5, 2)])
def test_windows_do_not_overlap_and_only_full_ones_count(windows, extra, counted):
    assert long_run(windows, extra)["windows"] == counted


def test_a_window_needs_both_baskets_on_every_day():
    n = 12 * WINDOW
    days = pd.bdate_range("2025-01-02", periods=n + 1)
    b = [50.0 if i % WINDOW < 3 else float("nan") for i in range(n + 1)]
    calls = [call(t, r, "2025-01-02T13:00:00+00:00") for t, r in [("A", OW), ("B", UW)]]
    got = scorecard(calls, prices(days, A=[100.0 + i for i in range(n + 1)], B=b), None, "house")
    assert (got["windows"], got["wins"]) == (0, None)


def test_eleven_windows_are_too_early_and_twelve_are_not():
    eleven, twelve = long_run(11, 20, losses=[2, 5]), long_run(12, losses=[2, 5])
    assert MIN_WINDOWS == 12
    assert (eleven["windows"], eleven["wins"]) == (11, None)  # nothing in the file hints at a hit rate before that
    assert (twelve["windows"], twelve["wins"]) == (12, 10)
    json.dumps(twelve, allow_nan=False)  # plain numbers only: the export must not fail on the day this switches
    assert long_run(13, losses=[12])["wins"] == 12  # a later miss counts too


# ─── marks on the price chart and what changed ───────────────────────────────

def test_marks_show_changes_only_at_the_close_they_count_from():
    at = "2026-12-{}T23:00:00+00:00".format  # after the close: counts one session later
    calls = [call("A", OW, at(21), "2026-12-21", value="100"), call("A", OW, at(22), "2026-12-22", value="101"),
             call("A", EW, at(23), "2026-12-23", value="102"), call("A", EW, at(28), "2026-12-28", value="108"),
             call("A", EW, at(30), "2026-12-30", value="50")]
    px = prices(A=[10, 11, 12, 13, 14, 15])["A"]
    assert rating_marks(calls, "A", px) == [
        {"date": "2026-12-22", "price": 10.0, "rating": OW, "value": 100.0, "change": "first"},
        {"date": "2026-12-24", "price": 12.0, "rating": EW, "value": 102.0, "change": "rating"},
        {"date": "2026-12-29", "price": 14.0, "rating": EW, "value": 108.0, "change": "value"},  # 5% or more since the last mark
    ]


def test_a_call_replaced_before_it_counted_has_no_mark():
    calls = [call("A", OW, "2026-12-21T23:00:00+00:00", "2026-12-21"), call("A", UW, "2026-12-26T10:00:00+00:00", "2026-12-24"),
             call("A", OW, "2026-12-28T13:00:00+00:00", "2026-12-24")]
    assert [m["change"] for m in rating_marks(calls, "A", prices(A=[1] * 6)["A"])] == ["first"]


NOW = {**dict.fromkeys(COLUMNS, ""), "ticker": "A", "price_date": "2026-12-28", "rating": EW, "rank": 8, "value": 110.0,
       "growth_pct": 9.0, "wacc_pct": 9.5, "ebit_usd_b": 12.5, "ebit_basis": "Yahoo operating income", "model_version": "1"}


def before(**extra):
    row = dict(rank="6", value="100.0", price="99.0", growth_pct="8.0", wacc_pct="9.1", cost_of_equity_pct="10.0",
               ebit_usd_b="12.0", ebit_basis="Yahoo operating income", model_version="1")
    return call("A", OW, "2026-12-24T23:00:00+00:00", "2026-12-24", **{**row, **extra})


def test_what_changed_compares_with_the_last_call_of_another_price_date():
    px = prices(A=[95, 96, 98, 105, 0, 0])["A"]
    old = call("A", UW, "2026-12-23T23:00:00+00:00", "2026-12-23", model_version="1", value="1")
    rerun = call("A", UW, "2026-12-28T23:00:00+00:00", "2026-12-28", model_version="1", value="1")  # the same price date
    got = what_changed([old, before(), rerun], NOW, px)
    assert got["since"] == "2026-12-24" and got["notes"] == []
    assert {k: (v["from"], v["to"]) for k, v in got["rows"].items()} == {
        "rating": (OW, EW), "rank": (6, 8), "value": (100, 110), "price": (98, 105),  # today's series, not the logged 99
        "growth": (8, 9), "rate": (9.1, 9.5), "ebit": (12, 12.5)}


def test_a_new_data_source_or_model_is_said_first():
    now = {**NOW, "ebit_basis": "SEC operating income", "model_version": "2"}
    got = what_changed([before()], now, prices(A=[1] * 6)["A"])
    assert [n["what"] for n in got["notes"]] == ["model", "source"]
    assert (got["notes"][1]["from"], got["notes"][1]["to"]) == ("Yahoo operating income", "SEC operating income")


def test_a_bank_compares_its_cost_of_equity():
    now = {**NOW, "wacc_pct": None, "cost_of_equity_pct": 9.5, "ebit_usd_b": None, "ebit_basis": None}
    got = what_changed([before(wacc_pct="", ebit_usd_b="", ebit_basis="")], now, prices(A=[1] * 6)["A"])
    assert got["rows"]["rate"] == {"from": 10.0, "to": 9.5} and got["notes"] == []
    assert got["rows"]["ebit"] == {"from": None, "to": None}


def test_the_first_call_has_nothing_to_compare_with():
    street = call("A", "BUY", "2026-12-23T23:00:00+00:00", "2026-12-23", source="street")
    assert what_changed([street, call("A", OW, "2026-12-28T19:00:00+00:00", "2026-12-28")], NOW, prices(A=[1] * 6)["A"]) is None


def test_the_last_street_change():
    rows = [call("A", r, f"2026-12-{d}T23:00:00+00:00", f"2026-12-{d}", source="street")
            for d, r in [("21", "HOLD"), ("22", "BUY"), ("23", NR), ("24", "BUY")]]
    now = lambda rating, date="2026-12-28", t="A": call(t, rating, date + "T23:00:00+00:00", date, source="street")
    assert last_street_change(rows, now("BUY")) == {"date": "2026-12-22", "from": "HOLD", "to": "BUY"}
    assert last_street_change(rows[1:], now("BUY")) is None and last_street_change(rows, now("BUY", t="B")) is None
    assert last_street_change(rows, now("HOLD")) == {"date": "2026-12-28", "from": "BUY", "to": "HOLD"}  # not logged yet
    assert last_street_change(rows[1:], now("HOLD", "2026-12-24")) is None  # a rerun: the logged row for that date stands
