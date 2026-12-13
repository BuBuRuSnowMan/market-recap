"""Daily prices and returns from Yahoo Finance.

WHY yfinance: free, no key, decades of history. It is unofficial (it reads
Yahoo's website API), so if it ever breaks, this is the only file to change.
"""
import pandas as pd
import yfinance as yf

from recap import config


def load_prices(start: str, end: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(closes + volume, opens), both adjusted, from ONE download.

    Opens are adjusted the same way as closes, so overnight and intraday
    returns compound exactly to the close-to-close return.
    """
    tickers = [config.TICKER, *config.BENCHMARKS]
    data = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)
    if data.empty:
        raise RuntimeError("Yahoo Finance returned no price data")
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
