"""Decide, before any work starts, whether today's report is due.

WHY this exists (BuBa, 31 Dec): GitHub starts scheduled runs at fixed times
and sometimes very late. Before this check, every run downloaded prices, ran
the tests and only then worked out that the market was still open or the
report already existed. A late run could even rebuild a report that another
run had just saved, and fail when it tried to push (30 Dec). Now a tiny first
step asks the NYSE calendar two questions:

  1. Which is the latest session that has closed (close + 15 min for the
     official closing prints)?
  2. Is its report already saved in reports/?

Only "closed and not yet saved" starts the real job. Everything else (market
still open, holiday, weekend, report already there) stops here in seconds,
with a plain reason in the log.

Basing it on the latest CLOSED session, not on today's date, also covers a run
that GitHub starts after midnight: yesterday's missing report still gets made.

This module imports only pandas and pandas_market_calendars, so the check
step installs two packages instead of the whole project.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pandas_market_calendars as mcal

NEW_YORK = ZoneInfo("America/New_York")
SETTLE = timedelta(minutes=15)     # same buffer run_daily.py uses for final prints
REPORTS_DIR = "reports"


def _schedule(now: datetime) -> pd.DataFrame:
    """NYSE sessions from ~3 weeks before `now` to the next day (UTC times)."""
    day = pd.Timestamp(now.astimezone(NEW_YORK).date())
    return mcal.get_calendar("XNYS").schedule(day - pd.Timedelta(days=21),
                                              day + pd.Timedelta(days=1))


def check(now: datetime, reports_dir: str = REPORTS_DIR) -> tuple[bool, str, str | None]:
    """Return (due, reason, session date as YYYY-MM-DD or None).

    `now` must be timezone-aware. Pure apart from reading the calendar and
    checking whether a file exists, so tests can pass any moment in time.
    """
    sched = _schedule(now)
    closes = sched["market_close"].dt.tz_convert("UTC")
    closed = closes[closes + SETTLE <= pd.Timestamp(now).tz_convert("UTC")]
    if closed.empty:                                    # can't happen with a 3-week window
        return False, "No closed NYSE session found in the last 3 weeks.", None
    last = closed.index[-1]
    stem = f"{last:%Y-%m-%d}"
    if not os.path.exists(os.path.join(reports_dir, f"{stem}.md")):
        close_ny = closes.loc[last].tz_convert(NEW_YORK)
        return True, (f"Due: the {last:%a %d %b} session closed at {close_ny:%H:%M} New York "
                      f"time and its report is not saved yet."), stem

    # Already reported. Say why there's nothing to do, in plain words.
    today = pd.Timestamp(now.astimezone(NEW_YORK).date())
    if today in closes.index and today > last:
        ready = (closes.loc[today] + SETTLE).tz_convert(NEW_YORK)
        opens = sched["market_open"].dt.tz_convert("UTC").loc[today]
        state = ("has not opened yet" if pd.Timestamp(now).tz_convert("UTC") < opens
                 else "is still open")
        return False, (f"Not due: the market {state} today; the report is due after "
                       f"{ready:%H:%M} New York time."), None
    if today not in closes.index:
        return False, (f"Not due: the NYSE is closed today ({today:%a %d %b}); the last "
                       f"session ({last:%a %d %b}) is already reported."), None
    return False, f"Not due: today's report ({stem}) is already saved.", None


def main() -> None:
    due, reason, _ = check(datetime.now(timezone.utc))
    print(reason)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:                          # how a GitHub step hands values to later jobs
        with open(out, "a") as f:
            f.write(f"due={'true' if due else 'false'}\n")
    sys.exit(0)                      # "not due" is a normal outcome, never an error


if __name__ == "__main__":
    main()
