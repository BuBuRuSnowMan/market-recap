"""A read-aloud version of the daily recap, for text-to-speech.

WHY a separate file instead of cleaning up the Markdown: the two have different
readers. The Markdown is for eyes (tables, links, the chart). This is for ears:
whole sentences, no symbols, numbers said the way a person would say them.
Mixing both into one file would make each worse.
"""
import re
from datetime import datetime

import pandas as pd

from recap import attribution, config
from recap.models import NewsItem

MAX_STORIES = attribution.TOP_STORIES  # a listener can hold about five items; the Markdown keeps the full list

# How each ticker should sound.
SPOKEN_NAMES = {
    "NVDA": "Nvidia",
    "SMH": "the semiconductor E T F",
    "SMH ex-NVDA": "the semiconductor E T F excluding Nvidia",
    "QQQ": "the Nasdaq 100",
    "SPY": "the S and P 500",
    "AMD": "A M D",
    "TSM": "T S M C",
    "AVGO": "Broadcom",
    "MSFT": "Microsoft",
    "META": "Meta",
}


# Abbreviations a speech engine would spell out letter by letter.
PUBLISHERS = {"WSJ": "The Wall Street Journal", "FT": "The Financial Times", "NYT": "The New York Times"}


def _pct(x: float) -> str:
    """0.0156 -> '1.6 percent'. One decimal is plenty when listening."""
    return f"{abs(x) * 100:.1f} percent"


def _signed(r: float) -> str:
    """0.021 -> 'plus 2.1 percent'; spoken signs, so overnight vs intraday is unambiguous."""
    if abs(r) < 0.0005:
        return "nothing"
    return f"{'plus' if r > 0 else 'minus'} {_pct(r)}"


def _move(name: str, r: float) -> str:
    if pd.isna(r):  # never let "nan" reach the speech engine
        return f"Data for {name[0].lower() + name[1:]} was not available"
    if abs(r) < 0.0005:
        return f"{name} was flat"
    return f"{name} {'rose' if r > 0 else 'fell'} {_pct(r)}"


UNITS = {"bn": "billion", "m": "million", "billion": "billion", "million": "million", "trillion": "trillion"}


def clean(text: str) -> str:
    """Turn a headline into something a speech engine reads smoothly."""
    text = re.sub(r"^\[([A-Z]+)\]\s*", lambda m: f"About {SPOKEN_NAMES.get(m[1], m[1])}: ", text)
    # "$2.68 vs" -> "2.68 dollars vs"; "$200 Billion" -> "200 billion dollars".
    # The unit and its space are one optional group, so a bare amount keeps the space after it.
    text = re.sub(r"\$(\d[\d,.]*)(?:\s*(billion|million|trillion|bn|m)\b)?",
                  lambda m: f"{m[1]} {UNITS.get((m[2] or '').lower(), '')} dollars".replace("  ", " "),
                  text, flags=re.IGNORECASE)
    text = re.sub(r"(?<![\w.])\+(\d)", r"plus \1", text)
    text = re.sub(r"(?<![\w.])-(\d)", r"minus \1", text)
    text = re.sub(r"\bEPS\b", "earnings per share", text)
    text = re.sub(r"^8-K filed:\s*", "", text)  # the filing type is said separately
    text = text.replace("/", " or ")
    text = text.replace("%", " percent").replace("&", " and ").replace("->", " to ")
    text = re.sub(r"\bQ([1-4])\b", r"quarter \1", text)
    text = re.sub(r"\bNVDA\b", "Nvidia", text)
    text = re.sub(r"[|*_#<>\[\]{}~^`\"“”]", " ", text)  # symbols TTS reads out loud or chokes on
    text = text.replace("’", "'")
    return re.sub(r"\s+", " ", text).strip(" -:;")


def spoken_time(t: datetime, day: pd.Timestamp) -> str:
    """When a story came out, as a listener would say it, in New York time.

    7:05 -> "at 7:05 in the morning"; previous evening -> "yesterday at 6:10 in the
    evening"; over a weekend -> "on Saturday at ...". Morning/afternoon/evening
    instead of "a m / p m", which speech engines read inconsistently.
    """
    local = t.astimezone(config.MARKET_TZ)
    h, m = local.hour, local.minute
    part = ("at night" if h < 5 else "in the morning" if h < 12
            else "in the afternoon" if h < 17 else "in the evening" if h < 21 else "at night")
    clock = f"{(h % 12) or 12}" + (f":{m:02d}" if m else "")
    if h == 12 and m == 0:
        clock, part = "noon", ""
    days_back = (day.date() - local.date()).days
    when = "" if days_back == 0 else "yesterday " if days_back == 1 else f"on {local:%A} "
    return f"{when}at {clock} {part}".strip()


def _story(i: NewsItem, day: pd.Timestamp | None = None) -> str:
    text = _story_body(i)
    if day is None:
        return text
    if attribution.market_phase(i, day) == "time unknown":
        return text
    when = spoken_time(i.published, day)
    return f"{when[0].upper()}{when[1:]}. {text}"


def _story_body(i: NewsItem) -> str:
    title = clean(i.title).rstrip(".!?")
    if i.category == "filing" and i.source == "SEC EDGAR":
        return f"In a filing with the S E C: {title}."
    if i.category == "analyst":
        return f"Analyst action: {title}."
    if i.publisher and i.publisher not in ("SEC", "NVIDIA"):
        names = [PUBLISHERS.get(o, clean(o)) for o in i.outlets]
        if len(names) == 1:
            who = names[0]
        elif len(names) <= 3:
            who = ", ".join(names[:-1]) + " and " + names[-1]
        else:
            who = f"{names[0]}, {names[1]} and {len(names) - 2} other outlets"
        return f"From {who}: {title}."
    return f"{title}."


def build(day: pd.Timestamp, flags: pd.DataFrame, returns: pd.DataFrame,
          news: list[NewsItem], split: pd.DataFrame | None = None) -> str:
    row = flags.loc[day]
    name = SPOKEN_NAMES.get(config.TICKER, config.COMPANY_NAME)
    sector = SPOKEN_NAMES[config.SECTOR_BENCHMARK]
    gap = row["excess"] * 100

    lines = [f"{name} daily recap for {day:%A, %B} {day.day}, {day.year}.", ""]
    lines.append(f"{_move(name, row['ret'])}. {_move(sector[0].upper() + sector[1:], row['bench_ret'])}.")
    if pd.isna(gap):
        lines.append("So the comparison with its sector is not available today.")
    elif abs(gap) >= 0.05:
        verb = "beat" if gap > 0 else "lagged"
        lines.append(f"So {name} {verb} its sector by {abs(gap):.1f} percentage points.")
    if row["notable"]:
        lines.append("That is a notable move, outside its normal range.")
    elif pd.isna(gap):
        pass  # no excess return, so no verdict on normal vs notable
    else:
        lines.append("That is within its normal range.")

    if split is not None and split.loc[config.TICKER].notna().all():
        on, intra = split.loc[config.TICKER, "Overnight"], split.loc[config.TICKER, "Intraday"]
        lines.append(f"Of {name}'s move, {_signed(on)} came overnight, before the open, "
                     f"and {_signed(intra)} during the session.")
    if split is not None and split.loc[config.SECTOR_BENCHMARK].notna().all():
        b_on = split.loc[config.SECTOR_BENCHMARK, "Overnight"]
        b_intra = split.loc[config.SECTOR_BENCHMARK, "Intraday"]
        lines.append(f"For {sector}, {_signed(b_on)} came overnight and {_signed(b_intra)} during the session.")

    others = [c for c in config.BENCHMARKS if c != config.SECTOR_ETF]
    market = ", and ".join(_move(SPOKEN_NAMES.get(c, c), returns.loc[day, c]) for c in others)
    lines += [f"In the wider market, {market}.", ""]

    stories = [i for i in news if i.category not in ("insider", "peer")][:MAX_STORIES]
    if stories:
        lines.append(f"Here {'is the top story' if len(stories) == 1 else f'are the top {len(stories)} stories'}"
                     " that may explain the move, grouped by when they first came out.")
        # One numbered line per story, under the part of the window it landed in,
        # in time order. Overnight news can only explain the gap at the open;
        # session news can explain the move from open to close.
        groups = [("after the previous close", "before the open"), ("during the session",), ("time unknown",)]
        headings = ["Overnight news, after the previous close and before the open:",
                    "During the session:", "Time not known:"]
        n = 0
        for phases, heading in zip(groups, headings):
            group = sorted((i for i in stories if attribution.market_phase(i, day) in phases),
                           key=lambda i: i.published)
            if not group:
                continue
            lines.append(heading)
            for i in group:
                n += 1
                lines.append(f"{n}. {_story(i, day)}")
    else:
        lines.append("No company news was found for this session.")
    lines += ["", "These headlines are possible explanations, not proven causes. End of recap."]
    return "\n".join(lines) + "\n"
