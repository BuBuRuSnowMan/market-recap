"""Decide which days are notable, and which news belongs to a day.

WHY this file has no network calls: pure functions (data in, data out) are
easy to test. tests/test_attribution.py checks this logic with made-up numbers
in milliseconds, without depending on Yahoo being up.
"""
from datetime import datetime, time, timedelta, timezone

import pandas as pd

from recap import config
from recap.models import NewsItem


def flag_notable(returns: pd.DataFrame,
                 ticker: str = config.TICKER,
                 benchmark: str = config.SECTOR_BENCHMARK,
                 window: int = config.VOL_WINDOW,
                 z_threshold: float = config.Z_THRESHOLD,
                 abs_threshold: float = config.ABS_MOVE_THRESHOLD) -> pd.DataFrame:
    """Add excess return, z-score and a `notable` flag to each trading day."""
    out = pd.DataFrame(index=returns.index)
    out["ret"] = returns[ticker]
    out["bench_ret"] = returns[benchmark]
    out["excess"] = out["ret"] - out["bench_ret"]
    # shift(1): today's volatility estimate must use only PAST days. Including
    # today would let a huge move inflate its own yardstick and hide itself.
    vol = out["excess"].rolling(window, min_periods=window // 2).std().shift(1)
    out["z"] = out["excess"] / vol
    out["notable"] = (out["z"].abs() >= z_threshold) | (out["ret"].abs() >= abs_threshold)
    return out


def session_window(day: pd.Timestamp, prev_day: pd.Timestamp) -> tuple[datetime, datetime]:
    """UTC window from the previous close to this day's close.

    News after 4pm on Monday explains Tuesday's move, not Monday's, because the
    market had already closed. Using exchange time (New York) also handles
    daylight saving for us.
    """
    close = time(config.MARKET_CLOSE_HOUR, 0)
    start = datetime.combine(prev_day.date(), close, tzinfo=config.MARKET_TZ)
    end = datetime.combine(day.date(), close, tzinfo=config.MARKET_TZ)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def in_window(items: list[NewsItem], start: datetime, end: datetime) -> list[NewsItem]:
    return [i for i in items if start < i.published <= end]


# Higher = shown first. Official disclosures beat commentary.
# Insider forms (Form 4/144) are routine paperwork, so they sit below the news.
CATEGORY_RANK = {"filing": 7, "press": 6, "analyst": 5, "news": 4, "macro": 3, "peer": 2, "insider": 1}
TOP_TIER_PUBLISHERS = ("wall street journal", "wsj", "reuters", "bloomberg",
                       "financial times", "cnbc", "barron", "new york times")


def rank_and_dedupe(items: list[NewsItem]) -> list[NewsItem]:
    """Drop near-duplicate headlines and sort the most explanatory first."""
    seen: set[str] = set()
    unique = []
    for item in items:
        key = "".join(ch for ch in item.title.lower() if ch.isalnum())[:80]
        if key and key not in seen:
            seen.add(key)
            unique.append(item)

    def score(i: NewsItem):
        top_tier = any(p in i.publisher.lower() for p in TOP_TIER_PUBLISHERS)
        return (CATEGORY_RANK.get(i.category, 0), top_tier, i.published)

    return sorted(unique, key=score, reverse=True)


def previous_trading_day(index: pd.DatetimeIndex, day: pd.Timestamp) -> pd.Timestamp:
    pos = index.get_loc(day)
    if pos == 0:
        return day - timedelta(days=1)
    return index[pos - 1]
