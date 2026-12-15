"""Macro calendar: the dates must be REAL event days (bug of 15 Dec 2026:
FRED's release dates produced an 'FOMC' event on a Saturday)."""
from datetime import date, datetime

from recap import config
from recap.sources import macro

NY = config.MARKET_TZ


def _window(d0, d1):
    """News window from d0's 4pm close to d1's 4pm close."""
    return (datetime(*d0, 16, 0, tzinfo=NY), datetime(*d1, 16, 0, tzinfo=NY))


def test_fomc_decisions_are_wednesdays_and_sorted():
    # Scheduled FOMC meetings run Tue-Wed; the decision comes on the Wednesday.
    assert all(d.weekday() == 2 for d in macro.FOMC_DECISIONS)
    assert macro.FOMC_DECISIONS == sorted(set(macro.FOMC_DECISIONS))


def test_eight_scheduled_fomc_meetings_per_year():
    for year in {d.year for d in macro.FOMC_DECISIONS}:
        assert sum(d.year == year for d in macro.FOMC_DECISIONS) == 8


def test_cpi_releases_are_weekdays_one_per_month():
    assert all(d.weekday() < 5 for d in macro.CPI_RELEASES)
    months = [(d.year, d.month) for d in macro.CPI_RELEASES]
    assert len(months) == len(set(months))
    assert macro.CPI_RELEASES == sorted(macro.CPI_RELEASES)


def test_no_fomc_event_on_days_without_a_decision():
    # The two false events: Sat 12 Dec and Tue 15 Dec 2026 (decision was 9 Dec).
    for w in (_window((2026, 12, 11), (2026, 12, 14)), _window((2026, 12, 14), (2026, 12, 15))):
        assert not [i for i in macro.scheduled_events(*w) if "FOMC" in i.title]


def test_fomc_decision_lands_at_2pm_inside_its_session():
    items = macro.scheduled_events(*_window((2026, 12, 8), (2026, 12, 9)))
    fomc = [i for i in items if "FOMC" in i.title]
    assert len(fomc) == 1 and fomc[0].published == datetime(2026, 12, 9, 14, 0, tzinfo=NY)


def test_cpi_release_lands_at_830_before_the_open():
    items = macro.scheduled_events(*_window((2026, 12, 9), (2026, 12, 10)))
    cpi = [i for i in items if "CPI" in i.title]
    assert len(cpi) == 1 and cpi[0].published == datetime(2026, 12, 10, 8, 30, tzinfo=NY)


def test_window_end_is_exclusive():
    end = datetime(2026, 12, 9, 14, 0, tzinfo=NY)  # exactly at the decision time
    assert not macro.scheduled_events(datetime(2026, 12, 8, 16, 0, tzinfo=NY), end)


def test_calendar_end_is_flagged(monkeypatch):
    monkeypatch.setattr(macro, "ten_year_yield", lambda s, e: __import__("pandas").Series(dtype=float))
    late = macro.fetch(*_window((2027, 12, 29), (2027, 12, 30)))
    assert "calendar ended" in late.error
    soon = macro.fetch(*_window((2027, 10, 19), (2027, 10, 20)))
    assert "calendar ends" in soon.error
    ok = macro.fetch(*_window((2026, 12, 14), (2026, 12, 15)))
    assert "calendar" not in ok.error
    assert macro.CALENDAR_END == date(2027, 11, 17)
