"""
calls.py: the house rating (a rank within the universe) and calls.csv, the append only log of daily calls.
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# goes into every house row: raise it when a change to the valuation or the rating rule moves the calls
MODEL_VERSION = "1"
OVERWEIGHT, EQUAL_WEIGHT, UNDERWEIGHT, NOT_RATED = "Overweight", "Equal weight", "Underweight", "Not rated"
COLUMNS = ["price_date", "ticker", "source", "recorded_at", "model_version", "price", "value", "bear", "bull",
           "expected_return_pct", "rank", "rating", "cost_of_equity_pct", "wacc_pct", "growth_pct", "ebit_usd_b",
           "ebit_basis", "eps_next_year"]
# with fewer names valued the thirds rank a remnant (5 banks when operating profit is missing), not the universe
MIN_RATED = 17
KEY = ("price_date", "ticker", "source")


def expected_return(value: float, cost_of_equity: float, price: float) -> float:
    """12 month return, dividends included, if the price reaches our value: value grows at the cost of equity."""
    return value * (1 + cost_of_equity) / price - 1


def house_ratings(returns: Dict[str, float], last: Dict[str, str]) -> Dict[str, Tuple[int, str]]:
    """{ticker: (rank, rating)}: top third Overweight, bottom third Underweight. A name with an earlier rating
    changes only when its rank is more than one place past the cutoff, so small moves do not flip it."""
    third = round(len(returns) / 3)
    level = {OVERWEIGHT: 0, EQUAL_WEIGHT: 1, UNDERWEIGHT: 2}
    out = {}
    for rank, ticker in enumerate(sorted(returns, key=lambda t: (-returns[t], t)), start=1):
        now = level.get(last.get(ticker))
        # each cutoff moves one place away from the side the name is on
        shift = lambda cutoff: 0 if now is None else 1 if now <= cutoff else -1
        out[ticker] = (rank, OVERWEIGHT if rank <= third + shift(0)
                       else EQUAL_WEIGHT if rank <= len(returns) - third + shift(1) else UNDERWEIGHT)
    return out


def read_calls(path: Path) -> List[Dict[str, str]]:
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            raise ValueError(f"{path} does not have the call log columns: {reader.fieldnames}")
        return list(reader)


def logged_names(path: Path) -> Tuple[Optional[str], List[str]]:
    """The oldest price date and every ticker in the log: the price fetch needs both to score every call, also for a
    name that has left the universe. Without it the scorecard would forget exactly the names that were dropped."""
    rows = read_calls(path)
    return min((r["price_date"] for r in rows), default=None), sorted({r["ticker"] for r in rows})


def last_house_ratings(path: Path) -> Dict[str, str]:
    """Each name's newest house rating. A day without a value ("Not rated") does not erase the one before it."""
    rows = [r for r in read_calls(path) if r["source"] == "house" and r["rating"] != NOT_RATED]
    return {r["ticker"]: r["rating"] for r in sorted(rows, key=lambda r: r["price_date"])}


def street_rating(target: Optional[float], price: float) -> str:
    """The Street's rating, not ours: a label for the mean target's gap to the price, with 10% bands."""
    upside = target / price - 1 if target else None
    return "N/A" if upside is None else "BUY" if upside > 0.10 else "SELL" if upside < -0.10 else "HOLD"


def house_calls_complete(data: Dict) -> bool:
    """False when too little data loaded to log our calls for good: too few names valued, or no live 10Y rate."""
    return data["rates"]["dcf_rf_source"] != "default" and all(d["house"]["of"] >= MIN_RATED for d in data["tickers"].values())


def _shared(ticker: str, d: Dict, recorded_at: str) -> Dict:
    return {"price_date": d["price_history"][-1]["date"], "ticker": ticker, "recorded_at": recorded_at, "price": d["price"],
            "eps_next_year": d["financials"]["eps_next_yr"]}


def house_row(ticker: str, d: Dict, recorded_at: str) -> Dict:
    """Our call on one name in the log's columns, from its dashboard block."""
    h, dcf, ri = d["house"], d["dcf"], d["residual_income"] or {}
    return {**_shared(ticker, d, recorded_at), "source": "house", "model_version": MODEL_VERSION, "value": h["value"],
            "bear": h["bear"], "bull": h["bull"], "expected_return_pct": h["expected_return"],
            "rank": h["rank"], "rating": h["rating"], "cost_of_equity_pct": h["cost_of_equity"],
            "wacc_pct": dcf["wacc"], "growth_pct": ri.get("growth", dcf["growth"]),
            "ebit_usd_b": dcf["ebit_b"], "ebit_basis": dcf["ebit_basis"]}


def street_row(ticker: str, d: Dict, recorded_at: str) -> Dict:
    """The Street's label and mean target on one name in the log's columns."""
    return {**_shared(ticker, d, recorded_at), "source": "street", "value": d["price_target"],
            "rating": NOT_RATED if d["rating"] == "N/A" else d["rating"]}


def call_rows(data: Dict) -> List[Dict]:
    """One house and one street row per name, from the dashboard data; street rows only when house_calls_complete
    is False. Only names whose last close is on the date
    most names share: Yahoo drops single days per series, and those names would log an old price as new."""
    closes = {t: d["price_history"][-1]["date"] for t, d in data["tickers"].items()}
    count = Counter(closes.values())
    session = max(count, key=lambda day: (count[day], day), default=None)
    rows, log_house = [], house_calls_complete(data)
    for t, d in data["tickers"].items():
        if closes[t] != session:
            continue
        if log_house:
            rows.append(house_row(t, d, data["generated_at"]))
        rows.append(street_row(t, d, data["generated_at"]))
    return rows


def append_calls(path: Path, rows: List[Dict]) -> int:
    """Add the rows whose (price date, ticker, source) is not logged yet and return how many. The file is only ever
    opened for appending: a logged call never changes."""
    path = Path(path)
    seen = {tuple(r[k] for k in KEY) for r in read_calls(path)}
    new = [r for r in rows if tuple(r[k] for k in KEY) not in seen]
    text = path.read_bytes() if path.exists() else b""
    with open(path, "a", newline="", encoding="utf-8") as f:
        if text and not text.endswith(b"\n"):
            f.write("\n")
        writer = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        if not text:
            writer.writeheader()
        writer.writerows(new)
    return len(new)
