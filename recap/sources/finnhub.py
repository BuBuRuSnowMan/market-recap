"""Finnhub company news (free tier): ~1 year of NVDA-tagged news with summaries.

Needs a free key from https://finnhub.io/register. Without one this source is
skipped with a note in the report rather than crashing.
"""
from datetime import datetime, timedelta, timezone

from recap import config
from recap.models import NewsItem, SourceResult
from recap.sources import _http

NAME = "Finnhub"
URL = "https://finnhub.io/api/v1/company-news"


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    if not config.FINNHUB_API_KEY:
        result.error = "skipped: set FINNHUB_API_KEY to enable"
        return result
    try:
        params = {"symbol": config.TICKER,
                  "from": (start - timedelta(days=1)).date().isoformat(),
                  "to": end.date().isoformat(),
                  "token": config.FINNHUB_API_KEY}
        rows = _http.get(URL, params=params).json()
    except Exception as exc:
        # requests puts the full URL (with our key!) in some error messages.
        # Never let a secret leak into a report that gets committed.
        result.error = str(exc).replace(config.FINNHUB_API_KEY, "***")
        return result

    for row in rows:
        published = datetime.fromtimestamp(row["datetime"], tz=timezone.utc)
        if start < published <= end:
            result.items.append(NewsItem(published, NAME, row.get("headline", "").strip(),
                                         row.get("url", ""), row.get("source", ""), "news",
                                         row.get("summary", "")[:300]))
    return result
