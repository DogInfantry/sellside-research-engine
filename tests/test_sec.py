from datetime import date

from trg_workbench.sources.sec import SECClient


def test_extract_company_metrics_derives_growth_and_profitability():
    payload = {
        "entityName": "Goldman Sachs Group, Inc.",
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {
                                "start": "2024-01-01",
                                "end": "2024-12-31",
                                "val": 50_000_000_000,
                                "fy": 2024,
                                "fp": "FY",
                                "form": "10-K",
                                "filed": "2025-02-20",
                            },
                            {
                                "start": "2023-01-01",
                                "end": "2023-12-31",
                                "val": 47_000_000_000,
                                "fy": 2023,
                                "fp": "FY",
                                "form": "10-K",
                                "filed": "2024-02-15",
                            },
                        ]
                    }
                },
                "NetIncomeLoss": {
                    "units": {
                        "USD": [
                            {
                                "start": "2024-01-01",
                                "end": "2024-12-31",
                                "val": 9_000_000_000,
                                "fy": 2024,
                                "fp": "FY",
                                "form": "10-K",
                                "filed": "2025-02-20",
                            }
                        ]
                    }
                },
                "StockholdersEquity": {
                    "units": {
                        "USD": [
                            {
                                "end": "2024-12-31",
                                "val": 120_000_000_000,
                                "fy": 2024,
                                "fp": "FY",
                                "form": "10-K",
                                "filed": "2025-02-20",
                            }
                        ]
                    }
                },
            },
            "dei": {
                "EntityCommonStockSharesOutstanding": {
                    "units": {
                        "shares": [
                            {
                                "end": "2024-12-31",
                                "val": 300_000_000,
                                "fy": 2024,
                                "fp": "FY",
                                "form": "10-K",
                                "filed": "2025-02-20",
                            }
                        ]
                    }
                }
            },
        },
    }

    client = SECClient()
    metrics = client.extract_company_metrics("GS", "0000886982", payload, date(2025, 3, 1))

    assert metrics["company_name"] == "Goldman Sachs Group, Inc."
    assert round(metrics["revenue_growth"], 4) == round((50_000_000_000 / 47_000_000_000) - 1, 4)
    assert round(metrics["net_margin"], 4) == round(9_000_000_000 / 50_000_000_000, 4)
    assert round(metrics["roe"], 4) == round(9_000_000_000 / 120_000_000_000, 4)



def _facts(name, end, val, filed):
    obs = {"start": f"{end[:4]}-01-01", "end": end, "val": val, "fy": int(end[:4]), "fp": "FY", "form": "10-K", "filed": filed}
    return {"entityName": name, "facts": {"us-gaap": {"Revenues": {"units": {"USD": [obs]}}}}}


def test_fetch_companyfacts_merges_predecessor_filings(tmp_path, monkeypatch):
    """After a reorganization the ticker maps to a new CIK whose facts start empty (XOM in 2026)."""
    payloads = {"0002115436": _facts("New Holdings", "2025-12-31", 110.0, "2026-02-20"),
                "0000034088": _facts("Old Corp", "2024-12-31", 100.0, "2025-02-20")}
    client = SECClient(cache_dir=tmp_path)
    monkeypatch.setattr(client, "_get_json", lambda url, path, refresh=False: payloads[url[-15:-5]])
    merged = client.fetch_companyfacts("XOM", "0002115436", date(2026, 3, 1))
    metrics = client.extract_company_metrics("XOM", "0002115436", merged, date(2026, 3, 1))
    assert metrics["company_name"] == "New Holdings"
    assert round(metrics["revenue_growth"], 4) == 0.1


def test_predecessor_outage_keeps_the_new_filer(tmp_path, monkeypatch):
    new = _facts("New Holdings", "2025-12-31", 110.0, "2026-02-20")

    def get(url, path, refresh=False):
        if "0000034088" in url:
            raise RuntimeError("SEC down")
        return new

    client = SECClient(cache_dir=tmp_path)
    monkeypatch.setattr(client, "_get_json", get)
    assert client.fetch_companyfacts("XOM", "0002115436", date(2026, 3, 1)) == new


def test_annual_revenue_reads_the_bank_tag_and_ignores_quarters():
    """MS showed 2014 revenue and +285% growth: its bank tag was not read and a 10-K quarter counted as a year."""
    def obs(start, end, val):
        return {"start": start, "end": end, "val": val, "fy": 2025, "fp": "FY", "form": "10-K", "filed": "2026-02-20"}

    payload = {"facts": {"us-gaap": {"RevenuesNetOfInterestExpense": {"units": {"USD": [
        obs("2024-01-01", "2024-12-31", 60.0), obs("2025-07-01", "2025-09-30", 17.0),
        obs("2025-10-01", "2025-12-31", 18.0), obs("2025-01-01", "2025-12-31", 66.0)]}}}}}
    metrics = SECClient().extract_company_metrics("MS", "0000895421", payload, date(2026, 3, 1))
    assert (metrics["revenue"], metrics["previous_revenue"]) == (66.0, 60.0)
