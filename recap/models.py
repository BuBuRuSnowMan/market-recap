"""The one shape every news source must return.

WHY: Six sources return six different formats (JSON, RSS, DataFrames). If each
one is converted into the same small `NewsItem` right at the edge, everything
downstream (filtering by time, ranking, writing the report) is written once and
doesn't care where an item came from. This is the "adapter" pattern.
"""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class NewsItem:
    published: datetime  # always timezone-aware (UTC); naive datetimes cause silent bugs
    source: str          # which feed: "SEC", "Press release", "Google News", ...
    title: str
    url: str = ""
    publisher: str = ""  # e.g. "The Wall Street Journal" when the feed tells us
    category: str = "news"  # filing | press | analyst | news | peer | macro
    detail: str = ""


@dataclass
class SourceResult:
    """What one source returned, plus any error, so one failure never kills the run."""
    name: str
    items: list[NewsItem] = field(default_factory=list)
    error: str = ""
