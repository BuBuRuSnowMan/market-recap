"""Decide which days are notable, and which news belongs to a day.

WHY this file has no network calls: pure functions (data in, data out) are
easy to test. tests/test_attribution.py checks this logic with made-up numbers
in milliseconds, without depending on Yahoo being up.
"""
import re
from dataclasses import replace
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
                 abs_threshold: float = config.ABS_MOVE_THRESHOLD,
                 ewma_lambda: float = config.EWMA_LAMBDA) -> pd.DataFrame:
    """Add excess return, z-scores, a `notable` flag and which rule(s) fired (`notable_by`).

    Two volatility yardsticks for the excess return, both from PAST days only:
    - 60-day standard deviation: "unusual vs the norm".
    - EWMA (RiskMetrics, lambda 0.94, half-life ~11 days): "unusual for now".
      Each day's variance = lambda x yesterday's + (1 - lambda) x yesterday's
      squared excess, so recent days weigh most.
    """
    out = pd.DataFrame(index=returns.index)
    out["ret"] = returns[ticker]
    out["bench_ret"] = returns[benchmark]
    out["excess"] = out["ret"] - out["bench_ret"]
    # shift(1): today's volatility estimate must use only PAST days. Including
    # today would let a huge move inflate its own yardstick and hide itself.
    vol = out["excess"].rolling(window, min_periods=window // 2).std().shift(1)
    out["z"] = out["excess"] / vol
    # adjust=False gives the recursive RiskMetrics form; shift(1) keeps today out.
    ewma_var = (out["excess"] ** 2).ewm(alpha=1 - ewma_lambda, adjust=False).mean().shift(1)
    out["z_ewma"] = out["excess"] / ewma_var.pow(0.5)
    by_60 = out["z"].abs() >= z_threshold
    by_ewma = out["z_ewma"].abs() >= z_threshold
    by_abs = out["ret"].abs() >= abs_threshold
    out["notable"] = by_60 | by_ewma | by_abs
    out["notable_by"] = [", ".join(r for r, hit in (("60-day", a), ("EWMA", b), ("5% move", c)) if hit)
                         for a, b, c in zip(by_60, by_ewma, by_abs)]
    return out


@lru_cache(maxsize=1)
def _nyse_closes() -> pd.Series:
    """Official NYSE close time (UTC) for every session, early closes included.

    WHY a calendar library instead of "4pm": the day after Thanksgiving and
    Christmas Eve close at 1pm ET. Hard-coding 4pm would credit 1-4pm news to
    the wrong day. Exchange calendars are fiddly; a maintained library beats
    a hand-written list of holidays.
    """
    return _nyse_schedule()["market_close"]


@lru_cache(maxsize=1)
def _nyse_schedule() -> pd.DataFrame:
    return mcal.get_calendar("XNYS").schedule("1999-01-01", "2035-12-31")


def market_open(day: pd.Timestamp) -> datetime:
    """When the market opened on `day`, in UTC (9:30am New York)."""
    return _nyse_schedule()["market_open"].loc[pd.Timestamp(day.date())].to_pydatetime()


def time_known(item: NewsItem) -> bool:
    """False for Google stories that came with a date but no time of day."""
    return not (item.source == "Google News" and "date only" in item.detail)


def market_phase(item: NewsItem, day: pd.Timestamp) -> str:
    """Which part of the session window the news landed in.

    The window is [previous close, this close), so a story is either
    "after the previous close" / "before the open" (it can only show up in the
    overnight gap) or "during the session" (it can show up in the intraday move).
    """
    if not time_known(item):
        return "time unknown"
    if item.published >= market_open(day):
        return "during the session"
    # Both of these feed the overnight gap; naming them apart reads more naturally.
    local_day = item.published.astimezone(config.MARKET_TZ).date()
    return "before the open" if local_day == day.date() else "after the previous close"


LATE_MINUTES = 15  # news this close to the close had little time to be priced in


def late_in_session(item: NewsItem, day: pd.Timestamp) -> bool:
    """News in the final minutes before the close: flag it, the price may not reflect it yet."""
    if not time_known(item):
        return False
    close = market_close(day)
    return close - timedelta(minutes=LATE_MINUTES) <= item.published < close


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


# Words that appear in most headlines and so say nothing about WHICH story it is.
_GENERIC = set(COMPANY_WORDS + ("huang", "jensen")) | {
    "the", "and", "for", "with", "from", "that", "this", "its", "after", "over",
    "into", "amid", "says", "said", "new", "stock", "stocks", "shares", "share",
    "market", "markets", "chip", "chips", "chipmaker", "maker", "report", "what",
    "how", "why", "will", "could", "may", "about", "are", "has", "have", "was",
    # common English stopwords of 3+ letters (2-letter words are dropped by length)
    "but", "not", "all", "can", "than", "then", "they", "their", "them", "more",
    "most", "just", "now", "out", "off", "you", "your", "who", "which", "when",
    "while", "were", "been", "being", "here", "there", "these", "those", "would",
    "should", "into", "onto", "upon", "also", "still", "yet", "per", "via"}
MIN_SHARED_WORDS = 3   # two headlines must share at least this many distinctive words...
MIN_JACCARD = 0.5      # ...and at least half of their combined distinctive words (review, 14 Dec)
STORY_CATEGORIES = ("news", "peer")  # only media coverage is clustered; filings stay separate
MAX_BREADTH = 3        # 3+ write-ups all count the same, so a wire story copied 20 times can't dominate
TOP_STORIES = 5        # what the spoken recap reads out


def _key_words(title: str) -> frozenset[str]:
    words = re.findall(r"[a-z0-9]+", title.lower().replace("'s", ""))
    return frozenset(w for w in words if len(w) > 2 and w not in _GENERIC)


# Portals that mostly re-post other newsrooms' articles: they never count as breadth.
AGGREGATORS = ("yahoo", "nasdaq", "msn", "aol", "investing.com", "marketscreener",
               "tradingview", "morningstar", "seeking alpha", "google")


def is_aggregator(outlet: str) -> bool:
    return any(a in outlet.lower() for a in AGGREGATORS)


def same_story(a: NewsItem, b: NewsItem) -> bool:
    """Cheap, predictable test: two headlines share most of their distinctive words.

    It under-merges on purpose (the same event in different words stays split);
    the daily Claude task does the semantic merge. Over-merging would hide news.
    """
    wa, wb = _key_words(a.title), _key_words(b.title)
    shared = len(wa & wb)
    return shared >= MIN_SHARED_WORDS and shared / len(wa | wb) >= MIN_JACCARD


def _first_release(story: NewsItem, other: NewsItem) -> NewsItem:
    """Keep the EARLIEST known publish time of a merged story (its first release).

    A date-only Google stamp never wins over a real time, and a real time
    replaces a date-only stamp.
    """
    if not time_known(other):
        return story
    if not time_known(story) or other.published < story.published:
        return replace(story, published=other.published, detail="" if not time_known(story) else story.detail)
    return story


def cluster_stories(items: list[NewsItem]) -> list[NewsItem]:
    """Merge media items about the same story into one, listing the other outlets.

    `items` must already be best-first: the first item of a group represents it.
    """
    stories: list[NewsItem] = []
    for item in items:
        if item.category in STORY_CATEGORIES:
            for n, story in enumerate(stories):
                if story.category == item.category and same_story(story, item):
                    story = stories[n] = _first_release(story, item)
                    new = tuple(o for o in item.outlets if o not in story.outlets)
                    # Only a NEW, independent newsroom adds breadth. The same outlet
                    # seen twice (Finnhub + Google copies) or a syndicator re-posting
                    # someone else's article (Yahoo, Nasdaq, MSN) adds nothing.
                    gained = sum(1 for o in new if not is_aggregator(o))
                    stories[n] = replace(story, also=story.also + new,
                                         write_ups=story.write_ups + min(gained, item.write_ups))
                    break
            else:
                stories.append(item)
        else:
            stories.append(item)
    return stories


def _base_score(i: NewsItem):
    top_tier = any(p in i.publisher.lower() for p in TOP_TIER_PUBLISHERS)
    # Finnhub has true publish times; Google's can be update times. Prefer the former.
    reliable_time = i.source != "Google News"
    return (CATEGORY_RANK.get(i.category, 0), names_company(i), top_tier, reliable_time, i.published)


def _score(i: NewsItem):
    # Breadth of coverage: a story many newsrooms wrote up reached more investors.
    # Count distinct write-ups, not outlets: a Motley Fool piece syndicated word
    # for word on Nasdaq and Yahoo is one article, not three independent reports.
    # It ranks after relevance (names the company) but before outlet prestige.
    breadth = min(i.write_ups, MAX_BREADTH)
    cat, named, *rest = _base_score(i)
    return (cat, named, breadth, *rest)


def is_hidden_gem(i: NewsItem) -> bool:
    """A single-outlet story from a top-tier outlet that names the company: possibly a scoop."""
    return (i.category == "news" and i.write_ups == 1 and names_company(i)
            and any(p in i.publisher.lower() for p in TOP_TIER_PUBLISHERS))


def _reserve_gem_slot(ranked: list[NewsItem]) -> list[NewsItem]:
    """Breadth favours widely-copied stories, so keep one top-5 slot for a possible scoop."""
    spoken = [n for n, i in enumerate(ranked) if i.category not in ("insider", "peer")]
    if len(spoken) <= TOP_STORIES:
        return ranked
    top, rest = spoken[:TOP_STORIES], spoken[TOP_STORIES:]
    if any(is_hidden_gem(ranked[n]) for n in top):
        return ranked
    gem = next((n for n in rest if is_hidden_gem(ranked[n])), None)
    if gem is None:
        return ranked
    out = ranked[:]
    item = out.pop(gem)
    out.insert(top[-1], item)  # becomes the last of the top 5
    return out


def rank_and_dedupe(items: list[NewsItem]) -> list[NewsItem]:
    """Drop duplicates and TV segments, group stories, then sort the most explanatory first.

    Steps: exact dedupe -> cluster same-story headlines ("Reported by A, B, C")
    -> rank (category, names company, breadth, outlet, time) -> cap media
    stories per outlet -> reserve one top-5 slot for a single-outlet scoop.
    Stories beyond the per-outlet cap move to the end, not deleted, so they
    still appear in the full Markdown report.
    """
    seen: dict[str, int] = {}
    unique: list[NewsItem] = []
    # Visit sources with true publish times first, so when the same story comes
    # from Finnhub and Google, the copy we keep has the trustworthy timestamp.
    # sorted() is stable, so the original order is kept within each group.
    for item in sorted(items, key=lambda i: i.source == "Google News"):
        key = "".join(ch for ch in item.title.lower() if ch.isalnum())[:80]
        if not key or is_tv_segment(item):
            continue
        if key in seen:  # identical headline from another outlet: remember the outlet
            kept = _first_release(unique[seen[key]], item)
            if item.publisher and item.publisher not in kept.outlets:
                kept = replace(kept, also=kept.also + (item.publisher,))
            unique[seen[key]] = kept
            continue
        seen[key] = len(unique)
        unique.append(item)

    stories = cluster_stories(sorted(unique, key=_base_score, reverse=True))

    ranked, overflow, per_outlet = [], [], {}
    for item in sorted(stories, key=_score, reverse=True):
        # The cap stops one outlet filling the list with its OWN stories; a story
        # several outlets carried is breadth, not dominance, so it is exempt.
        if item.category == "news" and item.write_ups == 1:
            outlet = item.publisher.strip().lower()
            per_outlet[outlet] = per_outlet.get(outlet, 0) + 1
            if per_outlet[outlet] > MAX_PER_PUBLISHER:
                overflow.append(item)
                continue
        ranked.append(item)
    return _reserve_gem_slot(ranked) + overflow


def previous_trading_day(index: pd.DatetimeIndex, day: pd.Timestamp) -> pd.Timestamp:
    pos = index.get_loc(day)
    if pos == 0:
        return day - timedelta(days=1)
    return index[pos - 1]
