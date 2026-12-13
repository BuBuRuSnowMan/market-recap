"""Headlines from Google News RSS search: WSJ, Reuters, Bloomberg, CNBC, FT...

Free and keyless, but headline + link only (paywalls still apply), and Google's
terms allow it for personal, non-commercial use. Fine for a personal recap.
Also used for peer news (AMD, TSMC, ...), tagged with category "peer".

Timestamp caveat: Google's date can be a "last updated" time, and for older
stories often a date with no time (it then shows as 08:00 UTC). Such items
are labelled in the report, and Finnhub (true publish times) ranks above them.
"""
import calendar
import time
from datetime import datetime, timedelta, timezone

import feedparser

from recap import config
from recap.models import NewsItem, SourceResult
from recap.sources import _http

NAME = "Google News"
SEARCH_URL = "https://news.google.com/rss/search"
PEER_HEADLINES_EACH = 3  # keep peer news short so NVDA's own news stays on top


def search(query: str, start: datetime, end: datetime) -> list[NewsItem]:
    """Headlines matching `query` published in [start, end). Public: eventstudy/news.py uses it too."""
    # Google's after:/before: filters work in whole days, so we ask for a
    # slightly wider range, then cut to the exact window by timestamp.
    after = (start - timedelta(days=1)).date().isoformat()
    before = (end + timedelta(days=1)).date().isoformat()
    params = {"q": f"{query} after:{after} before:{before}",
              "hl": "en-US", "gl": "US", "ceid": "US:en"}
    feed = feedparser.parse(_http.get(SEARCH_URL, params=params).content)

    items = []
    for entry in feed.entries:
        if not entry.get("published_parsed"):
            continue
        published = datetime.fromtimestamp(calendar.timegm(entry.published_parsed), tz=timezone.utc)
        if not (start <= published < end):
            continue
        publisher = entry.get("source", {}).get("title", "")
        title = entry.title
        # Google appends " - Publisher" to every title; strip it since we keep it separately.
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -len(publisher) - 3]
        date_only = (published.hour, published.minute, published.second) == (8, 0, 0)
        note = "Google gave a date only; this story may not be from this session." if date_only else ""
        items.append(NewsItem(published, NAME, title.strip(), entry.get("link", ""), publisher,
                              detail=note))
    return items


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    try:
        result.items += search(f'"{config.COMPANY_NAME}" OR {config.TICKER}', start, end)
    except Exception as exc:
        result.error = str(exc)
        return result

    errors = []
    for peer_ticker, peer_name in config.PEERS.items():
        time.sleep(1)  # be polite: Google answers rapid repeat queries with HTTP 429
        try:
            peer_items = search(f'"{peer_name}" stock', start, end)[:PEER_HEADLINES_EACH]
        except Exception as exc:
            errors.append(f"{peer_ticker}: {exc}")
            continue
        for item in peer_items:
            result.items.append(NewsItem(item.published, NAME, f"[{peer_ticker}] {item.title}",
                                         item.url, item.publisher, "peer", item.detail))
    if errors:
        result.error = "peer searches failed: " + "; ".join(errors)
    return result
