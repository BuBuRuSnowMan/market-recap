"""The read-aloud text must contain nothing a speech engine stumbles over."""
import re
from datetime import datetime, timezone

import pandas as pd

from recap import spoken
from recap.models import NewsItem


def test_headline_symbols_become_words():
    assert spoken.clean("Nvidia beats Q3, revenue up 62% to $57bn | WSJ") == \
        "Nvidia beats quarter 3, revenue up 62 percent to 57 billion dollars WSJ"
    assert spoken.clean("[AMD] AMD & OpenAI sign deal") == "About A M D: AMD and OpenAI sign deal"


def test_full_recap_has_no_markdown_or_symbols():
    day = pd.Timestamp("2026-11-23")
    flags = pd.DataFrame({"ret": [0.3148], "bench_ret": [0.1503], "excess": [0.1645],
                          "z": [8.4], "notable": [True]}, index=[day])
    returns = pd.DataFrame({"QQQ": [0.07], "SPY": [0.0471], "SMH": [0.1503]}, index=[day])
    t = datetime(2026, 11, 23, 14, tzinfo=timezone.utc)
    news = [NewsItem(t, "SEC EDGAR", "8-K filed: executive/director change", "https://x", "SEC", "filing"),
            NewsItem(t, "Google News", "Huang returns as CEO; shares +30%", "https://y", "The Wall Street Journal")]
    text = spoken.build(day, flags, returns, news)
    assert "Nvidia rose 31.5 percent" in text
    assert "beat its sector by 16.4 percentage points" in text  # 0.1645 rounds to 16.4
    assert not re.search(r"[%$|*#\[\]<>`]|https?:", text)
