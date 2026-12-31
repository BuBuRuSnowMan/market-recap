"""Daily prices and returns from Yahoo Finance.

WHY yfinance: free, no key, decades of history. It is unofficial (it reads
Yahoo's website API), so if it ever breaks, this is the only file to change.
"""
import os
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf

from recap import attribution, config

RETRIES = 2        # extra single-ticker attempts when Yahoo drops a ticker
RETRY_PAUSE = 5    # seconds between attempts (Yahoo rate-limits bursts)
# Our own copy of every official daily price the scheduled run has seen.
# WHY: on 23 Dec 2026 Yahoo's daily history silently lost the 22 Dec session,
# and the report compared 23 Dec with 21 Dec (a two-day move shown as one day).
# With an archive, a session Yahoo drops later can be refilled from our copy.
ARCHIVE_FILE = os.path.join("data", "prices.csv")
FIELDS = ("Open", "Close", "Volume")


def _download(tickers, start, end, downloader=None):
    """One yfinance call, then re-fetch any ticker Yahoo silently dropped.

    WHY: when Yahoo rate-limits (HTTP 429), a multi-ticker download can come
    back with one ticker entirely empty, and the report then says "n/a" for it.
    Asking again for just that ticker, after a short pause, usually works.
    """
    get = downloader or (lambda t: yf.download(t, start=start, end=end, auto_adjust=True,
                                               progress=False, group_by="column"))
    data = get(tickers)
    if data.empty:
        raise RuntimeError("Yahoo Finance returned no price data")
    for attempt in range(RETRIES):
        missing = [t for t in tickers if t not in data["Close"] or data["Close"][t].isna().all()]
        if not missing:
            break
        time.sleep(RETRY_PAUSE if downloader is None else 0)
        again = get(missing)
        if again.empty:
            continue
        for field in ("Open", "Close", "Volume"):
            for t in missing:
                if t in again[field] and not again[field][t].isna().all():
                    data[(field, t)] = again[field][t]
    return data


def nyse_sessions(first: pd.Timestamp, last: pd.Timestamp) -> pd.DatetimeIndex:
    """Every NYSE trading day from first to last (both included), half-days included."""
    days = attribution._nyse_schedule().index
    return days[(days >= first.normalize()) & (days <= last.normalize())]


def missing_cells(frames: dict, tickers: list[str]) -> list[tuple[pd.Timestamp, str]]:
    """(session, ticker) pairs with no close or no open."""
    out = []
    for field in ("Open", "Close"):
        f = frames[field]
        for day in f.index:
            for t in tickers:
                if pd.isna(f.at[day, t]) and (day, t) not in out:
                    out.append((day, t))
    return sorted(out)


def _refill_from_yahoo(frames, gaps, end, downloader=None):
    """Ask Yahoo again for just the gap days. Often fails (the row is gone for
    every request), but costs one call and sometimes Yahoo has repaired it."""
    days = sorted({d for d, _ in gaps})
    tickers = sorted({t for _, t in gaps})
    lo, hi = days[0], days[-1] + timedelta(days=1)
    get = downloader or (lambda t: yf.download(t, start=lo.date().isoformat(), end=hi.date().isoformat(),
                                               auto_adjust=True, progress=False, group_by="column"))
    try:
        again = get(tickers)
    except Exception:  # a refill attempt must never crash the run
        return
    if again is None or again.empty:
        return
    for d, t in gaps:
        if d in again.index and all(t in again[f] and pd.notna(again[f].at[d, t]) for f in ("Open", "Close")):
            for f in FIELDS:
                frames[f].at[d, t] = again[f].at[d, t]


def load_archive(path: str = ARCHIVE_FILE) -> pd.DataFrame:
    if not os.path.exists(path):
        return pd.DataFrame(columns=["date", "ticker", "open", "close", "volume"])
    return pd.read_csv(path, parse_dates=["date"])


def _refill_from_archive(frames, gaps, archive: pd.DataFrame):
    """Fill gaps from our archive, rescaled to Yahoo's current adjustment.

    WHY rescale: prices are split- and dividend-adjusted, and Yahoo re-adjusts
    all past prices after every dividend. The archived row was adjusted as of
    the day we saved it. The adjustment is one factor for every day before an
    ex-date, so factor = Yahoo's close now / our archived close on the nearest
    earlier session both have. Volume is stored as Yahoo gave it (not rescaled).
    """
    if archive.empty:
        return
    by = archive.set_index(["ticker", "date"]).sort_index()
    for d, t in gaps:
        if (t, d) not in by.index:
            continue
        row = by.loc[(t, d)]
        close_now = frames["Close"][t].loc[:d - timedelta(days=1)].dropna()
        hist = by.loc[t]["close"] if t in by.index.get_level_values(0) else pd.Series(dtype=float)
        common = [x for x in close_now.index[::-1] if x in hist.index]
        factor = close_now[common[0]] / hist[common[0]] if common else 1.0
        frames["Open"].at[d, t] = row["open"] * factor
        frames["Close"].at[d, t] = row["close"] * factor
        frames["Volume"].at[d, t] = row["volume"]


def update_archive(frames, tickers, now: datetime | None = None, path: str = ARCHIVE_FILE) -> None:
    """Save every complete, CLOSED session to the archive (Yahoo's values win
    where both exist, so the archive follows Yahoo's latest adjustment).

    A session counts only after its close + 15 minutes: earlier, Yahoo's bar
    holds a live price, which must never be stored as a close.
    """
    now = now or datetime.now(timezone.utc)
    rows = []
    for d in frames["Close"].index:
        if now < attribution.market_close(d) + timedelta(minutes=15):
            continue
        for t in tickers:
            o, c, v = (frames[f].at[d, t] for f in FIELDS)
            if pd.notna(o) and pd.notna(c):
                rows.append({"date": d, "ticker": t, "open": o, "close": c,
                             "volume": v if pd.notna(v) else 0})
    if not rows:
        return
    new = pd.DataFrame(rows)
    old = load_archive(path)
    both = pd.concat([old, new]) if not old.empty else new
    both = both.drop_duplicates(["date", "ticker"], keep="last").sort_values(["date", "ticker"])
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    both.to_csv(path, index=False, date_format="%Y-%m-%d", float_format="%.6f")


def closed_sessions_after(last_known: pd.Timestamp, end: str | None,
                          now: datetime | None = None) -> pd.DatetimeIndex:
    """NYSE sessions after Yahoo's last row that have already closed (+15 min)
    and fall before `end` (exclusive). Yahoo sometimes drops the LATEST session
    too (31 Dec: the 30 Dec bar vanished hours after the close); without this,
    that day would silently disappear and the report would show the day before.
    """
    if not end:                      # no end date: no claim about which days must exist
        return pd.DatetimeIndex([])
    now = now or datetime.now(timezone.utc)
    days = nyse_sessions(last_known + timedelta(days=1), pd.Timestamp(end) - timedelta(days=1))
    return pd.DatetimeIndex([d for d in days
                             if attribution.market_close(d) + timedelta(minutes=15) <= now])


def complete_sessions(data: pd.DataFrame, tickers: list[str], end: str | None = None,
                      archive: pd.DataFrame | None = None, downloader=None,
                      now: datetime | None = None) -> dict:
    """Put Yahoo's data on the NYSE calendar and repair missing sessions.

    1. One row per NYSE session, up to the latest one that has closed; a
       session Yahoo left out (also the latest) becomes a row of NaN.
    2. Ask Yahoo again for just those cells.
    3. Fill what is still missing from our archive (official closes only).
    What is left stays NaN: returns that would span a missing session become
    n/a, never a two-day move. Intraday (hourly) prices are never used: the
    last hourly price is not the official close.
    """
    frames = {f: data[f][tickers].copy() for f in FIELDS}
    known = frames["Close"].dropna(how="all").index
    sessions = (nyse_sessions(known[0], known[-1]).union(known)
                .union(closed_sessions_after(known[-1], end, now)))
    frames = {f: v.reindex(sessions) for f, v in frames.items()}
    gaps = missing_cells(frames, tickers)
    if gaps:
        _refill_from_yahoo(frames, gaps, end, downloader)
        gaps = missing_cells(frames, tickers)
    if gaps:
        _refill_from_archive(frames, gaps, load_archive() if archive is None else archive)
    return frames


def load_prices(start: str, end: str | None = None,
                record: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(closes + volume, opens), both adjusted, from ONE download.

    Opens are adjusted the same way as closes, so overnight and intraday
    returns compound exactly to the close-to-close return. Rows follow the
    NYSE calendar; a session nobody could supply stays NaN (see data_gaps).
    record=True (scheduled run) also saves closed sessions to the archive.
    """
    tickers = [config.TICKER, *config.BENCHMARKS]
    frames = complete_sessions(_download(tickers, start, end), tickers, end)
    if record:
        update_archive(frames, tickers)
    closes = frames["Close"]
    volume = frames["Volume"][config.TICKER].rename("volume")
    return closes.join(volume), frames["Open"]


def data_gaps(closes: pd.DataFrame, opens: pd.DataFrame | None = None,
              tickers: list[str] | None = None) -> list[pd.Timestamp]:
    """Sessions where any core ticker still has no close (or open)."""
    tickers = tickers or [config.TICKER, *config.BENCHMARKS]
    bad = closes[tickers].isna().any(axis=1)
    if opens is not None:
        bad |= opens[tickers].reindex(closes.index).isna().any(axis=1)
    return list(closes.index[bad])


def latest_session_missing(closes: pd.DataFrame, opens: pd.DataFrame | None = None,
                           tickers: list[str] | None = None) -> bool:
    """True if the newest session has no official prices even after the refills.

    The scheduled run then stops without writing a report (BuBa's rule: never
    present a guess as a fact). Writing an all-n/a report would also mark the
    day "done" for the due check, so it would never be rebuilt once Yahoo
    restores the bar. Stopping keeps the day due, and the next run retries.
    """
    return len(closes) > 0 and closes.index[-1] in data_gaps(closes, opens, tickers)


def load_closes(start: str, end: str | None = None) -> pd.DataFrame:
    """Adjusted closes for NVDA and the benchmarks, one column per ticker.

    auto_adjust=True folds splits and dividends into history. Without it a stock
    split would look like a -90% crash on the chart and wreck the return maths.
    """
    tickers = [config.TICKER, *config.BENCHMARKS]
    data = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)
    if data.empty:
        raise RuntimeError("Yahoo Finance returned no price data")
    closes = data["Close"][tickers].dropna(how="all")
    volume = data["Volume"][config.TICKER].rename("volume")
    return closes.join(volume)


def daily_returns(closes: pd.DataFrame) -> pd.DataFrame:
    """Simple daily % returns (0.03 = +3%) for every price column."""
    price_cols = [c for c in closes.columns if c != "volume"]
    # fill_method=None: a missing day stays a gap. Padding would turn the next
    # day's return into a silent two-day return.
    return closes[price_cols].pct_change(fill_method=None)
