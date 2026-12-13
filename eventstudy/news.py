"""News coverage for any company and date window, as a table.

Reuses the recap's adapters (recap/sources), so both tools parse feeds the same
way and a fix in one place fixes both.
- Google News RSS: keyless; headlines from WSJ, Reuters, CNBC, NYT, ...
  Older stories often carry a date with no time (shown as 08:00 UTC); the
  `date_only` column marks them so you don't over-read their timing.
- Finnhub: exact publish times and a short summary; needs FINNHUB_API_KEY
  (a Codespaces secret). Skipped with a message if the key is missing.
"""
from datetime import datetime, time, timedelta, timezone

import pandas as pd

from recap import config
from recap.sources import finnhub, google_news

COLUMNS = ["published_et", "source", "publisher", "title", "url", "date_only", "detail"]


def _utc(d, end_of_day: bool = False) -> datetime:
    """A date or timestamp -> timezone-aware UTC datetime (New York time if no zone)."""
    ts = pd.Timestamp(d)
    if ts.tzinfo is None:
        if end_of_day and ts.time() == time(0):
            ts += timedelta(days=1)  # treat an end *date* as inclusive
        ts = ts.tz_localize(config.MARKET_TZ)
    return ts.tz_convert(timezone.utc).to_pydatetime()


def company_news(ticker: str, name: str, start, end, query: str | None = None) -> pd.DataFrame:
    """All headlines about one company between `start` and `end` (dates are New York time).

    `end` given as a plain date is inclusive: ("2026-11-19", "2026-11-23") covers
    the whole of 23 November. `query` overrides the Google search terms, e.g.
    '"Jensen Huang" resign'.
    """
    start_utc, end_utc = _utc(start), _utc(end, end_of_day=True)
    items, problems = [], []
    try:
        items += google_news.search(query or f'"{name}" OR {ticker}', start_utc, end_utc)
    except Exception as exc:
        problems.append(f"Google News: {exc}")
    if config.FINNHUB_API_KEY:
        try:
            items += finnhub.company_news(ticker, start_utc, end_utc)
        except Exception as exc:
            problems.append(f"Finnhub: {exc}")
    else:
        problems.append("Finnhub skipped: set FINNHUB_API_KEY to include it")
    for p in problems:
        print(p)

    rows = [{
        "published_et": pd.Timestamp(i.published).tz_convert(config.MARKET_TZ),
        "source": i.source,
        "publisher": i.publisher,
        "title": i.title,
        "url": i.url,
        "date_only": i.detail.startswith("Google gave a date only"),
        "detail": "" if i.detail.startswith("Google gave a date only") else i.detail,
    } for i in items]
    df = pd.DataFrame(rows, columns=COLUMNS)
    # The same story often arrives from both feeds. Keep the Finnhub copy: it has the
    # exact publish time. "Finnhub" sorts before "Google News", so it comes first.
    df["_key"] = df["title"].str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
    df = (df.sort_values("source", kind="stable")
            .drop_duplicates("_key").drop(columns="_key"))
    return df.sort_values("published_et").reset_index(drop=True)


def news_counts(ticker: str, name: str, start, end, query: str | None = None) -> pd.Series:
    """Headlines per calendar day (New York time): a quick "news intensity" series."""
    df = company_news(ticker, name, start, end, query)
    return df.groupby(df["published_et"].dt.date).size().rename("headlines")
