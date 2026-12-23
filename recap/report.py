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
    if attribution.late_in_session(i, day):
        when += ", limited time to price in"
    outlets = [o for o in i.outlets if o not in ("SEC", "NVIDIA")]
    who = f" ({', '.join(outlets)})" if outlets else ""
    title = f"[{i.title}]({i.url})" if i.url else i.title
    line = f"- **{i.category}** · {when} · {title}{who}"
    if i.detail:
        line += f"\n  > {i.detail}"
    return line


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{x:+.2%}"


def _rules(by: str) -> str:
    """Say which rule fired: 'unusual vs EWMA only', 'unusual vs 60-day and EWMA', ..."""
    parts = by.split(", ")
    vol = [p for p in parts if p in ("60-day", "EWMA")]
    out = []
    if vol:
        out.append("unusual vs " + " and ".join(vol) + (" only" if len(vol) == 1 else ""))
    if "5% move" in parts:
        out.append("move above 5%")
    return "; ".join(out)


def _context_lines(extra: pd.DataFrame | None, day: pd.Timestamp) -> list[str]:
    """One line of extra yardsticks: vs the S&P 500, beta-adjusted, volume."""
    if extra is None or day not in extra.index:
        return []
    m = extra.loc[day]
    beta = f"{m['beta']:.2f}" if pd.notna(m["beta"]) else "n/a"
    mbeta = f"{m['beta_market']:.2f}" if pd.notna(m["beta_market"]) else "n/a"
    rel = f"{m['rel_volume']:.1f}x its 20-day average" if pd.notna(m["rel_volume"]) else "n/a"
    unusual = " (unusual: more than 2 std devs above normal)" if m["unusual_volume"] else ""
    return [f"Vs the S&P 500 (SPY): {_pct(m['excess_market'])}; beta-adjusted "
            f"(60-day market beta {mbeta}): {_pct(m['beta_excess_market'])}. "
            f"Beta-adjusted excess vs {config.SECTOR_BENCHMARK} (60-day beta {beta}): "
            f"{_pct(m['beta_excess'])}. Volume: {rel}{unusual}.", ""]


def _split_lines(split: pd.DataFrame | None) -> list[str]:
    if split is None:
        return []
    head = "| | " + " | ".join(split.columns) + " |"
    rows = [f"| {name} | " + " | ".join(_pct(v) for v in split.loc[name]) + " |" for name in split.index]
    return ["**Where the move happened** (overnight = previous close to open; "
            "intraday = open to close)", "", head, "|---|---|---|---|", *rows, ""]


def _gap_lines(gaps: list[pd.Timestamp], day: pd.Timestamp) -> list[str]:
    """Warning at the top when price data is missing for any recent session."""
    if not gaps:
        return []
    names = ", ".join(f"{g:%a %d %b %Y}" for g in gaps)
    return [f"> ⚠️ **Data gap:** no official prices for {names} (Yahoo Finance left the "
            "session out and our price archive has no copy). Returns that span a missing "
            "session are shown as n/a rather than as a multi-day move; volatility, beta "
            "and the chart's ex-NVDA line use the remaining days.", ""]


def build(day: pd.Timestamp, flags: pd.DataFrame, returns: pd.DataFrame,
          news: list[NewsItem], results: list[SourceResult], chart_file: str,
          next_earnings: datetime | None, split: pd.DataFrame | None = None,
          extra: pd.DataFrame | None = None,
          gaps: list[pd.Timestamp] | None = None) -> tuple[str, str]:
    """Return (markdown report, one-paragraph summary message)."""
    row = flags.loc[day]
    t, b = config.TICKER, config.SECTOR_BENCHMARK
    gaps = gaps or []
    if pd.isna(row["ret"]) or pd.isna(row["bench_ret"]):
        # The move can't be measured (a session next to it is missing), so we
        # neither call it normal nor notable.
        verdict = "DATA GAP: move not measured"
    elif row["notable"]:
        verdict = f"NOTABLE MOVE ({_rules(row['notable_by'])})"
    else:
        verdict = "Normal day"
    z = f"{row['z']:+.1f}" if pd.notna(row["z"]) else "n/a"
    ze = f"{row['z_ewma']:+.1f}" if pd.notna(row.get("z_ewma")) else "n/a"

    bench_lines = "\n".join(f"| {col} | {_pct(returns.loc[day, col])} |" for col in [*config.BENCHMARKS, config.SECTOR_BENCHMARK])
    lines = [
        f"# {config.COMPANY_NAME} ({t}) daily recap: {day:%A %d %B %Y}",
        "",
        *_gap_lines(gaps, day),
        f"**{verdict}.** {t} {_pct(row['ret'])} vs {b} {_pct(row['bench_ret'])} "
        f"(excess {_pct(row['excess'])}, z-score {z} vs 60-day, {ze} vs EWMA).",
        "",
        *_context_lines(extra, day),
        "| Ticker | Return |", "|---|---|", f"| **{t}** | **{_pct(row['ret'])}** |", bench_lines,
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
    gap_note = f" Data gap: {', '.join(f'{g:%d %b}' for g in gaps)} missing." if gaps else ""
    message = (f"{t} {_pct(row['ret'])} on {day:%d %b} vs {b} {_pct(row['bench_ret'])} "
               f"({verdict.lower()}).{gap_note} Top item: {top}.")
    return "\n".join(lines), message
