"""Extra yardsticks for "how unusual was today's move?" (Stage 1, no network).

WHY these four:
- vs the S&P 500 (SPY): separates "Nvidia-specific" from "whole market moved".
- Beta-adjusted excess: Nvidia usually moves MORE than its sector (beta > 1).
  A plain difference would call a normal high-beta day "underperformance";
  subtracting beta x sector return removes that mechanical part.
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


def move_metrics(returns: pd.DataFrame, volume: pd.Series,
                 ticker: str = config.TICKER,
                 sector: str = config.SECTOR_BENCHMARK,
                 market: str = "SPY") -> pd.DataFrame:
    """One row per day: excess vs the market, beta, beta-adjusted excess, volume stats."""
    r, s = returns[ticker], returns[sector]
    out = pd.DataFrame(index=returns.index)
    out["excess_market"] = r - returns[market]
    # beta = cov(stock, sector) / var(sector), estimated on the previous 60 days.
    cov = r.rolling(BETA_WINDOW, min_periods=BETA_WINDOW // 2).cov(s)
    var = s.rolling(BETA_WINDOW, min_periods=BETA_WINDOW // 2).var()
    out["beta"] = (cov / var).shift(1)
    out["beta_excess"] = r - out["beta"] * s
    v = volume.reindex(returns.index)
    mean = v.rolling(VOLUME_WINDOW, min_periods=VOLUME_WINDOW // 2).mean().shift(1)
    std = v.rolling(VOLUME_WINDOW, min_periods=VOLUME_WINDOW // 2).std().shift(1)
    out["rel_volume"] = v / mean
    out["volume_z"] = (v - mean) / std
    out["unusual_volume"] = out["volume_z"] > VOLUME_Z
    return out
