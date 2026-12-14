"""Tests for the core rules. Each test is a small, plain-English example.

Run with:  pytest -q
"""
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from recap import attribution, config
from recap.models import NewsItem


def _returns(nvda_last: float, smh_last: float, n: int = 80) -> pd.DataFrame:
    """n quiet days (NVDA and SMH wiggle ~0.5% apart), then one test day."""
    rng = np.random.default_rng(0)  # fixed seed: the test gives the same answer every run
    smh = rng.normal(0, 0.01, n)
    nvda = smh + rng.normal(0, 0.005, n)
    idx = pd.bdate_range("2026-01-01", periods=n + 1)
    return pd.DataFrame({"NVDA": [*nvda, nvda_last], config.SECTOR_BENCHMARK: [*smh, smh_last]},
                        index=idx)


def test_big_stock_specific_move_is_notable():
    flags = attribution.flag_notable(_returns(nvda_last=0.025, smh_last=0.0))
    assert flags["notable"].iloc[-1]  # 2.5% excess vs ~0.5% normal spread = ~5 std devs


def test_move_in_line_with_sector_is_not_notable():
    flags = attribution.flag_notable(_returns(nvda_last=0.021, smh_last=0.020))
    assert not flags["notable"].iloc[-1]  # NVDA just rode the sector up


def test_large_absolute_move_is_notable_even_with_sector():
    flags = attribution.flag_notable(_returns(nvda_last=-0.055, smh_last=-0.054))
    assert flags["notable"].iloc[-1]  # > 5% outright always gets a look


def test_ordinary_three_percent_day_with_sector_is_not_notable():
    flags = attribution.flag_notable(_returns(nvda_last=0.032, smh_last=0.030))
    assert not flags["notable"].iloc[-1]  # under 1 std dev for NVDA: an ordinary day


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
    # The syndicated duplicate is merged (both outlets listed) but counts as ONE write-up,
    # so it gains no breadth and the WSJ story still ranks above it.
    assert [i.title for i in ranked] == ["8-K filed", "Nvidia faces export probe", "Nvidia shares slip"]
    assert ranked[2].outlets == ("Some Blog", "Other Blog")


def test_earnings_stamped_exactly_at_close_count_for_next_day():
    # Yahoo stamps after-hours earnings at 16:00:00 ET (21:00 UTC in November).
    earnings = NewsItem(datetime(2026, 11, 17, 21, 0, tzinfo=timezone.utc), "x", "Earnings")
    day_of = attribution.session_window(pd.Timestamp("2026-11-17"), pd.Timestamp("2026-11-16"))
    day_after = attribution.session_window(pd.Timestamp("2026-11-18"), pd.Timestamp("2026-11-17"))
    assert attribution.in_window([earnings], *day_of) == []
    assert attribution.in_window([earnings], *day_after) == [earnings]


def test_half_day_window_ends_at_1pm():
    # Day after Thanksgiving: NYSE closes at 1pm ET = 18:00 UTC.
    _, end = attribution.session_window(pd.Timestamp("2026-11-27"), pd.Timestamp("2026-11-25"))
    assert end == datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)


def test_duplicate_story_keeps_finnhub_copy_over_google():
    # 08:00 UTC is Google's "date only" stamp; the feed marks it in `detail`.
    google = NewsItem(datetime(2026, 12, 11, 8, tzinfo=timezone.utc), "Google News", "Nvidia wins deal",
                      detail="Google gave a date only; this story may not be from this session.")
    finnhub = NewsItem(datetime(2026, 12, 11, 14, 32, tzinfo=timezone.utc), "Finnhub", "Nvidia wins deal")
    ranked = attribution.rank_and_dedupe([google, finnhub])  # Google listed first on purpose
    assert ranked == [finnhub]


def test_ranking_drops_tv_caps_outlets_and_prefers_company_headlines():
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    items = [
        NewsItem(t, "g", "Fast Money traders discuss AI's wild week", publisher="CNBC"),
        NewsItem(t, "g", "Chip stocks rally on AI hopes", publisher="CNBC"),
        NewsItem(t, "g", "Nvidia wins Saudi order", publisher="CNBC"),
        NewsItem(t, "g", "Nvidia guidance in focus", publisher="CNBC"),
        NewsItem(t, "g", "Jensen Huang to visit Beijing", publisher="CNBC"),
        NewsItem(t, "g", "Nvidia supplier update", publisher="Reuters"),
    ]
    ranked = attribution.rank_and_dedupe(items)
    titles = [i.title for i in ranked]
    assert not any("Fast Money" in x for x in titles)          # TV segment dropped
    assert len(ranked) == 5                                       # nothing else deleted
    assert sum(i.publisher == "CNBC" for i in ranked[:3]) == 2    # cap of 2 per outlet up top
    assert ranked[-1].title == "Chip stocks rally on AI hopes"    # off-topic + over cap goes last
    assert all(attribution.names_company(i) for i in ranked[:3])


def test_same_story_from_several_outlets_becomes_one_item_ranked_by_breadth():
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    items = [
        NewsItem(t, "g", "Nvidia board reinstates Huang as chief executive", publisher="Reuters"),
        NewsItem(t, "g", "Nvidia board reinstates Jensen Huang as chief executive officer", publisher="CNBC"),
        NewsItem(t, "g", "Board reinstates Huang as Nvidia chief executive", publisher="Barron's"),
        NewsItem(t, "g", "Nvidia opens new Taiwan office", publisher="Some Blog"),
    ]
    ranked = attribution.rank_and_dedupe(items)
    assert len(ranked) == 2
    assert ranked[0].outlets == ("Reuters", "CNBC", "Barron's")  # top-tier copy represents the story


def test_different_stories_are_not_merged():
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    a = NewsItem(t, "g", "Nvidia wins Saudi data center order", publisher="Reuters")
    b = NewsItem(t, "g", "Nvidia faces Senate probe over China sales", publisher="WSJ")
    assert not attribution.same_story(a, b)


def test_single_outlet_scoop_keeps_a_top_five_slot():
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    pubs = ["Reuters", "CNBC", "Barron's", "Bloomberg"]
    # five different stories, each written up separately by four outlets
    widely = [NewsItem(t, "g", f"Nvidia {w} alpha{w} beta{w} gamma{w} {p.lower()}", publisher=p)
              for w in ("one", "two", "three", "four", "five") for p in pubs]
    scoop = NewsItem(t - timedelta(hours=3), "g", "Nvidia weighs exit from China market", publisher="The Wall Street Journal")
    ranked = attribution.rank_and_dedupe(widely + [scoop])
    assert scoop.title in [i.title for i in ranked[:5]]
    assert sum(len(i.outlets) > 1 for i in ranked[:5]) == 4


def test_same_outlet_or_syndicator_copies_add_no_breadth():
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    items = [
        NewsItem(t, "Finnhub", "StoneX sees 56% upside for NVIDIA shares", publisher="Yahoo"),
        NewsItem(t, "Google News", "StoneX sees 56% upside for NVIDIA shares, here's how", publisher="Yahoo"),
        NewsItem(t, "g", "Nvidia vs SK Hynix which AI stock is better buy", publisher="The Motley Fool"),
        NewsItem(t, "g", "Nvidia vs. SK Hynix: which AI stock is the better buy for 2027", publisher="Yahoo Finance"),
    ]
    ranked = attribution.rank_and_dedupe(items)
    assert len(ranked) == 2
    assert all(i.write_ups == 1 for i in ranked)


def test_cluster_keeps_first_release_time_and_phase():
    day = pd.Timestamp("2026-12-11")
    early = NewsItem(datetime(2026, 12, 11, 12, 5, tzinfo=timezone.utc), "Finnhub",
                     "Nvidia board approves new buyback program", publisher="CNBC")
    late = NewsItem(datetime(2026, 12, 11, 16, 0, tzinfo=timezone.utc), "Finnhub",
                    "Nvidia board approves new buyback program worth billions", publisher="Reuters")
    ranked = attribution.rank_and_dedupe([late, early])  # Reuters (top tier) represents the story
    assert len(ranked) == 1
    assert ranked[0].published == early.published         # ...but keeps CNBC's earlier time
    assert attribution.market_phase(ranked[0], day) == "before the open"   # 7:05am New York
    assert attribution.market_phase(late, day) == "during the session"     # 11:00am New York


def test_previous_evening_news_is_labelled_after_the_previous_close():
    item = NewsItem(datetime(2026, 11, 17, 21, 20, tzinfo=timezone.utc), "SEC EDGAR", "8-K", category="filing")
    assert attribution.market_phase(item, pd.Timestamp("2026-11-18")) == "after the previous close"


def test_headlines_sharing_under_half_their_distinctive_words_stay_separate():
    # Review (14 Dec): Jaccard >= 0.5 after removing stopwords and the ticker.
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    a = NewsItem(t, "g", "Nvidia shares fall as Kress outlines China export halt", publisher="Reuters")
    b = NewsItem(t, "g", "Kress outlines Rubin roadmap, China halt and margin plan", publisher="CNBC")
    # shared: kress, outlines, china, halt = 4 of 10 distinctive words = 0.40 (merged under the old 0.4 rule)
    assert not attribution.same_story(a, b)


def test_stopwords_and_ticker_do_not_make_headlines_look_alike():
    t = datetime(2026, 12, 11, 15, tzinfo=timezone.utc)
    a = NewsItem(t, "g", "NVDA: what they would not tell you about their Rubin delay", publisher="A")
    b = NewsItem(t, "g", "NVDA: what they would not tell you about their Saudi order", publisher="B")
    assert not attribution.same_story(a, b)


def test_news_in_the_final_minutes_is_flagged_as_limited_time_to_price_in():
    day = pd.Timestamp("2026-12-11")  # close 4:00pm New York = 21:00 UTC
    late = NewsItem(datetime(2026, 12, 11, 20, 52, tzinfo=timezone.utc), "g", "x", publisher="A")
    earlier = NewsItem(datetime(2026, 12, 11, 20, 40, tzinfo=timezone.utc), "g", "x", publisher="A")
    at_close = NewsItem(datetime(2026, 12, 11, 21, 0, tzinfo=timezone.utc), "g", "x", publisher="A")
    assert attribution.late_in_session(late, day)
    assert not attribution.late_in_session(earlier, day)
    assert not attribution.late_in_session(at_close, day)  # at the close = next session's news


def test_ewma_flags_a_move_that_is_unusual_for_a_recently_calm_market():
    # 60 turbulent days, then 30 very calm ones, then a 2% excess move.
    rng = np.random.default_rng(1)
    smh = np.zeros(91)
    nvda = np.concatenate([rng.normal(0, 0.03, 60), rng.normal(0, 0.002, 30), [0.02]])
    idx = pd.bdate_range("2026-01-01", periods=91)
    rets = pd.DataFrame({"NVDA": nvda, config.SECTOR_BENCHMARK: smh}, index=idx)
    last = attribution.flag_notable(rets, window=60).iloc[-1]
    assert abs(last["z"]) < 2          # vs the 60-day norm it looks ordinary...
    assert abs(last["z_ewma"]) >= 2    # ...but it is unusual for the calm recent regime
    assert last["notable"] and last["notable_by"] == "EWMA"


def test_ewma_uses_only_past_days():
    r = _returns(nvda_last=0.30, smh_last=0.0)
    f = attribution.flag_notable(r)
    r2 = _returns(nvda_last=0.01, smh_last=0.0)
    f2 = attribution.flag_notable(r2)
    # the last day's own move must not change its own yardstick
    assert np.isclose(f["excess"].iloc[-1] / f["z_ewma"].iloc[-1],
                      f2["excess"].iloc[-1] / f2["z_ewma"].iloc[-1])


def test_report_names_the_rule_that_fired():
    from recap import report
    assert report._rules("EWMA") == "unusual vs EWMA only"
    assert report._rules("60-day, EWMA") == "unusual vs 60-day and EWMA"
    assert report._rules("5% move") == "move above 5%"
