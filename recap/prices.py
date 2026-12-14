"""Daily prices and returns from Yahoo Finance.

WHY yfinance: free, no key, decades of history. It is unofficial (it reads
Yahoo's website API), so if it ever breaks, this is the only file to change.
"""
import time

import pandas as pd
import yfinance as yf

from recap import config

RETRIES = 2        # extra single-ticker attempts when Yahoo drops a ticker
RETRY_PAUSE = 5    # seconds between attempts (Yahoo rate-limits bursts)


def _download(tickers, start, end, downloader=None):
    """One yfinance call, then re-fetch any ticker Yahoo silently dropped.

    WHY: when Yahoo rate-limits (HTTP 429), a multi-ticker download can come
    back with one ticker entirely empty, and the report then says "n/a" for it.
    Asking again for just that ticker, after a short pause, usually works.
    """
    get = downloader or (lambda t: yf.download(t, start=start, end=end, auto_adjust=True,
                                               progress=False, group_by="column"))
    data = get(tickers)
    if data.empty:
        raise RuntimeError("Yahoo Finance returned no price data")
    for attempt in range(RETRIES):
        missing = [t for t in tickers if t not in data["Close"] or data["Close"][t].isna().all()]
        if not missing:
            break
        time.sleep(RETRY_PAUSE if downloader is None else 0)
        again = get(missing)
        if again.empty:
            continue
        for field in ("Open", "Close", "Volume"):
            for t in missing:
                if t in again[field] and not again[field][t].isna().all():
                    data[(field, t)] = again[field][t]
    return data


def load_prices(start: str, end: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(closes + volume, opens), both adjusted, from ONE download.

    Opens are adjusted the same way as closes, so overnight and intraday
    returns compound exactly to the close-to-close return.
    """
    tickers = [config.TICKER, *config.BENCHMARKS]
    data = _download(tickers, start, end)
    closes = data["Close"][tickers].dropna(how="all")
    volume = data["Volume"][config.TICKER].rename("volume")
    opens = data["Open"][tickers].reindex(closes.index)
    return closes.join(volume), opens


def load_closes(start: str, end: str | None = None) -> pd.DataFrame:
    """Adjusted closes for NVDA and the benchmarks, one column per ticker.

    auto_adjust=True folds splits and dividends into history. Without it a stock
    split would look like a -90% crash on the chart and wreck the return maths.
    """
    tickers = [config.TICKER, *config.BENCHMARKS]
    data = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)
    if data.empty:
        raise RuntimeError("Yahoo Finance returned no price data")
    closes = data["Close"][tickers].dropna(how="all")
    volume = data["Volume"][config.TICKER].rename("volume")
    return closes.join(volume)


def daily_returns(closes: pd.DataFrame) -> pd.DataFrame:
    """Simple daily % returns (0.03 = +3%) for every price column."""
    price_cols = [c for c in closes.columns if c != "volume"]
    return closes[price_cols].pct_change()
