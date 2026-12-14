import numpy as np
import pandas as pd

from recap import prices


def _frame(tickers, empty=()):
    idx = pd.bdate_range("2026-12-01", periods=3)
    cols = pd.MultiIndex.from_product([["Open", "Close", "Volume"], tickers])
    data = pd.DataFrame(1.0, index=idx, columns=cols)
    for t in empty:
        data.loc[:, (slice(None), t)] = np.nan
    return data


def test_a_ticker_yahoo_dropped_is_fetched_again():
    calls = []

    def fake(tickers):
        calls.append(list(tickers))
        # first call: SPY comes back empty (rate limit); the retry returns it
        return _frame(tickers, empty=("SPY",) if len(calls) == 1 else ())

    data = prices._download(["NVDA", "SPY", "SMH"], "2026-12-01", None, downloader=fake)
    assert calls == [["NVDA", "SPY", "SMH"], ["SPY"]]
    assert not data["Close"]["SPY"].isna().any()


def test_no_retry_when_nothing_is_missing():
    calls = []

    def fake(tickers):
        calls.append(list(tickers))
        return _frame(tickers)

    prices._download(["NVDA", "SPY"], "2026-12-01", None, downloader=fake)
    assert len(calls) == 1


def test_gives_up_after_the_retries_and_leaves_the_gap():
    calls = []

    def fake(tickers):
        calls.append(list(tickers))
        return _frame(tickers, empty=("SPY",))

    data = prices._download(["NVDA", "SPY"], "2026-12-01", None, downloader=fake)
    assert len(calls) == 1 + prices.RETRIES
    assert data["Close"]["SPY"].isna().all()   # shown as n/a, never invented
