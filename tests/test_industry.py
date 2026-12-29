import json

import pandas as pd
import pytest
import requests

from trg_workbench import industry, pipeline_v2
from trg_workbench.config import DEFAULT_US_TICKERS
from trg_workbench.sources import macro_us


def monthly(start, values):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="MS"), dtype=float)


def fig(sid, s, as_of="2026-12-29"):
    return industry.figure(s, industry.SERIES[sid], as_of)


def test_year_over_year_uses_the_same_month_not_the_row_count():
    s = monthly("2025-08-01", [100, 101, None, 110, *[120] * 11, 132])  # Oct 2025 was never published, to Nov 2026
    f = fig("WPU0911", s)
    assert (f["value"], f["period"], f["change"]) == ("index 132.0", "Nov 2026", "+20.0%")
    s = s.dropna()  # a missing row must not shift the comparison either
    assert fig("WPU0911", s)["change"] == "+20.0%"


def test_a_missing_month_a_year_ago_gives_no_change():
    s = monthly("2025-08-01", [100, 101, None, 110, *[120] * 11, 132]).iloc[:-1]  # latest is Oct 2026
    f = fig("WPU0911", s)
    assert (f["period"], f["change"]) == ("Oct 2026", None)
    assert None in f["history"]  # the gap stays a gap in the line


def test_quarters_and_rates_change_in_points():
    s = pd.Series([2.88, 2.90, 2.95, 2.92, 2.82, 2.92], index=pd.date_range("2025-04-01", periods=6, freq="QS"))
    f = fig("NIMYQ:628", s)
    assert (f["value"], f["period"], f["change"]) == ("2.92%", "Q3 2026", "+0.02 pts")
    assert len(f["history"]) == 13 and f["history"][-1] == 2.92


def test_daily_change_looks_up_the_same_calendar_day():
    s = pd.Series([70.0, 60.0, 90.0], index=pd.to_datetime(["2025-12-19", "2025-12-23", "2026-12-22"]))
    f = fig("DCOILBRENTEU", s)
    assert (f["value"], f["period"], f["change"]) == ("$90.00 a barrel", "Dec 22, 2026", "+28.6%")  # vs Dec 19, the last before
    s.index = pd.to_datetime(["2025-12-01", "2025-12-23", "2026-12-22"])
    assert fig("DCOILBRENTEU", s)["change"] is None  # nothing within a week before


def test_daily_history_is_one_value_a_month():
    s = pd.Series(range(1200), index=pd.date_range(end="2026-12-22", periods=1200), dtype=float)
    h = fig("DCOILBRENTEU", s)["history"]
    assert len(h) == 37 and h[-1] == 1199


@pytest.mark.parametrize("as_of, late", [("2027-01-25", False), ("2027-02-05", True)])
def test_a_figure_is_late_once_the_next_one_was_due(as_of, late):
    assert fig("WPU0911", monthly("2025-11-01", [100] * 13), as_of)["late"] is late  # Nov; Dec is due by Jan 30


def test_an_old_daily_price_is_late():
    s = pd.Series([90.0], index=pd.to_datetime(["2026-12-22"]))
    assert not fig("DCOILBRENTEU", s, "2026-12-29")["late"]
    assert fig("DCOILBRENTEU", s, "2027-01-10")["late"]


def test_later_periods_than_the_export_date_are_ignored():
    assert fig("WPU0911", monthly("2025-10-01", range(1, 16)), "2026-06-15")["period"] == "Jun 2026"


def test_units_scale_and_percent_needs_a_positive_base():
    assert fig("LOANS", monthly("2026-11-01", [14286.8]))["value"] == "$14.29T"
    assert fig("HOUST", monthly("2026-11-01", [1191]))["value"] == "1.19M homes, annual rate"
    assert fig("DHHNGSP", pd.Series([-1.0, 2.0], index=pd.to_datetime(["2025-12-22", "2026-12-22"])))["change"] is None


def test_refining_margin_needs_all_prices_on_the_same_day():
    days = pd.to_datetime(["2025-12-22", "2026-12-21", "2026-12-22"])
    obs = {"DGASNYH": pd.Series([2.0, 2.0, 2.5], days), "DDFUELNYH": pd.Series([2.0, 3.0], days[:2]),
           "DCOILWTICO": pd.Series([70.0, 80.0, 80.0], days)}
    f = industry.industry_block(frame(obs), "2026-12-29", ["XOM"], {"XOM": "Oil & Gas Integrated"})["series"]["MARGIN"]
    assert (f["value"], f["period"], f["change"]) == ("$18.00 a barrel", "Dec 21, 2026", None)


def frame(obs):
    return pd.concat([pd.DataFrame({"series": k, "date": s.index, "value": s.values}) for k, s in obs.items()])


def test_block_shares_series_and_every_covered_name_has_an_answer():
    names = {"JPM": "Banks - Diversified", "BAC": "Banks - Diversified", "GS": "Capital Markets", "LAZ": "Capital Markets",
             "AAPL": "Consumer Electronics", "NEW": "Shoes"}
    b = industry.industry_block(pd.DataFrame(columns=["series", "date", "value"]), "2026-12-29", list(names), names)
    t = b["tickers"]
    assert "LOANS" in t["JPM"]["series"] and "LOANS" in t["BAC"]["series"]
    assert "NIMYQ:628" in t["JPM"]["series"] and "NIMYQ:3510" in t["BAC"]["series"]
    assert "NIMYQ:33124" in t["GS"]["series"] and not any(":" in i for i in t["LAZ"]["series"])
    assert t["AAPL"]["series"] == [] and t["AAPL"]["note"].startswith("No free industry figure we trust")
    assert t["NEW"]["note"].startswith("No free industry figure we trust")
    assert set(b["series"]) == {i for v in t.values() for i in v["series"]}  # nothing unused is exported
    assert b["series"]["LOANS"]["value"] is None and b["series"]["LOANS"]["history"] == []  # source down: n/a
    json.dumps(b, allow_nan=False)


def test_every_row_of_the_table_is_complete():
    used = {i for ids, _ in industry.INDUSTRIES.values() for i in ids}
    assert used <= set(industry.SERIES) | {"NIMYQ", "NCLNLSR"}
    text = " ".join([*(s.why + s.label for s in industry.SERIES.values()), *(n for _, n in industry.INDUSTRIES.values())])
    assert "\u2014" not in text and "\u2013" not in text
    assert set(industry.FDIC_BANKS) <= set(DEFAULT_US_TICKERS)


class Reply:
    def __init__(self, text="", js=None):
        self.text, self.js = text, js

    def raise_for_status(self):
        pass

    def json(self):
        return self.js


def test_one_broken_source_leaves_the_others(monkeypatch, caplog):
    asked = []

    def get(url, timeout, **_):
        asked.append(url)
        assert max(timeout) <= 10  # a hanging source must not hold up the refresh
        if "HOUST" in url:
            raise requests.ConnectionError("down")
        if "RSNSR" in url:
            return Reply("<html>moved</html>")
        if "fdic" in url:
            return Reply(js={"data": [{"data": {"CERT": 628, "REPDTE": "20260930", "NIMYQ": 2.92, "NCLNLSR": None}}]})
        if "ebp" in url:
            return Reply("date,gz_spread,ebp\n2026-11-01,1.08,0.1\n")
        return Reply("observation_date,X\n2026-10-01,.\n2026-11-01,4\n2026-11-01,5\n")

    monkeypatch.setattr(macro_us.requests, "get", get)
    got = industry.fetch_industry("2026-12-29")
    ids = set(got["series"])
    assert {"LOANS", "GZ", "NIMYQ:628", "DGASNYH"} <= ids and not {"HOUST", "RSNSR", "NCLNLSR:628"} & ids
    assert "HOUST" in caplog.text and "RSNSR" in caplog.text
    assert got["value"].notna().all() and not got.duplicated(["series", "date"]).any()

    asked.clear()  # a second run the same day asks only for what is missing: two series, and the banks FDIC left out
    again = industry.fetch_industry("2026-12-29", got)
    assert sorted(u.split("id=")[-1].split("&")[0] for u in asked) == ["HOUST", "RSNSR", industry.FDIC_API]
    assert not again.duplicated(["series", "date"]).any()  # FDIC answered twice: still one value a date
    industry.industry_block(again, "2026-12-29", ["JPM"], {"JPM": "Banks - Diversified"})


def test_an_empty_cache_file_reads_as_no_data(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_v2, "NORMALIZED_DIR", tmp_path)
    (tmp_path / "industry_2026-12-29.csv").touch()
    obs = pipeline_v2._load_industry("2026-12-29")
    assert industry.industry_block(obs, "2026-12-29", ["XOM"], {"XOM": "Oil & Gas Integrated"})["series"]["DHHNGSP"]["value"] is None
