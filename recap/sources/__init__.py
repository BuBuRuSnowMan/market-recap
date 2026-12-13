"""One module per data source. Each exposes `fetch(start, end) -> SourceResult`.

WHY the same function signature everywhere: run_daily.py can loop over a list of
sources without knowing anything about them. Adding a seventh source = one new
file + one line in ALL_SOURCES below.
"""
from recap.sources import analyst, finnhub, google_news, macro, press, sec

ALL_SOURCES = [sec, press, analyst, google_news, finnhub, macro]
