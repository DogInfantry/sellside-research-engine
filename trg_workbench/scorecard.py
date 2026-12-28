"""
scorecard.py: how the logged calls did. The rules are fixed so that the page cannot flatter us:

- A call counts from the first New York close after `recorded_at`, never from its price date.
- It stands until the next call for the same name reaches its own first later close.
- Returns come from one current price series, never from the logged prices, which are dividend adjusted as of their day.
- No hit rate before MIN_WINDOWS back to back windows: until then `wins` is None, so nothing downstream can show one.
"""
from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

from trg_workbench.calls import EQUAL_WEIGHT, NOT_RATED, OVERWEIGHT, UNDERWEIGHT

WINDOW, MIN_WINDOWS = 21, 12  # sessions in a window, and how many of them before the page may judge (about a year)
VALUE_MOVE = 0.05  # our value shifts a little every day: only a move this large since the last mark gets a new one
# best basket first, worst last; the headline is the best rating's basket less the worst that is in use
BASKETS = {"house": ([OVERWEIGHT, EQUAL_WEIGHT, UNDERWEIGHT], (OVERWEIGHT, UNDERWEIGHT)),
           "street": (["BUY", "HOLD", "SELL"], ("BUY", "HOLD"))}


def _number(x) -> Optional[float]:
    return None if x in ("", None) or pd.isna(x) else float(x)


def _round(x) -> Optional[float]:
    return None if x is None or pd.isna(x) else round(float(x) * 100, 2)


def _by_time(calls: List[Dict], source: str, ticker: Optional[str] = None) -> List[Dict]:
    rows = [c for c in calls if c["source"] == source and ticker in (None, c["ticker"])]
    return sorted(rows, key=lambda c: (pd.Timestamp(c["recorded_at"]), c["price_date"]))


def first_close_after(recorded_at: str, sessions: pd.DatetimeIndex) -> Optional[pd.Timestamp]:
    """The first session whose close came after the call was recorded, in New York time; None when there is none yet."""
    t = pd.Timestamp(recorded_at).tz_convert("America/New_York").tz_localize(None)
    day = t.normalize()
    # 13:00 closes: July 3, Christmas Eve and the day after Thanksgiving. At 16:00 a call could count from a close it knew
    half = (day.month, day.day) in ((7, 3), (12, 24)) or (day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29)
    in_time = t < day + pd.Timedelta(hours=13 if half else 16)
    i = sessions.searchsorted(day, side="left" if in_time else "right")
    return sessions[i] if i < len(sessions) else None


def scorecard(calls: List[Dict], px: pd.DataFrame, market: Optional[pd.Series], source: str) -> Optional[Dict]:
    """Baskets by rating, equal weighted every day, against all rated names and the market. `px`: closes, one column
    per stock. A name without a close on both ends of a day is left out for that day (`left_out` counts those).
    None when the log has no rated call from this source."""
    names, (top, bottom) = BASKETS[source]
    calls = _by_time(calls, source)
    rated = [c for c in calls if c["rating"] in names]
    if not rated:
        return None
    # Yahoo can drop a day for most names at once: that is no session, and everybody's return spans it alike
    px = px[px.notna().mean(axis=1) >= 0.5].sort_index()

    active = pd.DataFrame(index=px.index, columns=sorted({c["ticker"] for c in calls}), dtype=object)
    for c in calls:
        day = first_close_after(c["recorded_at"], px.index)
        if day is not None:
            active.at[day, c["ticker"]] = c["rating"]  # in the order recorded: the last one before a close wins
    active = active.ffill()
    counted = active.isin(names).any(axis=1)
    start = counted.idxmax() if counted.any() else None
    out = {"first_call": rated[0]["recorded_at"], "start": start and start.strftime("%Y-%m-%d"),
           "cut_short": len(px) > 0 and rated[0]["price_date"] < px.index[0].strftime("%Y-%m-%d"),
           "sessions": 0, "windows": 0, "windows_needed": MIN_WINDOWS, "window_sessions": WINDOW, "wins": None,
           "top": top, "bottom": bottom, "spread": None, "all": None, "market": None, "left_out": 0, "series": None,
           "baskets": [{"name": b, "names": int((active.iloc[-1] == b).sum()) if start is not None else 0,
                        "ret": None, "vs_all": None, "days": 0} for b in names]}
    if start is None or start == px.index[-1]:
        return out

    held = active.shift(1).loc[start:].iloc[1:]  # a day's return belongs to the rating that stood at the close before it
    daily = px.reindex(columns=held.columns).pct_change(fill_method=None).loc[held.index]
    ret = pd.DataFrame({b: daily.where(held == b).mean(axis=1) for b in names})
    ret["all"] = daily.where(held.isin(names)).mean(axis=1)
    # days without a return are skipped, `days` says how many there were; none at all is no return, not 0%
    total = lambda s: (1 + s).prod() - 1 if s.notna().any() else None
    both = ret[[top, bottom]]
    # a window counts only when both baskets have a return on every day of it
    windows = [w for i in range(len(both) // WINDOW) if (w := both.iloc[i * WINDOW:(i + 1) * WINDOW]).notna().all(axis=None)]
    shared = both.dropna()

    def line(s: pd.Series) -> List[Optional[float]]:
        """0 at the close before the first return, then the running total."""
        if not s.notna().any():
            return [None] * (len(s) + 1)
        first = s.index.get_loc(s.first_valid_index())
        return [None] * first + [0.0] + [_round(v) for v in (1 + s.fillna(0)).cumprod().iloc[first:] - 1]

    dates = [start, *held.index]
    series = {"dates": [d.strftime("%Y-%m-%d") for d in dates], **{b: line(ret[b]) for b in ret}}
    if market is not None:
        level = market.reindex(dates)
        series["market"] = [_round(v) for v in level / level.iloc[0] - 1]  # exact dates: no close, no value
        out["market"] = series["market"][-1]
    for b in out["baskets"]:
        r = ret[b["name"]]
        b["days"], b["ret"] = int(r.notna().sum()), _round(total(r))
        if b["days"]:  # against all rated names on the same days
            b["vs_all"] = _round(total(r) - total(ret["all"][r.notna()]))
    out.update(sessions=len(held), windows=len(windows), all=_round(total(ret["all"])), series=series,
               spread=_round(total(shared[top]) - total(shared[bottom])) if len(shared) else None,
               left_out=int((held.isin(names) & daily.isna()).sum().sum()),
               wins=sum(bool(total(w[top]) > total(w[bottom])) for w in windows) if len(windows) >= MIN_WINDOWS else None)
    return out


def rating_marks(calls: List[Dict], ticker: str, px: pd.Series) -> List[Dict]:
    """Our first call, rating changes and value moves of VALUE_MOVE or more, each at the close it counts from.
    A call without a later close yet has no mark."""
    px, out = px.dropna().sort_index(), []
    # several calls can wait for the same close (a weekend): only the last of them ever counts
    by_day = {first_close_after(c["recorded_at"], px.index): c for c in _by_time(calls, "house", ticker)}
    for day, c in by_day.items():
        value, last = _number(c["value"]), out[-1] if out else None
        if day is None or (last is None and c["rating"] == NOT_RATED):
            continue
        moved = value and last and last["value"] and abs(value / last["value"] - 1) >= VALUE_MOVE
        change = "first" if last is None else "rating" if c["rating"] != last["rating"] else "value" if moved else None
        if change:
            out.append({"date": day.strftime("%Y-%m-%d"), "price": round(float(px[day]), 2), "rating": c["rating"],
                        "value": value, "change": change})
    return out


def what_changed(calls: List[Dict], now: Dict, px: pd.Series) -> Optional[Dict]:
    """`now`, a house row in the log's format, against the last house call for another price date. `notes` come first:
    a new model version or profit source means the change is about method or data, not the company."""
    old = [c for c in _by_time(calls, "house", now["ticker"]) if c["price_date"] < now["price_date"]]
    if not old:
        return None
    old = max(old, key=lambda c: c["price_date"])
    pair = lambda col: {"from": _number(old[col]), "to": _number(now[col])}
    close = lambda day: None if pd.isna(p := px.get(pd.Timestamp(day))) else round(float(p), 2)
    return {
        "since": old["price_date"],
        "notes": [{"what": what, "from": old[col], "to": now[col]} for what, col in
                  (("model", "model_version"), ("source", "ebit_basis")) if old[col] and now[col] and old[col] != now[col]],
        "rows": {"rating": {"from": old["rating"], "to": now["rating"]}, "rank": pair("rank"), "value": pair("value"),
                 # both closes from today's series: the logged one is dividend adjusted as of its own day
                 "price": {"from": close(old["price_date"]), "to": close(now["price_date"])},
                 "growth": pair("growth_pct"),
                 "rate": pair("wacc_pct" if now["wacc_pct"] not in ("", None) else "cost_of_equity_pct"),
                 "ebit": pair("ebit_usd_b")}}


def last_street_change(calls: List[Dict], now: Dict) -> Optional[Dict]:
    """The newest change of the Street label, by the price date it first showed on. None when it never changed.
    `now` is today's street row, which is logged only after the export."""
    rows = sorted(_by_time(calls, "street", now["ticker"]), key=lambda c: c["price_date"])
    if not rows or now["price_date"] > rows[-1]["price_date"]:
        rows.append(now)
    rows = [c for c in rows if c["rating"] != NOT_RATED]
    changes = [{"date": b["price_date"], "from": a["rating"], "to": b["rating"]}
               for a, b in zip(rows, rows[1:]) if a["rating"] != b["rating"]]
    return changes[-1] if changes else None
