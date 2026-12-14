"""Turn one day's numbers and headlines into a Markdown report and a short message."""
from datetime import datetime

import pandas as pd

from recap import attribution, config
from recap.models import NewsItem, SourceResult

MAX_HEADLINES = 15  # beyond this a reader stops reading; ranking puts the best first
# Everything else still goes in, under a folded section: the evening Claude task
# reads the WHOLE list to find every story, so the cut must not hide any.
MAX_APPENDIX = 100


def _fmt_item(i: NewsItem, day: pd.Timestamp) -> str:
    # First-release time in New York, plus which part of the window it fell in:
    # "before the open" news can only explain the overnight gap.
    phase = attribution.market_phase(i, day)
    when = ("date only" if phase == "time unknown"
            else f"{i.published.astimezone(config.MARKET_TZ):%a %H:%M} ET, {phase}")
    outlets = [o for o in i.outlets if o not in ("SEC", "NVIDIA")]
    who = f" ({', '.join(outlets)})" if outlets else ""
    title = f"[{i.title}]({i.url})" if i.url else i.title
    line = f"- **{i.category}** · {when} · {title}{who}"
    if i.detail:
        line += f"\n  > {i.detail}"
    return line


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{x:+.2%}"


def _split_lines(split: pd.DataFrame | None) -> list[str]:
    if split is None:
        return []
    head = "| | " + " | ".join(split.columns) + " |"
    rows = [f"| {name} | " + " | ".join(_pct(v) for v in split.loc[name]) + " |" for name in split.index]
    return ["**Where the move happened** (overnight = previous close to open; "
            "intraday = open to close)", "", head, "|---|---|---|---|", *rows, ""]


def build(day: pd.Timestamp, flags: pd.DataFrame, returns: pd.DataFrame,
          news: list[NewsItem], results: list[SourceResult], chart_file: str,
          next_earnings: datetime | None, split: pd.DataFrame | None = None) -> tuple[str, str]:
    """Return (markdown report, one-paragraph summary message)."""
    row = flags.loc[day]
    t, b = config.TICKER, config.SECTOR_BENCHMARK
    verdict = "NOTABLE MOVE" if row["notable"] else "Normal day"
    z = f"{row['z']:+.1f}" if pd.notna(row["z"]) else "n/a"

    bench_lines = "\n".join(f"| {col} | {_pct(returns.loc[day, col])} |" for col in [*config.BENCHMARKS, config.SECTOR_BENCHMARK])
    lines = [
        f"# {config.COMPANY_NAME} ({t}) daily recap: {day:%A %d %B %Y}",
        "",
        f"**{verdict}.** {t} {_pct(row['ret'])} vs {b} {_pct(row['bench_ret'])} "
        f"(excess {_pct(row['excess'])}, z-score {z}).",
        "",
        "| Ticker | Return |", "|---|---|", f"| **{t}** | **{row['ret']:+.2%}** |", bench_lines,
        "",
        *_split_lines(split),
        f"![{t} chart]({chart_file})",
        "",
        "## What may explain the move",
        f"News published from the previous close up to this day's close, "
        f"most explanatory first.",
        "",
    ]
    lines += [_fmt_item(i, day) for i in news[:MAX_HEADLINES]] or ["- No matching news found."]
    rest = news[MAX_HEADLINES:MAX_HEADLINES + MAX_APPENDIX]
    if rest:
        lines += ["", f"<details><summary>All other headlines ({len(rest)})</summary>", "",
                  *[_fmt_item(i, day) for i in rest], "", "</details>"]
    if len(news) > MAX_HEADLINES + MAX_APPENDIX:
        lines.append(f"- ...and {len(news) - MAX_HEADLINES - MAX_APPENDIX} more.")

    if next_earnings:
        lines += ["", f"Next earnings: {next_earnings.astimezone(config.MARKET_TZ):%d %b %Y}."]

    lines += ["", "## Data sources", ""]
    for r in results:
        status = f"⚠️ {r.error}" if r.error else "ok"
        lines.append(f"- {r.name}: {len(r.items)} items · {status}")
    lines += ["", "_Rules-based draft: headlines are candidates, not proven causes._", ""]

    top = news[0].title if news else "no matching news"
    message = (f"{t} {_pct(row['ret'])} on {day:%d %b} vs {b} {_pct(row['bench_ret'])} "
               f"({verdict.lower()}). Top item: {top}.")
    return "\n".join(lines), message
