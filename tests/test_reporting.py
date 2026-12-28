import pandas as pd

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
