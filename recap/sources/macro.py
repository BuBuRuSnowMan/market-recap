"""Macro context.

- 10-year Treasury yield change: Cboe's ^TNX index via Yahoo, same day.
  WHY not FRED: FRED publishes the 10y a day late, so the evening run never saw
  today's move. A backtest that works and a live run that silently doesn't is
  the worst kind of bug, because nothing looks broken.
- FOMC decision days and CPI release days: from the OFFICIAL schedules,
  stored below (Federal Reserve FOMC calendar; BLS CPI release schedule).
  WHY not FRED (bug found 15 Dec 2026): FRED's "release dates" are the days
  FRED published or refreshed data in a release (a vintage date), not the
  days the event happened. Its "FOMC Press Release" bundle holds daily
  target-rate series, so FRED reported an "FOMC Press Release" on Saturday
  12 Dec and on 15 Dec, when the decision was on 9 Dec.
  UPDATE YEARLY: the Fed publishes next year's meetings in the summer and BLS
  its CPI dates in the autumn. A run past the last listed date says so.
"""
from datetime import date, datetime, time, timedelta

import pandas as pd
import yfinance as yf

from recap import config
from recap.models import NewsItem, SourceResult

NAME = "Macro (10y yield, FOMC and CPI calendar)"
TEN_YEAR = "^TNX"  # Cboe 10-year Treasury yield index, quoted in percent
BIG_YIELD_MOVE_BP = 7  # a 7bp+ daily move in the 10y is large enough to hit tech stocks

# FOMC: the decision (statement at 2:00pm New York) on the SECOND day of each
# scheduled meeting. Source: federalreserve.gov/monetarypolicy/fomccalendars.htm
# (read 15 Dec 2026). Unscheduled meetings are not listed in advance: add them
# here by hand if one happens.
FOMC_TIME = time(14, 0)
FOMC_DECISIONS = [
    date(2026, 1, 28), date(2026, 3, 18), date(2026, 4, 29), date(2026, 6, 17),
    date(2026, 7, 29), date(2026, 9, 16), date(2026, 10, 28), date(2026, 12, 9),
    date(2027, 1, 27), date(2027, 3, 17), date(2027, 4, 28), date(2027, 6, 9),
    date(2027, 7, 28), date(2027, 9, 15), date(2027, 10, 27), date(2027, 11, 17),
]

# CPI: release at 8:30am New York. Source: bls.gov/schedule/news_release/cpi.htm
# (Oct 2026 onward, read 15 Dec 2026); Jan-Oct 2026 from the BLS 2026 schedule
# as republished by usinflationcalculator.com (Feb release moved to 13 Feb).
CPI_TIME = time(8, 30)
CPI_RELEASES = [
    date(2026, 1, 13), date(2026, 2, 13), date(2026, 3, 11), date(2026, 4, 10),
    date(2026, 5, 12), date(2026, 6, 10), date(2026, 7, 14), date(2026, 8, 12),
    date(2026, 9, 11), date(2026, 10, 14), date(2026, 11, 10), date(2026, 12, 10),
    date(2027, 1, 13), date(2027, 2, 11), date(2027, 3, 10), date(2027, 4, 13),
    date(2027, 5, 12), date(2027, 6, 10), date(2027, 7, 14), date(2027, 8, 11),
    date(2027, 9, 14), date(2027, 10, 14), date(2027, 11, 10), date(2027, 12, 10),
]
CALENDAR_END = min(FOMC_DECISIONS[-1], CPI_RELEASES[-1])
CALENDAR_WARN_DAYS = 60  # start nagging two months before the list runs out


def ten_year_yield(start: datetime, end: datetime) -> pd.Series:
    first = (start - timedelta(days=10)).date().isoformat()
    last = (end + timedelta(days=1)).date().isoformat()
    data = yf.download(TEN_YEAR, start=first, end=last, auto_adjust=False, progress=False)
    return data["Close"][TEN_YEAR].dropna()


def scheduled_events(start: datetime, end: datetime) -> list[NewsItem]:
    """FOMC decisions and CPI releases inside the news window [start, end)."""
    items = []
    for days, at, label in ((FOMC_DECISIONS, FOMC_TIME, "FOMC rate decision (2:00pm statement)"),
                            (CPI_RELEASES, CPI_TIME, "CPI inflation report (8:30am)")):
        for d in days:
            when = datetime.combine(d, at, tzinfo=config.MARKET_TZ)
            if start <= when < end:
                items.append(NewsItem(when, NAME, f"Macro event: {label}", category="macro"))
    return items


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    errors = []
    try:
        y = ten_year_yield(start, end)
        if len(y) >= 2 and y.index[-1].date() == end.astimezone(config.MARKET_TZ).date():
            change_bp = (y.iloc[-1] - y.iloc[-2]) * 100
            if abs(change_bp) >= BIG_YIELD_MOVE_BP:
                direction = "jumped" if change_bp > 0 else "fell"
                # Stamp just before the close: the window end is exclusive.
                result.items.append(NewsItem(end - timedelta(minutes=1), NAME, f"10-year Treasury yield {direction} "
                                             f"{abs(change_bp):.0f}bp to {y.iloc[-1]:.2f}%",
                                             category="macro"))
    except Exception as exc:
        errors.append(f"10y yield: {exc}")

    result.items += scheduled_events(start, end)
    days_left = (CALENDAR_END - end.astimezone(config.MARKET_TZ).date()).days
    if days_left < 0:
        errors.append(f"FOMC/CPI calendar ended {CALENDAR_END}: add next year's official dates "
                      "in recap/sources/macro.py")
    elif days_left < CALENDAR_WARN_DAYS:
        errors.append(f"FOMC/CPI calendar ends {CALENDAR_END} ({days_left} days): "
                      "add next year's official dates in recap/sources/macro.py")
    result.error = "; ".join(errors)
    return result
