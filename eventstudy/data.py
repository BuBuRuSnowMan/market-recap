"""Daily prices and volumes for any list of tickers, sized for an event study.

WHY a separate loader from recap/prices.py: the recap needs one stock and three
benchmarks; an event study needs twenty tickers and roughly a year of history
BEFORE the event (to learn each stock's normal behaviour). Same source, Yahoo
Finance via yfinance, so the two agree on every price.
"""
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd
import yfinance as yf


@dataclass
class PriceData:
    closes: pd.DataFrame   # adjusted close, one column per ticker
    volumes: pd.DataFrame  # shares traded, one column per ticker

    def returns(self) -> pd.DataFrame:
        """Simple daily returns (0.03 = +3%)."""
        return self.closes.pct_change(fill_method=None)


def load_prices(tickers: list[str], start: str | date, end: str | date | None = None) -> PriceData:
    """Adjusted closes and volumes. `end` is exclusive, as in yfinance.

    auto_adjust=True folds splits and dividends into the history; without it a
    10-for-1 split shows up as a -90% "abnormal return".
    """
    tickers = list(dict.fromkeys(tickers))  # drop duplicates, keep order
    data = yf.download(tickers, start=str(start), end=None if end is None else str(end),
                       auto_adjust=True, progress=False)
    if data.empty:
        raise RuntimeError(f"Yahoo Finance returned no data for {tickers}")
    closes = data["Close"].reindex(columns=tickers)
    volumes = data["Volume"].reindex(columns=tickers)
    missing = [t for t in tickers if closes[t].isna().all()]
    if missing:
        print(f"Warning: no prices for {missing} (delisted, renamed or not yet listed?)")
    keep = closes.notna().any(axis=1)  # drop dates where no ticker traded
    return PriceData(closes[keep], volumes[keep])


def load_for_event(tickers: list[str], event_date: str | date,
                   estimation_start: int = -250, window_end: int = 5) -> PriceData:
    """Fetch just enough history to cover the estimation and event windows.

    Trading days are ~5/7 of calendar days, plus holidays, so we pad generously:
    asking Yahoo for a few extra weeks costs nothing; too few rows breaks the model.
    """
    event = pd.Timestamp(event_date).date()
    start = event - timedelta(days=int(abs(estimation_start) * 7 / 5) + 30)
    end = event + timedelta(days=int(window_end * 7 / 5) + 10)
    return load_prices(tickers, start, end)
