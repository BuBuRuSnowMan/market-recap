"""Sector benchmark with NVIDIA taken out: "Semiconductor ETF ex-NVIDIA".

WHY: NVIDIA is ~18% of SMH, so "NVDA vs SMH" partly compares NVDA with itself
and understates how unusual its moves are. If the ETF is a weighted average,

    R_etf = w * R_nvda + (1 - w) * R_rest

so the rest of the basket returned

    R_rest = (R_etf - w * R_nvda) / (1 - w)

where w is NVIDIA's weight at the PREVIOUS close (the weight the day started with).

THE WEIGHT PROBLEM, honestly: no free source has daily historical SMH weights.
Yahoo gives today's holdings only. So:
- Each daily run records today's weight in data/smh_nvda_weight.csv, building a
  true history from now on.
- For earlier days we "drift" the weight with prices: if NVDA beats the ETF, its
  weight grows by the ratio of the two returns. This is exact between index
  rebalances, but SMH's index rebalances quarterly and caps names near 20%, so
  the further back you go, the rougher it gets (think +/- a few weight points
  a year back). For a daily excess-return signal that error is small.
"""
import csv
import os
from datetime import date

import pandas as pd
import yfinance as yf

from recap import config

WEIGHTS_FILE = os.path.join("data", "smh_nvda_weight.csv")
# SMH's index caps single names near 20% at each quarterly rebalance, so a
# drifted weight far above that is an artefact of not knowing the rebalances.
W_MIN, W_MAX = 0.01, 0.25


def ex_stock_return(r_etf: pd.Series, r_stock: pd.Series, w_prev: pd.Series) -> pd.Series:
    """Return of the ETF with the stock removed. Pure function: easy to test and reuse."""
    return (r_etf - w_prev * r_stock) / (1 - w_prev)


def drift_weights(r_stock: pd.Series, r_etf: pd.Series, anchors: pd.Series) -> pd.Series:
    """End-of-day stock weight for every day, drifted by price from known anchor weights.

    Forward from an anchor:  w_t     = w_(t-1) * (1 + r_stock_t) / (1 + r_etf_t)
    Backward before the first anchor: w_(t-1) = w_t * (1 + r_etf_t) / (1 + r_stock_t)
    """
    idx = r_stock.index
    anchors = anchors[(anchors.index >= idx[0]) & (anchors.index <= idx[-1])]
    if anchors.empty:
        raise ValueError("need at least one known weight inside the date range")
    w = pd.Series(float("nan"), index=idx)
    for day, val in anchors.items():
        w.loc[idx[idx.get_indexer([day], method="pad")[0]]] = val

    growth = ((1 + r_stock) / (1 + r_etf)).fillna(1.0)
    first = w.first_valid_index()
    pos0 = idx.get_loc(first)
    for i in range(pos0 + 1, len(idx)):          # forward
        if pd.isna(w.iloc[i]):
            w.iloc[i] = w.iloc[i - 1] * growth.iloc[i]
    for i in range(pos0, 0, -1):                 # backward
        w.iloc[i - 1] = w.iloc[i] / growth.iloc[i]
    return w.clip(W_MIN, W_MAX)


def live_weight() -> float | None:
    """Today's NVDA weight in SMH from Yahoo's holdings list (None if unavailable)."""
    try:
        holdings = yf.Ticker(config.SECTOR_ETF).funds_data.top_holdings
        w = float(holdings.loc[config.TICKER, "Holding Percent"])
    except Exception:
        return None
    # Yahoo sometimes answers with an empty or NaN value instead of failing;
    # treat anything that isn't a plausible weight as "unavailable".
    return w if W_MIN <= w <= W_MAX * 2 else None


def recorded_weights() -> pd.Series:
    if not os.path.exists(WEIGHTS_FILE):
        return pd.Series(dtype=float)
    df = pd.read_csv(WEIGHTS_FILE, parse_dates=["date"], index_col="date")
    return df["weight"].sort_index()


def record_weight(day: date, weight: float) -> None:
    """Append today's weight so the history becomes real data over time."""
    os.makedirs(os.path.dirname(WEIGHTS_FILE), exist_ok=True)
    existing = recorded_weights()
    if pd.Timestamp(day) in existing.index:
        return
    new_file = not os.path.exists(WEIGHTS_FILE)
    with open(WEIGHTS_FILE, "a", newline="") as fh:
        writer = csv.writer(fh)
        if new_file:
            writer.writerow(["date", "weight"])
        writer.writerow([day.isoformat(), f"{weight:.6f}"])


def add_ex_benchmark(closes: pd.DataFrame, returns: pd.DataFrame,
                     record: bool = False, with_weights: bool = False):
    """Add a SECTOR_BENCHMARK column (returns, and a synthetic price for the chart)."""
    t, etf, name = config.TICKER, config.SECTOR_ETF, config.SECTOR_BENCHMARK
    anchors = recorded_weights().dropna()
    live = live_weight()
    if live is not None:
        last_day = returns.index[-1]
        anchors.loc[last_day] = live  # Yahoo's holdings are as of roughly the latest close
        anchors = anchors.sort_index()
        if record:
            record_weight(last_day.date(), live)
    if anchors.empty:
        raise RuntimeError("no SMH weight available: Yahoo holdings failed and no recorded history")

    # Returns since the last day WITH a price. Same as the daily return when no
    # session is missing; across a data gap it spans the gap. Used only for the
    # weight drift and the chart line, which must not lose the gap's move. The
    # REPORTED daily return stays n/a across a gap.
    px = closes[[t, etf]]
    span = px / px.ffill().shift(1) - 1
    w_end = drift_weights(span[t], span[etf], anchors)
    returns = returns.copy()
    returns[name] = ex_stock_return(returns[etf], returns[t], w_end.shift(1))
    closes = closes.copy()
    ex_span = ex_stock_return(span[etf], span[t], w_end.shift(1))
    level = closes[etf].iloc[0] * (1 + ex_span.fillna(0)).cumprod()
    closes[name] = level.where(px.notna().all(axis=1))  # a gap shows as a break
    if with_weights:  # end-of-day NVDA weight, for the overnight/intraday split
        return closes, returns, w_end
    return closes, returns
