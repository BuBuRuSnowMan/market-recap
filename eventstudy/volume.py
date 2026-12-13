"""Abnormal trading volume: was the event day unusually busy?

Volume tells you how many people re-priced the stock, which returns alone can't:
a stock can close flat on double its normal volume when buyers and sellers
disagree sharply about the news.

Two standard measures, both against the same estimation window as the returns:
- volume ratio: V_t / mean(V over estimation window). 2.0 = twice a normal day.
  Easy to read, so it goes in charts and summaries.
- log-volume z-score: (ln V_t - mean ln V) / std ln V. Volume is right-skewed
  (a few huge days), and taking logs makes it close to normal, so the z-score
  supports "is this significant?" (|z| > 1.96). Ajinkya & Jain (1989) and
  Campbell & Wasley (1996) use this transformation.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from eventstudy.abnormal import ESTIMATION, WINDOW, event_position


@dataclass
class VolumeResult:
    ratio: pd.DataFrame  # index = relative day, one column per ticker
    z: pd.DataFrame
    normal: pd.Series    # average daily volume in the estimation window


def abnormal_volume(volumes: pd.DataFrame, event_date,
                    estimation: tuple[int, int] = ESTIMATION,
                    window: tuple[int, int] = WINDOW) -> VolumeResult:
    volumes = volumes.sort_index()
    day0 = event_position(volumes.index, event_date)
    if day0 + estimation[0] < 0 or day0 + window[1] >= len(volumes):
        raise ValueError("Not enough volume history around the event")
    est = volumes.iloc[day0 + estimation[0]: day0 + estimation[1] + 1]
    evt = volumes.iloc[day0 + window[0]: day0 + window[1] + 1]
    rel_days = pd.RangeIndex(window[0], window[1] + 1, name="day")

    # Zero-volume days (halts, data gaps) would make log() blow up: ignore them.
    log_est = np.log(est.where(est > 0))
    log_evt = np.log(evt.where(evt > 0))
    normal = est.mean()
    return VolumeResult(
        ratio=(evt / normal).set_axis(rel_days),
        z=((log_evt - log_est.mean()) / log_est.std()).set_axis(rel_days),
        normal=normal,
    )
