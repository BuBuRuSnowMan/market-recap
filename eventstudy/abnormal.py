"""Abnormal returns: how much a stock moved beyond what the market explains.

The market model (MacKinlay 1997, "Event Studies in Economics and Finance"):

    R_stock,t = alpha + beta * R_market,t + e_t

1. ESTIMATION WINDOW (default trading days -250 to -11 before the event): fit
   alpha and beta by ordinary least squares (OLS). This is the stock's "normal"
   behaviour. It stops 10 days before the event so that leaks and rumours in the
   run-up don't contaminate what "normal" means.
2. EVENT WINDOW (default -5 to +5): abnormal return AR_t = R_t - (alpha + beta * R_m,t).
   Cumulative abnormal return CAR = running sum of AR over the window.
3. SIGNIFICANCE: sigma = standard deviation of the estimation-window residuals.
   t(AR) = AR / sigma; t(CAR over L days) = CAR / (sigma * sqrt(L)).
   |t| > 1.96 is the usual 5% two-sided threshold. These are single-stock tests;
   averaging across many events (cross-sectional tests) is a later extension.

Day 0 is the first trading session ON OR AFTER the event date: if news breaks on
a Saturday, Monday is the first day the market can react.

WHY pure functions on DataFrames (no downloads in this file): the maths is
tested in milliseconds against made-up data where we know the right answer.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

ESTIMATION = (-250, -11)
WINDOW = (-5, 5)
MIN_ESTIMATION_OBS = 120  # fewer clean days than this -> beta is too noisy to trust


@dataclass
class EventStudyResult:
    event_day: pd.Timestamp   # the trading session used as day 0
    dates: pd.Series          # relative day (-5..+5) -> calendar date
    params: pd.DataFrame      # per ticker: alpha, beta, sigma, r2, n_obs
    returns: pd.DataFrame     # raw returns in the event window (index = relative day)
    ar: pd.DataFrame          # abnormal returns (index = relative day)
    car: pd.DataFrame         # cumulative abnormal returns from the window start
    market: str
    model: str

    def summary(self, car_days: tuple[int, int] = (-1, 1)) -> pd.DataFrame:
        """One row per ticker: day-0 AR, CAR over `car_days`, and their t-stats."""
        lo, hi = car_days
        span = self.ar.loc[lo:hi]
        car = span.sum()
        sigma = self.params["sigma"]
        out = pd.DataFrame({
            "ret_day0": self.returns.loc[0],
            "ar_day0": self.ar.loc[0],
            "t_ar_day0": self.ar.loc[0] / sigma,
            f"car_{lo}_{hi}": car,
            f"t_car_{lo}_{hi}": car / (sigma * np.sqrt(len(span))),
            "beta": self.params["beta"],
        })
        return out


def event_position(index: pd.DatetimeIndex, event_date) -> int:
    """Row number of day 0: the first trading day on or after `event_date`."""
    pos = index.searchsorted(pd.Timestamp(event_date))
    if pos >= len(index):
        raise ValueError(f"No trading data on or after {event_date}")
    return int(pos)


def market_model(returns: pd.DataFrame, market: str, event_date,
                 estimation: tuple[int, int] = ESTIMATION,
                 window: tuple[int, int] = WINDOW,
                 model: str = "market",
                 min_obs: int = MIN_ESTIMATION_OBS) -> EventStudyResult:
    """Abnormal returns for every column of `returns` except `market`.

    model="market"          fit alpha and beta (the standard choice).
    model="market_adjusted" assume alpha = 0, beta = 1, i.e. AR = R - R_market.
                            Use it when there is too little history to fit beta
                            (e.g. a recent IPO).
    """
    if estimation[1] >= window[0]:
        raise ValueError("Estimation window must end before the event window starts")
    if model not in ("market", "market_adjusted"):
        raise ValueError(f"Unknown model {model!r}")

    returns = returns.sort_index()
    day0 = event_position(returns.index, event_date)
    if day0 + estimation[0] < 0:
        raise ValueError("Not enough history before the event: load more data")
    if day0 + window[1] >= len(returns):
        raise ValueError("Event window runs past the last date loaded")

    est = returns.iloc[day0 + estimation[0]: day0 + estimation[1] + 1]
    evt = returns.iloc[day0 + window[0]: day0 + window[1] + 1]
    rel_days = pd.RangeIndex(window[0], window[1] + 1, name="day")

    stocks = [c for c in returns.columns if c != market]
    params, ar = {}, {}
    for t in stocks:
        pair = est[[t, market]].dropna()
        if model == "market":
            if len(pair) < min_obs:
                print(f"Skipping {t}: only {len(pair)} estimation days (< {min_obs})")
                continue
            # OLS slope = cov(stock, market) / var(market); intercept from the means.
            beta = pair[t].cov(pair[market]) / pair[market].var()
            alpha = pair[t].mean() - beta * pair[market].mean()
            dof = 2  # two fitted parameters
        else:
            alpha, beta, dof = 0.0, 1.0, 0
        resid = pair[t] - (alpha + beta * pair[market])
        sigma = float(np.sqrt((resid ** 2).sum() / (len(pair) - dof)))
        r2 = 1 - resid.var() / pair[t].var() if model == "market" else np.nan
        params[t] = {"alpha": alpha, "beta": beta, "sigma": sigma, "r2": r2, "n_obs": len(pair)}
        ar[t] = (evt[t] - (alpha + beta * evt[market])).to_numpy()

    ar_df = pd.DataFrame(ar, index=rel_days)
    raw = evt[list(ar)].set_axis(rel_days)
    return EventStudyResult(
        event_day=returns.index[day0],
        dates=pd.Series(evt.index, index=rel_days, name="date"),
        params=pd.DataFrame(params).T.astype({"n_obs": int}),
        returns=raw,
        ar=ar_df,
        car=ar_df.cumsum(),
        market=market,
        model=model,
    )
