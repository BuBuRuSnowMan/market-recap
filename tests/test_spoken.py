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


def test_clean_reads_money_and_signs_naturally():
    from recap.spoken import clean
    assert clean("EPS $2.68 vs $2.48 expected (+8.3% surprise)") == \
        "earnings per share 2.68 dollars vs 2.48 dollars expected (plus 8.3 percent surprise)"
    assert clean("Threatens Its $200 Billion Buyback") == "Threatens Its 200 billion dollars Buyback"
    assert clean("S&P 500 -1.2%") == "S and P 500 minus 1.2 percent"


def test_missing_benchmark_never_says_nan():
    """CI once produced 'fell nan percent' when the ETF data glitched."""
    day = pd.Timestamp("2026-12-11")
    nan = float("nan")
    flags = pd.DataFrame({"ret": [0.0156], "bench_ret": [nan], "excess": [nan],
                          "z": [nan], "notable": [False]}, index=[day])
    returns = pd.DataFrame({"QQQ": [0.013], "SPY": [0.003], "SMH": [nan]}, index=[day])
    text = spoken.build(day, flags, returns, [])
    assert "nan" not in text.lower()
    assert "was not available" in text
    assert "comparison with its sector is not available" in text


def test_story_times_are_spoken_naturally():
    day = pd.Timestamp("2026-12-11")
    assert spoken.spoken_time(datetime(2026, 12, 11, 12, 5, tzinfo=timezone.utc), day) == "at 7:05 in the morning"
    assert spoken.spoken_time(datetime(2026, 12, 10, 23, 10, tzinfo=timezone.utc), day) == "yesterday at 6:10 in the evening"
    assert spoken.spoken_time(datetime(2026, 12, 7, 19, 0, tzinfo=timezone.utc), pd.Timestamp("2026-12-08")) == "yesterday at 2 in the afternoon"
    assert spoken.spoken_time(datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc), pd.Timestamp("2026-12-07")) == "on Saturday at 10 in the morning"
