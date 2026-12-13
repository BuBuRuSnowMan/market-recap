"""Tests for the core rules. Each test is a small, plain-English example.

Run with:  pytest -q
"""
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from recap import attribution
from recap.models import NewsItem


def _returns(nvda_last: float, smh_last: float, n: int = 80) -> pd.DataFrame:
    """n quiet days (NVDA and SMH wiggle ~0.5% apart), then one test day."""
    rng = np.random.default_rng(0)  # fixed seed: the test gives the same answer every run
    smh = rng.normal(0, 0.01, n)
    nvda = smh + rng.normal(0, 0.005, n)
    idx = pd.bdate_range("2026-01-01", periods=n + 1)
    return pd.DataFrame({"NVDA": [*nvda, nvda_last], "SMH": [*smh, smh_last]}, index=idx)


def test_big_stock_specific_move_is_notable():
    flags = attribution.flag_notable(_returns(nvda_last=0.025, smh_last=0.0))
    assert flags["notable"].iloc[-1]  # 2.5% excess vs ~0.5% normal spread = ~5 std devs


def test_move_in_line_with_sector_is_not_notable():
    flags = attribution.flag_notable(_returns(nvda_last=0.021, smh_last=0.020))
    assert not flags["notable"].iloc[-1]  # NVDA just rode the sector up


def test_large_absolute_move_is_notable_even_with_sector():
    flags = attribution.flag_notable(_returns(nvda_last=-0.045, smh_last=-0.044))
    assert flags["notable"].iloc[-1]  # > 3% outright always gets a look


def test_todays_move_does_not_inflate_its_own_volatility():
    flags = attribution.flag_notable(_returns(nvda_last=0.10, smh_last=0.0))
    assert flags["z"].iloc[-1] > 10  # if today leaked into the std, z would be far smaller


def test_window_runs_from_previous_close_to_this_close_in_utc():
    start, end = attribution.session_window(pd.Timestamp("2026-12-11"), pd.Timestamp("2026-12-10"))
    assert start == datetime(2026, 12, 10, 21, 0, tzinfo=timezone.utc)  # 4pm ET in winter = 21:00 UTC
    assert end == datetime(2026, 12, 11, 21, 0, tzinfo=timezone.utc)


def test_window_handles_summer_time():
    _, end = attribution.session_window(pd.Timestamp("2026-07-10"), pd.Timestamp("2026-07-09"))
    assert end.hour == 20  # 4pm EDT = 20:00 UTC


def test_after_hours_news_counts_for_next_day():
    start, end = attribution.session_window(pd.Timestamp("2026-12-11"), pd.Timestamp("2026-12-10"))
    earnings_after_close = NewsItem(datetime(2026, 12, 10, 21, 30, tzinfo=timezone.utc), "x", "EPS beat")
    assert attribution.in_window([earnings_after_close], start, end) == [earnings_after_close]


def test_ranking_puts_filings_first_and_drops_duplicates():
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    items = [
        NewsItem(t, "g", "Nvidia shares slip", publisher="Some Blog"),
        NewsItem(t, "g", "Nvidia shares slip!", publisher="Other Blog"),  # duplicate
        NewsItem(t, "g", "Nvidia faces export probe", publisher="The Wall Street Journal"),
        NewsItem(t, "sec", "8-K filed", category="filing"),
    ]
    ranked = attribution.rank_and_dedupe(items)
    assert [i.title for i in ranked] == ["8-K filed", "Nvidia faces export probe", "Nvidia shares slip"]
