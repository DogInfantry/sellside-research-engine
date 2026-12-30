from __future__ import annotations

import json
import time
from datetime import date as date_type
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

from trg_workbench.calls import logged_names
from trg_workbench.config import (CACHE_DIR, CALLS_PATH, DEFAULT_US_TICKERS, EUROPE_INDICES, PRICE_DAYS, SP500_TOTAL_RETURN,
                                  US_SECTOR_PROXIES)
from trg_workbench.io_utils import read_json, utc_now_iso, write_json
from trg_workbench.sources.sec import STALE_DAYS

# Yahoo statement rows kept per quarter (Yahoo keeps 4 to 7 quarters); banks have no operating income or capex
QUARTERLY_ROWS = {"Total Revenue": "revenue", "Diluted EPS": "eps", "Net Income": "net_income",
                  "Operating Income": "operating_income", "Operating Cash Flow": "ocf", "Capital Expenditure": "capex",
                  "Total Assets": "total_assets", "Stockholders Equity": "equity"}
# Yahoo's own trailing 12 month statement, repeated on each of a ticker's rows with its end date in ttm_through. It is
# there when a single quarter is missing (AMZN) and can be a quarter ahead of the quarterly table (NVDA)
TTM_ROWS = {"Operating Income": "ttm_ebit", "Depreciation Amortization Depletion": "ttm_da",
            "Capital Expenditure": "ttm_capex", "Operating Cash Flow": "ttm_ocf"}


def stocks_behind_index(close: pd.DataFrame) -> bool:
    """True when no US stock has a close on the newest day of the S&P 500."""
    newest = lambda names: close.reindex(columns=names).dropna(how="all").index.max()
    return newest(DEFAULT_US_TICKERS) < newest([SP500_TOTAL_RETURN])  # False when either side is empty (NaT)


class MarketDataClient:
    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or CACHE_DIR / "market"

    @staticmethod
    def _all_tickers() -> list[str]:
        return sorted(
            set(DEFAULT_US_TICKERS)
            | set(US_SECTOR_PROXIES.keys())
            | set(EUROPE_INDICES.keys())
        )

    def fetch_price_history(self, as_of_date: date, refresh: bool = False) -> pd.DataFrame:
        cache_path = self.cache_dir / f"prices_{as_of_date.isoformat()}.csv"
        if cache_path.exists() and not refresh:
            frame = pd.read_csv(cache_path, parse_dates=["date"])
            return frame

        # the scorecard measures logged calls from their first close, however old: never start after the first one
        first, logged = logged_names(CALLS_PATH)
        start_date = min(as_of_date - timedelta(days=PRICE_DAYS), date.fromisoformat(first or "9999-12-31"))
        end_date = as_of_date + timedelta(days=1)
        tickers = sorted({*self._all_tickers(), *logged, SP500_TOTAL_RETURN})
        def download() -> pd.DataFrame:
            return yf.download(tickers=tickers, start=start_date.isoformat(), end=end_date.isoformat(),
                               auto_adjust=True, progress=False, threads=True)

        raw = download()
        # Yahoo can leave out the newest day for every stock while the index has it (2026-12-30): one more try
        if not raw.empty and stocks_behind_index(raw["Close"]):
            time.sleep(60)
            raw = download()
        if raw.empty:
            raise RuntimeError("Yahoo Finance returned no price history.")

        close_frame = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]]
        volume_frame = raw["Volume"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Volume"]]

        close_long = (
            close_frame.reset_index()
            .melt(id_vars="Date", var_name="ticker", value_name="close")
            .rename(columns={"Date": "date"})
        )
        volume_long = (
            volume_frame.reset_index()
            .melt(id_vars="Date", var_name="ticker", value_name="volume")
            .rename(columns={"Date": "date"})
        )
        prices = close_long.merge(volume_long, on=["date", "ticker"], how="left")
        prices["date"] = pd.to_datetime(prices["date"])
        prices["source"] = "Yahoo Finance"
        prices["retrieved_at"] = utc_now_iso()
        prices["as_of_date"] = as_of_date.isoformat()
        prices = prices.dropna(subset=["close"]).sort_values(["ticker", "date"]).reset_index(drop=True)
        prices.to_csv(cache_path, index=False)
        return prices

    def fetch_metadata(self, as_of_date: date, refresh: bool = False) -> pd.DataFrame:
        cache_path = self.cache_dir / f"metadata_{as_of_date.isoformat()}.json"
        if cache_path.exists() and not refresh:
            cached = pd.DataFrame(read_json(cache_path))
            required_columns = {
                "eps_growth_next_year",
                "target_upside",
                "analyst_buy_ratio",
                "next_earnings_date",
                "total_debt",
                "revenue_growth_next_year",
                "enterprise_value",
                "ebitda",
                "book_value",
                "fifty_two_week_low",
                "short_pct_float",
            }
            if required_columns.issubset(cached.columns):
                return cached

        rows = []
        for ticker in self._all_tickers():
            instrument_group = (
                "us_equity"
                if ticker in DEFAULT_US_TICKERS
                else "sector_proxy"
                if ticker in US_SECTOR_PROXIES
                else "europe_index"
            )
            try:
                ticker_obj = yf.Ticker(ticker)
                info = ticker_obj.info
            except Exception:  # noqa: BLE001
                ticker_obj = None
                info = {}
            if instrument_group == "us_equity":
                earnings_estimate = self._extract_earnings_estimate(ticker_obj)
                recommendations = self._extract_recommendations(ticker_obj)
                analyst_targets = self._extract_price_targets(ticker_obj)
                calendar = self._extract_calendar(ticker_obj)
            else:
                earnings_estimate = {}
                recommendations = {}
                analyst_targets = {}
                calendar = {}
            rows.append(
                {
                    "ticker": ticker,
                    "long_name": info.get("longName")
                    or info.get("shortName")
                    or EUROPE_INDICES.get(ticker)
                    or US_SECTOR_PROXIES.get(ticker)
                    or ticker,
                    "sector": info.get("sector"),
                    "industry": info.get("industry"),
                    "currency": info.get("currency"),
                    "exchange": info.get("exchange"),
                    "revenue_growth": info.get("revenueGrowth"),
                    "profit_margins": info.get("profitMargins"),
                    "return_on_equity": info.get("returnOnEquity"),
                    "total_revenue": info.get("totalRevenue"),
                    "net_income_to_common": info.get("netIncomeToCommon"),
                    # implied count covers all share classes (GOOGL A+B+C); sharesOutstanding is one class
                    "shares_outstanding": info.get("impliedSharesOutstanding") or info.get("sharesOutstanding"),
                    "market_cap": info.get("marketCap"),
                    "total_debt": info.get("totalDebt"),
                    "total_cash": info.get("totalCash"),
                    "enterprise_value": info.get("enterpriseValue"),
                    "ebitda": info.get("ebitda"),
                    "book_value": info.get("bookValue"),  # per share
                    # as quoted: traded prices, not the dividend adjusted closes in the price history
                    "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
                    "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
                    "short_pct_float": info.get("shortPercentOfFloat"),
                    "short_ratio": info.get("shortRatio"),  # days to cover
                    "shares_short": info.get("sharesShort"),
                    "shares_short_prior": info.get("sharesShortPriorMonth"),
                    "beta": info.get("beta"),
                    "trailing_pe": info.get("trailingPE"),
                    "forward_pe": info.get("forwardPE"),
                    "instrument_group": instrument_group,
                    "source": "Yahoo Finance",
                    "retrieved_at": utc_now_iso(),
                    "as_of_date": as_of_date.isoformat(),
                    **earnings_estimate,
                    **recommendations,
                    **analyst_targets,
                    **calendar,
                }
            )
            time.sleep(0.1)

        write_json(cache_path, [self._normalize_row(row) for row in rows])
        return pd.DataFrame(rows)

    def fetch_quarterly(self, as_of_date: date, refresh: bool = False) -> pd.DataFrame:
        """Reported quarters per US stock: one row per ticker and quarter end, columns from QUARTERLY_ROWS, plus the
        ticker's trailing 12 months from TTM_ROWS."""
        cols = ["ticker", "period_end", *QUARTERLY_ROWS.values(), *TTM_ROWS.values(), "ttm_through"]
        cache_path = self.cache_dir / f"quarterly_{as_of_date.isoformat()}.csv"
        if cache_path.exists() and not refresh:
            cached = pd.read_csv(cache_path, parse_dates=["period_end"])
            # refetched: a file from before a column was added, or from a pull where Yahoo sent no revenue at all
            if set(cols).issubset(cached.columns) and cached["revenue"].notna().any():
                return cached
        frames, failed = [], False
        for ticker in DEFAULT_US_TICKERS:
            try:
                t = yf.Ticker(ticker)
                q = pd.concat([t.quarterly_income_stmt, t.quarterly_cashflow, t.quarterly_balance_sheet])
                ttm = pd.concat([t.ttm_income_stmt, t.ttm_cashflow], sort=False)
            except Exception:  # noqa: BLE001  a missing statement leaves that ticker's quarters n/a
                failed = True
                continue
            q = q[~q.index.duplicated()]
            total, operating, gross, cost = q.reindex(
                ["Total Revenue", "Operating Revenue", "Gross Profit", "Cost Of Revenue"]).astype(float).to_numpy()
            q = q.reindex(list(QUARTERLY_ROWS)).T.rename(columns=QUARTERLY_ROWS)
            # Yahoo can drop "Total Revenue": gross profit + cost of revenue is the same figure. Banks have neither, so
            # "Operating Revenue" fills what is left, unless any quarter shows it is another measure (META, JEF, LAZ, PJT).
            # ponytail: with nothing to compare it is trusted, right for the banks (BAC, GS, JPM, MS match past totals)
            revenue = np.where(np.isnan(total), gross + cost, total)
            if not (abs(operating - revenue) > 0.001 * abs(revenue)).any():
                revenue = np.where(np.isnan(revenue), operating, revenue)
            q["revenue"] = revenue
            q = q.rename_axis("period_end").reset_index().assign(ticker=ticker)
            if len(ttm.columns) and (pd.Timestamp(as_of_date) - max(ttm.columns)).days <= STALE_DAYS:
                through = max(ttm.columns)  # rows of a statement that ends earlier are NaN here: periods never mix
                last = ttm.loc[~ttm.index.duplicated(), through].reindex(list(TTM_ROWS)).rename(TTM_ROWS)
                q = q.assign(**last, ttm_through=through.strftime("%Y-%m-%d"))
            frames.append(q)
            time.sleep(0.1)
        out = pd.concat(frames, ignore_index=True).reindex(columns=cols) if frames else pd.DataFrame(columns=cols)
        if frames and not failed:  # a partial or empty pull is not cached, so the next run retries
            out.to_csv(cache_path, index=False)
        return out

    def fetch_sentiment(self, as_of_date: date, refresh: bool = False) -> dict[str, Any]:
        """Per US stock: EPS trend and revisions, earnings surprises, the 4 month recommendation counts and 6 month
        insider activity from Yahoo. Each part is n/a on its own when Yahoo has none."""
        cache_path = self.cache_dir / f"sentiment_{as_of_date.isoformat()}.json"
        if cache_path.exists() and not refresh:
            return read_json(cache_path)
        plain = lambda df, **kw: json.loads(df.drop(columns="currency", errors="ignore").to_json(date_format="iso", **kw))

        def part(fn):
            try:
                return fn()
            except Exception:  # noqa: BLE001  a missing table leaves that part n/a
                return None

        out = {}
        for ticker in DEFAULT_US_TICKERS:
            t = yf.Ticker(ticker)
            ins = part(lambda: pd.to_numeric(t.insider_purchases.set_index(t.insider_purchases.columns[0])["Shares"],
                                             errors="coerce"))  # Yahoo mixes <NA> into this column
            out[ticker] = {
                "eps_trend": part(lambda: plain(t.eps_trend, orient="index")),
                "eps_revisions": part(lambda: plain(t.eps_revisions, orient="index")),
                "surprises": part(lambda: [{**r, "quarter": r["quarter"][:10]} for r in plain(
                    t.earnings_history.rename_axis("quarter").reset_index()
                    .rename(columns={"epsActual": "actual", "epsEstimate": "estimate", "surprisePercent": "surprise_pct"})
                    [["quarter", "actual", "estimate", "surprise_pct"]], orient="records")]),
                "recommendations": part(lambda: plain(t.recommendations, orient="records")),
                "insider": part(lambda: json.loads(pd.Series({
                    "purchases": ins.get("Purchases"), "sales": ins.get("Sales"),
                    "net_shares": ins.get("Net Shares Purchased (Sold)"), "held": ins.get("Total Insider Shares Held"),
                }, dtype="Float64").to_json())) if ins is not None else None,  # nullable: <NA> becomes null
            }
            time.sleep(0.1)
        # ponytail: every US stock has an EPS trend, so a pull missing one is treated as failed and not cached
        if all(v["eps_trend"] for v in out.values()):
            write_json(cache_path, out)
        return out

    def build_market_dataset(
        self,
        as_of_date: date,
        refresh: bool = False,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        prices = self.fetch_price_history(as_of_date, refresh=refresh)
        metadata = self.fetch_metadata(as_of_date, refresh=refresh)
        return prices, metadata

    @staticmethod
    def _normalize_row(row: dict[str, Any]) -> dict[str, Any]:
        normalized = {}
        for key, value in row.items():
            if hasattr(value, "item"):
                value = value.item()
            if isinstance(value, (date_type, pd.Timestamp)):
                value = pd.Timestamp(value).date().isoformat()
            normalized[key] = value
        return normalized

    @staticmethod
    def _extract_earnings_estimate(ticker_obj: yf.Ticker | None) -> dict[str, Any]:
        if ticker_obj is None:
            return {}
        try:
            frame = ticker_obj.get_earnings_estimate()
        except Exception:  # noqa: BLE001
            return {}
        if frame is None or frame.empty:
            return {}
        payload: dict[str, Any] = {}
        period_map = {
            "0y": "current_year",
            "+1y": "next_year",
            "0q": "current_quarter",
            "+1q": "next_quarter",
        }
        for period, suffix in period_map.items():
            if period not in frame.index:
                continue
            row = frame.loc[period]
            payload[f"eps_avg_{suffix}"] = row.get("avg")
            payload[f"eps_growth_{suffix}"] = row.get("growth")
            payload[f"eps_analysts_{suffix}"] = row.get("numberOfAnalysts")
        try:
            payload["revenue_growth_next_year"] = ticker_obj.get_revenue_estimate().loc["+1y", "growth"]
        except Exception:  # noqa: BLE001  missing estimate stays n/a
            pass
        return payload

    @staticmethod
    def _extract_recommendations(ticker_obj: yf.Ticker | None) -> dict[str, Any]:
        if ticker_obj is None:
            return {}
        try:
            frame = ticker_obj.get_recommendations_summary()
        except Exception:  # noqa: BLE001
            return {}
        if frame is None or frame.empty:
            return {}
        if "period" not in frame.columns:
            return {}
        indexed = frame.set_index("period")

        def ratios(period: str) -> tuple[float | None, float | None]:
            if period not in indexed.index:
                return None, None
            row = indexed.loc[period]
            total = row[["strongBuy", "buy", "hold", "sell", "strongSell"]].sum()
            if not total:
                return None, None
            buy_ratio = (row["strongBuy"] + row["buy"]) / total
            hold_ratio = row["hold"] / total
            return buy_ratio, hold_ratio

        buy_ratio_0m, hold_ratio_0m = ratios("0m")
        buy_ratio_3m, _ = ratios("-3m")
        return {
            "analyst_buy_ratio": buy_ratio_0m,
            "analyst_hold_ratio": hold_ratio_0m,
            "analyst_buy_ratio_change_3m": (
                buy_ratio_0m - buy_ratio_3m
                if buy_ratio_0m is not None and buy_ratio_3m is not None
                else None
            ),
        }

    @staticmethod
    def _extract_price_targets(ticker_obj: yf.Ticker | None) -> dict[str, Any]:
        if ticker_obj is None:
            return {}
        try:
            payload = ticker_obj.get_analyst_price_targets()
        except Exception:  # noqa: BLE001
            return {}
        if not payload:
            return {}
        current = payload.get("current")
        mean_target = payload.get("mean")
        target_upside = None
        if current and mean_target:
            target_upside = (mean_target / current) - 1
        return {
            "target_current": current,
            "target_mean": mean_target,
            "target_high": payload.get("high"),
            "target_low": payload.get("low"),
            "target_median": payload.get("median"),
            "target_upside": target_upside,
        }

    @staticmethod
    def _extract_calendar(ticker_obj: yf.Ticker | None) -> dict[str, Any]:
        if ticker_obj is None:
            return {}
        try:
            calendar = ticker_obj.calendar
        except Exception:  # noqa: BLE001
            return {}
        if not calendar:
            return {}

        earnings_date = calendar.get("Earnings Date")
        if isinstance(earnings_date, list):
            earnings_date = earnings_date[0] if earnings_date else None
        if isinstance(earnings_date, pd.Timestamp):
            earnings_date = earnings_date.date()

        return {
            "next_earnings_date": earnings_date.isoformat() if isinstance(earnings_date, date_type) else None,
            "calendar_earnings_average": calendar.get("Earnings Average"),
            "calendar_earnings_high": calendar.get("Earnings High"),
            "calendar_earnings_low": calendar.get("Earnings Low"),
            "calendar_revenue_average": calendar.get("Revenue Average"),
            "calendar_revenue_high": calendar.get("Revenue High"),
            "calendar_revenue_low": calendar.get("Revenue Low"),
        }
