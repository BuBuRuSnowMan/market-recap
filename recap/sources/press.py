"""NVIDIA's own press releases, from the official newsroom RSS feed.

Limitation: the feed holds only the latest ~20 releases, so it's great for the
daily run but can't explain moves from years ago (SEC 8-Ks cover the big ones).
"""
import calendar
from datetime import datetime, timezone

import feedparser

from recap.models import NewsItem, SourceResult
from recap.sources import _http

NAME = "NVIDIA press releases"
FEED_URL = "https://nvidianews.nvidia.com/releases.xml"


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    try:
        # Download with our own timeout, then let feedparser only parse.
        # feedparser.parse(url) would download with no timeout at all.
        feed = feedparser.parse(_http.get(FEED_URL).content)
    except Exception as exc:
        result.error = str(exc)
        return result

    for entry in feed.entries:
        if not entry.get("published_parsed"):
            continue
        # calendar.timegm reads the struct as UTC (time.mktime would wrongly use local time)
        published = datetime.fromtimestamp(calendar.timegm(entry.published_parsed), tz=timezone.utc)
        if start < published <= end:
            result.items.append(NewsItem(published, NAME, entry.title.strip(),
                                         entry.get("link", ""), "NVIDIA", "press"))
    return result
