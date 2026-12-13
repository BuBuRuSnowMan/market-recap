"""Decide which days are notable, and which news belongs to a day.

WHY this file has no network calls: pure functions (data in, data out) are
easy to test. tests/test_attribution.py checks this logic with made-up numbers
in milliseconds, without depending on Yahoo being up.
"""
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd
import pandas_market_calendars as mcal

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


@lru_cache(maxsize=1)
def _nyse_closes() -> pd.Series:
    """Official NYSE close time (UTC) for every session, early closes included.

    WHY a calendar library instead of "4pm": the day after Thanksgiving and
    Christmas Eve close at 1pm ET. Hard-coding 4pm would credit 1-4pm news to
    the wrong day. Exchange calendars are fiddly; a maintained library beats
    a hand-written list of holidays.
    """
    sched = mcal.get_calendar("XNYS").schedule("1999-01-01", "2035-12-31")
    return sched["market_close"]


def market_close(day: pd.Timestamp) -> datetime:
    """When the market closed on `day`, in UTC."""
    return _nyse_closes().loc[pd.Timestamp(day.date())].to_pydatetime()


def session_window(day: pd.Timestamp, prev_day: pd.Timestamp) -> tuple[datetime, datetime]:
    """UTC window [previous close, this close) for news that can explain `day`.

    News after the close on Monday explains Tuesday's move, not Monday's,
    because the market had already shut. Exchange time also handles daylight
    saving for us.
    """
    return market_close(prev_day), market_close(day)


def in_window(items: list[NewsItem], start: datetime, end: datetime) -> list[NewsItem]:
    """Start inclusive, end EXCLUSIVE.

    WHY exclusive: Yahoo stamps after-hours earnings at exactly 16:00:00. With an
    inclusive end they'd be credited to the earnings day itself, before the
    stock could react: a subtle form of look-ahead bias. A 16:00:00 stamp is
    treated as "after the close" and counts for the next session.
    """
    return [i for i in items if start <= i.published < end]


# Higher = shown first. Official disclosures beat commentary.
# Insider forms (Form 4/144) are routine paperwork, so they sit below the news.
CATEGORY_RANK = {"filing": 7, "press": 6, "analyst": 5, "news": 4, "macro": 3, "peer": 2, "insider": 1}
TOP_TIER_PUBLISHERS = ("wall street journal", "wsj", "reuters", "bloomberg",
                       "financial times", "cnbc", "barron", "new york times")


# TV show segments ("Fast Money traders discuss...") are listings, not reporting:
# there is no article behind them to read, so they never explain a move.
TV_SEGMENTS = ("fast money", "mad money", "halftime report", "closing bell",
               "squawk box", "squawk on the street", "power lunch")
# Headlines naming the company are more likely to explain its move than
# general "AI stocks" pieces from the same outlet.
COMPANY_WORDS = ("nvidia", "nvda", "jensen huang")
MAX_PER_PUBLISHER = 2  # stops one prolific outlet filling the whole top 5


def names_company(item: NewsItem) -> bool:
    return any(w in item.title.lower() for w in COMPANY_WORDS)


def is_tv_segment(item: NewsItem) -> bool:
    return any(w in item.title.lower() for w in TV_SEGMENTS)


def rank_and_dedupe(items: list[NewsItem]) -> list[NewsItem]:
    """Drop duplicates and TV segments, then sort the most explanatory first.

    Media stories beyond MAX_PER_PUBLISHER from one outlet are moved to the
    end, not deleted, so they still appear in the full Markdown report.
    """
    seen: set[str] = set()
    unique = []
    # Visit sources with true publish times first, so when the same story comes
    # from Finnhub and Google, the copy we keep has the trustworthy timestamp.
    # sorted() is stable, so the original order is kept within each group.
    for item in sorted(items, key=lambda i: i.source == "Google News"):
        key = "".join(ch for ch in item.title.lower() if ch.isalnum())[:80]
        if key and key not in seen and not is_tv_segment(item):
            seen.add(key)
            unique.append(item)

    def score(i: NewsItem):
        top_tier = any(p in i.publisher.lower() for p in TOP_TIER_PUBLISHERS)
        # Finnhub has true publish times; Google's can be update times. Prefer the former.
        reliable_time = i.source != "Google News"
        return (CATEGORY_RANK.get(i.category, 0), names_company(i), top_tier,
                reliable_time, i.published)

    ranked, overflow, per_outlet = [], [], {}
    for item in sorted(unique, key=score, reverse=True):
        if item.category == "news":
            outlet = item.publisher.strip().lower()
            per_outlet[outlet] = per_outlet.get(outlet, 0) + 1
            if per_outlet[outlet] > MAX_PER_PUBLISHER:
                overflow.append(item)
                continue
        ranked.append(item)
    return ranked + overflow


def previous_trading_day(index: pd.DatetimeIndex, day: pd.Timestamp) -> pd.Timestamp:
    pos = index.get_loc(day)
    if pos == 0:
        return day - timedelta(days=1)
    return index[pos - 1]
