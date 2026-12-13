"""Analyst rating changes and earnings dates, via Yahoo Finance.

Upgrades, downgrades and price-target changes are among the most common
reasons a large-cap stock moves 2-5% on a day with no company news.
"""
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from recap import config
from recap.models import NewsItem, SourceResult

NAME = "Analyst actions"


def _to_utc(ts: pd.Timestamp) -> datetime:
    ts = pd.Timestamp(ts)
    # Yahoo returns rating timestamps without a timezone; they are UTC.
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return ts.to_pydatetime()


def _rating_title(row: pd.Series) -> str:
    action = {"up": "upgrades", "down": "downgrades", "init": "initiates",
              "main": "maintains", "reit": "reiterates"}.get(row["Action"], row["Action"])
    grade = row["ToGrade"]
    if row["Action"] in ("up", "down") and row["FromGrade"]:
        grade += f" (from {row['FromGrade']})"
    title = f"{row['Firm']} {action} {grade}"
    if row.get("currentPriceTarget"):
        prior = row.get("priorPriceTarget") or 0
        arrow = f"${prior:,.0f} -> " if prior else ""
        title += f"; price target {arrow}${row['currentPriceTarget']:,.0f}"
    return title


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    ticker = yf.Ticker(config.TICKER)
    errors = []

    try:
        ratings = ticker.upgrades_downgrades
        for ts, row in (ratings if ratings is not None else pd.DataFrame()).iterrows():
            when = _to_utc(ts)
            if start < when <= end:
                result.items.append(NewsItem(when, NAME, _rating_title(row),
                                             publisher=row["Firm"], category="analyst"))
    except Exception as exc:
        errors.append(f"ratings: {exc}")

    try:
        for ts, row in ticker.earnings_dates.iterrows():
            when = _to_utc(ts)
            if start < when <= end and pd.notna(row.get("Reported EPS")):
                title = (f"Earnings reported: EPS ${row['Reported EPS']:.2f} vs "
                         f"${row['EPS Estimate']:.2f} expected ({row['Surprise(%)']:+.1f}% surprise)")
                result.items.append(NewsItem(when, NAME, title, category="filing"))
    except Exception as exc:
        errors.append(f"earnings: {exc}")

    result.error = "; ".join(errors)
    return result


def next_earnings_date() -> datetime | None:
    """For the report header: the next scheduled earnings date, if Yahoo has one."""
    try:
        now = datetime.now(timezone.utc)
        future = [_to_utc(ts) for ts in yf.Ticker(config.TICKER).earnings_dates.index
                  if _to_utc(ts) > now]
        return min(future) if future else None
    except Exception:
        return None
