"""The "is a report due?" check that runs before any work (recap/due.py).

Each test is one moment in New York time and the reports already saved.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from recap.due import check

NY = ZoneInfo("America/New_York")


def at(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=NY)


@pytest.fixture
def reports(tmp_path):
    def save(*days):
        for day in days:
            (tmp_path / f"{day}.md").write_text("report")
        return str(tmp_path)
    return save


def test_market_still_open_is_not_due(reports):
    # Wed 30 Dec 2026, 1:17pm: the market closes at 4pm; Tuesday is reported.
    due, reason, day = check(at(2026, 12, 30, 13, 17), reports("2026-12-29"))
    assert not due and day is None
    assert "still open" in reason and "16:15" in reason


def test_after_close_without_report_is_due(reports):
    due, reason, day = check(at(2026, 12, 30, 16, 17), reports("2026-12-29"))
    assert due and day == "2026-12-30"
    assert "16:00" in reason


def test_report_already_saved_is_not_due(reports):
    # The second of two late runs (the 30 Dec failure) must stop here.
    due, reason, _ = check(at(2026, 12, 30, 17, 53), reports("2026-12-29", "2026-12-30"))
    assert not due and "already saved" in reason


def test_waits_for_the_settle_buffer(reports):
    # 4:10pm: closed, but the official closing prints may not be in yet.
    due, _, _ = check(at(2026, 12, 30, 16, 10), reports("2026-12-29"))
    assert not due


def test_half_day_is_due_after_1pm_close(reports):
    # Thu 24 Dec 2026 closes at 1pm.
    due, reason, day = check(at(2026, 12, 24, 13, 17), reports("2026-12-23"))
    assert due and day == "2026-12-24" and "13:00" in reason


def test_half_day_4pm_run_finds_report_saved(reports):
    due, reason, _ = check(at(2026, 12, 24, 16, 17), reports("2026-12-23", "2026-12-24"))
    assert not due and "already saved" in reason


def test_holiday_is_not_due(reports):
    # Fri 25 Dec 2026: Christmas, NYSE closed.
    due, reason, _ = check(at(2026, 12, 25, 16, 17), reports("2026-12-24"))
    assert not due and "closed today" in reason


def test_weekend_is_not_due(reports):
    due, reason, _ = check(at(2027, 1, 2, 16, 17), reports("2026-12-31"))
    assert not due and "closed today" in reason


def test_run_started_after_midnight_still_makes_yesterdays_report(reports):
    # GitHub starts the run at 00:30 the next morning; Wednesday's report is missing.
    due, _, day = check(at(2026, 12, 31, 0, 30), reports("2026-12-29"))
    assert due and day == "2026-12-30"


def test_summer_time_close_is_read_from_the_calendar(reports):
    # Mon 15 Mar 2027, the day after US clocks change: 4pm New York is 20:00 UTC.
    due, _, day = check(at(2027, 3, 15, 16, 17), reports("2027-03-12"))
    assert due and day == "2027-03-15"
    due, reason, _ = check(at(2027, 3, 15, 15, 59), reports("2027-03-12"))
    assert not due and "still open" in reason


def test_before_the_open_says_so(reports):
    # Thu 31 Dec 2026, 8:00am: Wednesday is reported and Thursday hasn't opened.
    due, reason, _ = check(at(2026, 12, 31, 8, 0), reports("2026-12-30"))
    assert not due and "has not opened yet" in reason
