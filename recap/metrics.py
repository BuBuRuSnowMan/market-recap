"""Extra yardsticks for "how unusual was today's move?" (Stage 1, no network).

WHY these four:
- vs the S&P 500 (SPY): separates "Nvidia-specific" from "whole market moved".
- Beta-adjusted excess, vs the sector AND vs the market (BuBa, 14 Dec):
  Nvidia often moves more (or less) than its benchmark. A plain difference
  would call a normal high-beta day "underperformance"; subtracting
  beta x benchmark return removes that mechanical part.
- Relative volume: a move on heavy volume is more likely news-driven.
- Unusual volume: volume more than 2 standard deviations above its 20-day mean.

Every rolling statistic uses PAST days only (shift(1)): today's own move must
not inflate its own yardstick (no look-ahead).
"""
import pandas as pd

from recap import config

BETA_WINDOW = 60       # trading days for the beta estimate
VOLUME_WINDOW = 20     # trading days for the volume baseline
VOLUME_Z = 2.0         # "unusual" volume: more than this many std devs above the mean


def _beta(stock: pd.Series, bench: pd.Series) -> pd.Series:
    """cov(stock, bench) / var(bench) over the previous 60 days (today excluded)."""
    cov = stock.rolling(BETA_WINDOW, min_periods=BETA_WINDOW // 2).cov(bench)
    var = bench.rolling(BETA_WINDOW, min_periods=BETA_WINDOW // 2).var()
    return (cov / var).shift(1)


def move_metrics(returns: pd.DataFrame, volume: pd.Series,
                 ticker: str = config.TICKER,
                 sector: str = config.SECTOR_BENCHMARK,
                 market: str = "SPY") -> pd.DataFrame:
    """One row per day: excess vs the market, beta, beta-adjusted excess, volume stats."""
    r, s = returns[ticker], returns[sector]
    out = pd.DataFrame(index=returns.index)
    m = returns[market]
    out["excess_market"] = r - m
    out["beta"] = _beta(r, s)                    # sector beta (vs SMH ex-NVDA)
    out["beta_excess"] = r - out["beta"] * s
    out["beta_market"] = _beta(r, m)             # market beta (vs the S&P 500)
    out["beta_excess_market"] = r - out["beta_market"] * m
    v = volume.reindex(returns.index)
    mean = v.rolling(VOLUME_WINDOW, min_periods=VOLUME_WINDOW // 2).mean().shift(1)
    std = v.rolling(VOLUME_WINDOW, min_periods=VOLUME_WINDOW // 2).std().shift(1)
    out["rel_volume"] = v / mean
    out["volume_z"] = (v - mean) / std
    out["unusual_volume"] = out["volume_z"] > VOLUME_Z
    return out
