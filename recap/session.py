"""Where did the day's move happen: overnight or during the session?

    close-to-close = (1 + overnight) * (1 + intraday) - 1
    overnight      = today's open / yesterday's close - 1   (news after the close,
                     pre-market, Asia and Europe trading)
    intraday       = today's close / today's open - 1       (the US session itself)

WHY it matters: news released after the close (earnings, filings) shows up in
the overnight gap; a move built during the session points to news or flows
while the US market was open. The split tells you where to look for the cause.

The ex-NVIDIA benchmark is split the same way. NVIDIA's weight in SMH drifts
between yesterday's close and today's open, so the intraday leg uses the
weight at the open:  w_open = w * (1 + overnight_nvda) / (1 + overnight_smh).
With that, the two legs compound exactly to the close-to-close ex-NVIDIA return.
"""
import pandas as pd

from recap import config
from recap.benchmark import ex_stock_return

COLUMNS = ["Overnight", "Intraday", "Close to close"]


def split_returns(closes: pd.DataFrame, opens: pd.DataFrame, day: pd.Timestamp,
                  prev: pd.Timestamp, w_prev: float,
                  weights: pd.Series | None = None) -> pd.DataFrame:
    """Rows NVDA, SMH ex-NVDA, Excess; columns overnight, intraday, close to close."""
    t, etf = config.TICKER, config.SECTOR_ETF
    on = opens.loc[day, [t, etf]] / closes.loc[prev, [t, etf]] - 1
    intra = closes.loc[day, [t, etf]] / opens.loc[day, [t, etf]] - 1
    cc = closes.loc[day, [t, etf]] / closes.loc[prev, [t, etf]] - 1

    # The weight at the open drifts from the last close we HAVE. Normally that
    # is prev; if prev's prices are missing (a data gap), it is an earlier
    # session, so the intraday leg stays measurable while overnight is n/a.
    have = closes.loc[:prev, [t, etf]].dropna()
    ref = have.index[-1] if len(have) else prev
    w_ref = w_prev if ref == prev or weights is None else weights.loc[ref]
    w_open = w_ref * (opens.loc[day, t] / closes.loc[ref, t]) / (opens.loc[day, etf] / closes.loc[ref, etf])
    bench = [ex_stock_return(on[etf], on[t], w_prev),
             ex_stock_return(intra[etf], intra[t], w_open),
             ex_stock_return(cc[etf], cc[t], w_prev)]
    stock = [on[t], intra[t], cc[t]]
    return pd.DataFrame([stock, bench, [s - b for s, b in zip(stock, bench)]],
                        index=[t, config.SECTOR_BENCHMARK, "Excess"], columns=COLUMNS)
