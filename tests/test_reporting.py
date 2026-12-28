import re

import pandas as pd

from trg_workbench.pipeline_v2 import note_rows
from trg_workbench.reporting.charts import build_research_charts
from trg_workbench.reporting.pdf_renderer import render_html_report
from trg_workbench.reporting.renderers import render_template


def test_factor_radar_renders_for_research_df_with_ticker_column(tmp_path):
    # build_research_dataset returns a RangeIndex with tickers in a column
    research_df = pd.DataFrame(
        {
            "ticker": ["AAA", "BBB", "CCC"],
            "valuation_score": [0.9, 0.5, 0.1],
            "growth_score": [0.8, 0.4, 0.2],
            "quality_score": [0.7, 0.6, 0.3],
        }
    )
    prices = pd.DataFrame(
        {"AAA": [100.0 + i for i in range(70)]},
        index=pd.bdate_range("2026-01-01", periods=70),
    )

    charts = build_research_charts(
        prices, research_df, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
        tmp_path, "2026-04-08", top_tickers=["AAA"], quiet=True, static=True,
    )

    assert "radar_AAA" in charts


def test_daily_template_renders_key_sections():
    content = render_template(
        "daily_note.md.j2",
        {
            "report_title": "Daily Tactical Note",  # Matches context['report_title']
            "as_of_date": "2026-03-26",  # Matches context['as_of_date']
            "us_macro_rows": [  # Matches us_macro_rows in v2
                {
                    "label": "USD per EUR",
                    "value_fmt": "1.08",
                    "chg_1w": 0.01,
                }
            ],
            "sector_rows": [  # Matches sector_rows in v2
                {
                    "sector_name": "Technology",
                    "ticker": "XLK",
                    "ret_1w": 0.03,
                }
            ],
            "screen_rows": [  # CRITICAL FIX: Changed from top_candidates
                {
                    "ticker": "GS",
                    "company_name": "Goldman Sachs Group, Inc.",
                    "research_score": 0.91,
                    "target_upside": 0.18,
                }
            ],
            "catalyst_rows": [],
            "dcf_results": [
                {
                    "ticker": "GS",
                    "reverse_dcf": {
                        "implied_cagr": 0.12,
                        "own_cagr": 0.08,
                        "projection_years": 10,
                        "wacc": 0.09,
                        "terminal_growth": 0.025,
                    },
                }
            ],
            "management_commentary": [
                {
                    "ticker": "GS",
                    "tone_score": 0.72,
                    "guidance_summary": "Management raised guidance.",
                    "key_risks": ["FX headwinds remain."],
                    "catalyst_flags": ["New product launch in Q3."],
                }
            ],
            "tactical_takeaways": ["Financials are leading this week."],
        },
    )

    assert "# Daily Tactical Note" in content
    assert "US Sector Tape" in content
    assert "Goldman Sachs Group, Inc." in content
    assert "GS: the price needs profit to grow 12.0% a year for 10 years (our model: 8.0%)" in content
    assert "Management Commentary" in content
    assert "Management raised guidance." in content


def test_html_template_renders_reverse_dcf_section():
    content = render_html_report(
        {
            "report_title": "Research Note",
            "as_of_date": "2026-03-26",
            "charts": {},
            "dcf_results": [
                {
                    "ticker": "GS",
                    "current_price": 100.0,
                    "reverse_dcf": {
                        "implied_cagr": 0.12,
                        "own_cagr": 0.08,
                        "implied_ev": 1_250_000_000,
                        "projection_years": 10,
                        "terminal_growth": 0.025,
                        "wacc": 0.09,
                        "sensitivity": {
                            "wacc_down_100bps": {"implied_cagr": 0.10},
                            "wacc_up_100bps": {"implied_cagr": 0.14},
                        },
                    },
                }
            ],
            "management_commentary": [
                {
                    "ticker": "GS",
                    "tone_score": 0.72,
                    "analyst_qa_tone": "constructive",
                    "source": "heuristic_transcript_parser",
                    "guidance_summary": "Management raised guidance.",
                    "key_risks": ["FX headwinds remain."],
                    "catalyst_flags": ["New product launch in Q3."],
                }
            ],
        }
    )

    assert "Profit Growth the Price Needs" in content
    assert "12.0%" in content
    assert "Management Commentary" in content


def test_screen_dashboard_labels_bars_by_ticker(tmp_path, monkeypatch):
    # build_research_dataset returns a RangeIndex with tickers in a column
    research_df = pd.DataFrame(
        {
            "ticker": ["AAA", "BBB", "CCC"],
            "research_score": [0.9, 0.5, 0.1],
            "valuation_score": [0.5, 0.3, 0.1],
            "growth_score": [0.4, 0.2, 0.0],
        }
    )
    saved = {}
    monkeypatch.setattr(
        "trg_workbench.reporting.charts._save",
        lambda fig, path: saved.__setitem__(path.stem, fig),
    )

    build_research_charts(
        pd.DataFrame(), research_df, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(),
        tmp_path, "2026-04-08", quiet=True, static=True,
    )

    fig = saved["screen_dashboard_2026_04_08"]
    assert {t.get_text() for t in fig.axes[0].get_yticklabels()} == {"AAA", "BBB", "CCC"}


def test_daily_note_prints_missing_returns_as_na():
    row = {"sector_name": "Energy", "ret_1d": None, "ret_1w": 0.0123, "ret_1m": None}
    content = render_template("daily_note.md.j2", {"as_of_date": "2026-12-28", "sector_rows": [row]})
    assert "| Energy | n/a | 1.23% | n/a |" in content
    assert "0.00%" not in content


def test_note_rows_fill_both_templates_and_print_gaps_as_na():
    nan = float("nan")
    macro = pd.DataFrame([{"label": "UST 10Y Yield", "category": "rates", "unit": "pct", "value": 5.026, "chg_1d": -0.002, "chg_1w": 0.047, "chg_1m": nan},
                          {"label": "Gold", "category": "commodities", "unit": "usd", "value": 3601.4, "chg_1d": -0.0124, "chg_1w": 0.0, "chg_1m": 0.02}])
    ecb = pd.DataFrame([{"label": "ECB_DFR", "display_name": "ECB Deposit Facility Rate", "category": "rates", "latest_value": 2.75, "one_week_change": -0.25}])
    scores = dict.fromkeys(["valuation_score", "growth_score", "quality_score", "momentum_score", "forward_score", "research_score"], 0.5)
    stock = {**scores, "ticker": "AAA", "company_name": "Triple A", "sector": "Technology", "close": 100.0, "target_mean": 90.0,
             "forward_pe": 20.0, "forward_eps_growth": -0.05, "market_cap": 5e9}
    bare = {**dict.fromkeys(stock, nan), "ticker": "BBB", "close": 10.0}
    catalysts = [{"ticker": "BBB", "company_name": nan, "next_earnings_date": pd.Timestamp("2027-01-14"),
                  "calendar_earnings_average": nan, "calendar_revenue_average": 2.05e10}]
    rows = note_rows(macro, ecb, pd.DataFrame([stock, bare]), ["AAA text", "BBB text"], catalysts, {"AAA": (1, "Overweight")})
    context = {**rows, "as_of_date": "2026-12-28", "charts": {}, "tactical_takeaways": ["One line."]}
    note, page = render_template("daily_note.md.j2", context), render_html_report(context)

    assert "| UST 10Y Yield | 5.03% | -0.2 bps | +4.7 bps |" in note and "| Gold | $3,601.40 | -1.2% |" in note
    assert "| ECB Deposit Facility Rate | 2.75% | -0.25 pp |" in note
    assert "| 1 | AAA | Triple A | Technology | Overweight | HOLD | 0.50 |" in note
    assert "| 2 | BBB | BBB | n/a | Not rated | n/a | n/a |" in note
    assert "| BBB | BBB | 2027-01-14 |" in note and "$20.5B" in page
    assert '<span class="neg">-10.0%</span>' in page  # a target below the price is not green
    for text in (note, page.split("<body>")[1]):
        assert not re.search(r"\b(nan|none)\b", text.lower())
