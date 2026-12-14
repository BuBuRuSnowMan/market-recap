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

Betas are WINSORISED (BuBa, 14 Dec): one extreme day (e.g. +31.5% on 23 Nov)
dominates a 60-day covariance and pushed the market beta to ~3. Inside each
60-day window, each return series is capped at its median +/- 3 robust
standard deviations (1.4826 x median absolute deviation) before the beta is
estimated. Why median/MAD and not mean/std: the outlier itself inflates the
std, so a mean +/- 3 std cap would barely touch it. The cap is recomputed
for every window from that window's own (past) days only.
"""
import numpy as np
import pandas as pd

from recap import config

BETA_WINDOW = 60       # trading days for the beta estimate
VOLUME_WINDOW = 20     # trading days for the volume baseline
VOLUME_Z = 2.0         # "unusual" volume: more than this many std devs above the mean
WINSOR_K = 3.0         # beta inputs capped at median +/- WINSOR_K robust std devs
MAD_TO_SD = 1.4826     # MAD x 1.4826 = std dev for normally distributed data


def winsorise(x: np.ndarray, k: float | None = None) -> np.ndarray:
    """Cap values at median +/- k robust std devs (MAD-based). NaNs stay NaN."""
    k = WINSOR_K if k is None else k
    med = np.nanmedian(x)
    sd = MAD_TO_SD * np.nanmedian(np.abs(x - med))
    if not np.isfinite(sd) or sd == 0:
        return x
    return np.clip(x, med - k * sd, med + k * sd)


def _beta(stock: pd.Series, bench: pd.Series) -> pd.Series:
    """Winsorised cov(stock, bench) / var(bench) over the previous 60 days
    (today excluded: the value on day t uses days t-60 .. t-1)."""
    both = pd.concat([stock, bench], axis=1)
    vals = both.to_numpy(dtype=float)
    out = np.full(len(both), np.nan)
    min_obs = BETA_WINDOW // 2
    for t in range(1, len(both)):
        w = vals[max(0, t - BETA_WINDOW):t]          # past days only
        w = w[~np.isnan(w).any(axis=1)]
        if len(w) < min_obs:
            continue
        a, b = winsorise(w[:, 0]), winsorise(w[:, 1])
        var = np.var(b, ddof=1)
        if var > 0:
            out[t] = np.cov(a, b, ddof=1)[0, 1] / var
    return pd.Series(out, index=both.index)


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
