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


def _flow(*obs):
    """Company facts for one concept from (start, end, value, filed)."""
    return {"units": {"USD": [{"start": s, "end": e, "val": v, "filed": f, "form": "10-Q"} for s, e, v, f in obs]}}


def _year(full, ytd, prior):
    return _flow(("2025-01-01", "2025-12-31", full, "2026-02-20"), ("2025-01-01", "2025-09-30", prior, "2025-11-01"),
                 ("2026-01-01", "2026-09-30", ytd, "2026-11-01"), ("2026-07-01", "2026-09-30", 1.0, "2026-11-01"))


def _operating(gaap, as_of=date(2026, 12, 28)):
    m = SECClient().extract_company_metrics("AAA", "1", {"facts": {"us-gaap": gaap}}, as_of)
    return {k: m[k] for k in ("ebit_ttm", "da_ttm", "capex_ttm", "operating_through", "ebit_basis")}


CASH = {"DepreciationDepletionAndAmortization": _year(20.0, 18.0, 14.0),
        "PaymentsToAcquirePropertyPlantAndEquipment": _year(40.0, 45.0, 28.0)}


def test_ttm_is_full_year_plus_ytd_less_prior_ytd():
    out = _operating({"OperatingIncomeLoss": _year(100.0, 90.0, 70.0), **CASH})
    assert out == {"ebit_ttm": 120.0, "da_ttm": 24.0, "capex_ttm": 57.0, "operating_through": "2026-09-30",
                   "ebit_basis": "SEC operating income"}


def test_ttm_uses_the_latest_filed_value_and_the_full_year_alone_when_nothing_is_later():
    ebit = _flow(("2025-10-01", "2026-09-30", 100.0, "2026-11-01"), ("2025-10-01", "2026-09-30", 95.0, "2026-12-01"))
    cash = _flow(("2025-10-01", "2026-09-30", 10.0, "2026-11-01"))
    out = _operating({"OperatingIncomeLoss": ebit, "Depreciation": cash, "PaymentsToAcquireProductiveAssets": cash})
    assert (out["ebit_ttm"], out["da_ttm"], out["operating_through"]) == (95.0, 10.0, "2026-09-30")


def test_ttm_never_mixes_periods_or_returns_a_stale_year():
    no_prior = _flow(("2025-01-01", "2025-12-31", 100.0, "2026-02-20"), ("2026-01-01", "2026-09-30", 90.0, "2026-11-01"))
    assert _operating({"OperatingIncomeLoss": no_prior, **CASH})["ebit_ttm"] is None  # 2025 is not current any more
    old = _flow(("2013-01-01", "2013-12-31", 100.0, "2014-02-20"))
    assert _operating({"OperatingIncomeLoss": old, **CASH})["ebit_ttm"] is None  # GE stopped using the tag
    year_only = _flow(("2025-01-01", "2025-12-31", 40.0, "2026-02-20"))  # capex to December, EBIT to September
    assert _operating({"OperatingIncomeLoss": _year(100.0, 90.0, 70.0), **CASH,
                       "PaymentsToAcquirePropertyPlantAndEquipment": year_only})["ebit_ttm"] is None


def test_ebit_falls_back_to_pretax_plus_interest_and_da_to_its_two_parts():
    pretax = "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"
    out = _operating({pretax: _year(100.0, 90.0, 70.0), "InterestExpense": _year(4.0, 3.0, 2.0),
                      "Depreciation": _year(20.0, 18.0, 14.0), "AmortizationOfIntangibleAssets": _year(4.0, 3.0, 3.0),
                      "PaymentsToAcquirePropertyPlantAndEquipment": _year(40.0, 45.0, 28.0),
                      "PaymentsToAcquireEquipmentOnLease": _year(3.0, 2.0, 1.0)})  # CAT's rental fleet
    assert (out["ebit_ttm"], out["da_ttm"], out["ebit_basis"]) == (125.0, 28.0, "SEC pretax income plus interest")
    assert out["capex_ttm"] == 61.0
