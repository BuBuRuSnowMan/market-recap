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


def company_news(symbol: str, start: datetime, end: datetime) -> list[NewsItem]:
    """News Finnhub tags with `symbol`, published in [start, end). Raises on errors.

    Public so eventstudy/news.py can look up any company, not just NVDA.
    Free tier: North American companies, about one year of history.
    """
    params = {"symbol": symbol,
              "from": (start - timedelta(days=1)).date().isoformat(),
              "to": end.date().isoformat(),
              "token": config.FINNHUB_API_KEY}
    try:
        rows = _http.get(URL, params=params).json()
    except Exception as exc:
        # requests puts the full URL (with our key!) in some error messages.
        # Never let a secret leak into a report that gets committed.
        raise RuntimeError(str(exc).replace(config.FINNHUB_API_KEY, "***")) from None

    items = []
    for row in rows:
        published = datetime.fromtimestamp(row["datetime"], tz=timezone.utc)
        if start <= published < end:
            items.append(NewsItem(published, NAME, row.get("headline", "").strip(),
                                  row.get("url", ""), row.get("source", ""), "news",
                                  row.get("summary", "")[:300]))
    return items


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    if not config.FINNHUB_API_KEY:
        result.error = "skipped: set FINNHUB_API_KEY to enable"
        return result
    try:
        result.items = company_news(config.TICKER, start, end)
    except Exception as exc:
        result.error = str(exc)
    return result
