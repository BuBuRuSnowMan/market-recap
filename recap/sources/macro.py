"""Macro context.

- 10-year Treasury yield change: Cboe's ^TNX index via Yahoo, same day.
  WHY not FRED: FRED publishes the 10y a day late, so the evening run never saw
  today's move. A backtest that works and a live run that silently doesn't is
  the worst kind of bug, because nothing looks broken.
- CPI release and FOMC decision days: from the FRED API, needs a free key
  (https://fredaccount.stlouisfed.org). Skipped quietly without one.
"""
from datetime import datetime, time, timedelta

import pandas as pd
import yfinance as yf

from recap import config
from recap.models import NewsItem, SourceResult
from recap.sources import _http

NAME = "Macro (10y yield, FRED calendar)"
TEN_YEAR = "^TNX"  # Cboe 10-year Treasury yield index, quoted in percent
API = "https://api.stlouisfed.org/fred"
BIG_YIELD_MOVE_BP = 7  # a 7bp+ daily move in the 10y is large enough to hit tech stocks

# FRED names, and the New York time each is released.
RELEASES = {"Consumer Price Index": time(8, 30), "FOMC Press Release": time(14, 0)}


def ten_year_yield(start: datetime, end: datetime) -> pd.Series:
    first = (start - timedelta(days=10)).date().isoformat()
    last = (end + timedelta(days=1)).date().isoformat()
    data = yf.download(TEN_YEAR, start=first, end=last, auto_adjust=False, progress=False)
    return data["Close"][TEN_YEAR].dropna()


def _release_days(start: datetime, end: datetime) -> list[NewsItem]:
    base = {"api_key": config.FRED_API_KEY, "file_type": "json"}
    releases = _http.get(f"{API}/releases", params={**base, "limit": 1000}).json()["releases"]
    items = []
    for rel in releases:
        if rel["name"] not in RELEASES:
            continue
        dates = _http.get(f"{API}/release/dates", params={
            **base, "release_id": rel["id"],
            "realtime_start": (start - timedelta(days=1)).date().isoformat(),
            "realtime_end": end.date().isoformat(),
            "include_release_dates_with_no_data": "true"}).json()["release_dates"]
        for d in dates:
            when = datetime.combine(datetime.fromisoformat(d["date"]).date(),
                                    RELEASES[rel["name"]], tzinfo=config.MARKET_TZ)
            if start <= when < end:
                items.append(NewsItem(when, NAME, f"Macro event: {rel['name']} released",
                                      category="macro"))
    return items


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    errors = []
    try:
        y = ten_year_yield(start, end)
        if len(y) >= 2 and y.index[-1].date() == end.astimezone(config.MARKET_TZ).date():
            change_bp = (y.iloc[-1] - y.iloc[-2]) * 100
            if abs(change_bp) >= BIG_YIELD_MOVE_BP:
                direction = "jumped" if change_bp > 0 else "fell"
                # Stamp just before the close: the window end is exclusive.
                result.items.append(NewsItem(end - timedelta(minutes=1), NAME, f"10-year Treasury yield {direction} "
                                             f"{abs(change_bp):.0f}bp to {y.iloc[-1]:.2f}%",
                                             category="macro"))
    except Exception as exc:
        errors.append(f"10y yield: {exc}")

    if config.FRED_API_KEY:
        try:
            result.items += _release_days(start, end)
        except Exception as exc:
            errors.append(f"release calendar: {str(exc).replace(config.FRED_API_KEY, '***')}")
    else:
        errors.append("CPI/FOMC calendar skipped: set FRED_API_KEY to enable")
    result.error = "; ".join(errors)
    return result
