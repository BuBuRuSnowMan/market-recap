"""Entry point. Run after the US close:

    python run_daily.py                  # latest trading day
    python run_daily.py --date 2026-11-20  # a specific past day

Writes reports/YYYY-MM-DD.md (the report) and .png (chart), and prints a one-line summary.
"""
import argparse
import os
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from recap import attribution, benchmark, chart, config, metrics, prices, report, session
from recap.sources import ALL_SOURCES, analyst


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--date", help="trading day to report on (YYYY-MM-DD); default: latest")
    parser.add_argument("--force", action="store_true",
                        help="rewrite the report even if one already exists for that day")
    args = parser.parse_args()

    # 1. Prices. Fetch extra history so the 60-day volatility is warm on day one of the chart.
    end = (pd.Timestamp(args.date) if args.date else pd.Timestamp(date.today())) + timedelta(days=1)
    start = end - timedelta(days=config.CHART_LOOKBACK_DAYS + 120)
    closes, opens = prices.load_prices(start.date().isoformat(), end.date().isoformat(),
                                       record=not args.date)
    returns = prices.daily_returns(closes)
    # During market hours Yahoo returns today's bar with a LIVE price, not a close.
    # Reporting it would compare a half-finished day with finished ones, so we
    # only accept a day once it has closed plus a 15-minute buffer for final prints.
    now = datetime.now(timezone.utc)
    last = closes.index[-1]
    if now < attribution.market_close(last) + timedelta(minutes=15):
        if args.date:
            raise SystemExit(f"{args.date} hasn't closed yet; run after the close + 15 minutes")
        print(f"Note: {last:%d %b} is still trading; reporting the previous session instead.")
        closes, returns, opens = closes.iloc[:-1], returns.iloc[:-1], opens.iloc[:-1]

    # The newest closed session has no official prices (Yahoo dropped it and the
    # archive has no copy). Don't publish an all-n/a report: fail loudly so the
    # run shows red, and leave the day "due" so the next scheduled run retries.
    # Gaps EARLIER in the window are still reported with the data-gap banner.
    if not args.date and prices.latest_session_missing(closes, opens):
        raise SystemExit(f"No official prices yet for {closes.index[-1]:%a %d %b %Y} "
                         "(Yahoo left it out and the archive has no copy). No report written; "
                         "the next scheduled run will try again.")

    # Replace "NVDA vs SMH" with "NVDA vs SMH ex-NVDA". On the scheduled run
    # (no --date) also record today's weight to build a real weight history.
    # This comes AFTER the still-trading check, so an early run never records a
    # weight against a day that hasn't closed.
    closes, returns, weights = benchmark.add_ex_benchmark(closes, returns, record=not args.date,
                                                          with_weights=True)
    flags = attribution.flag_notable(returns)
    # Extra yardsticks: vs the S&P 500, beta-adjusted excess, relative volume.
    extra = metrics.move_metrics(returns, closes["volume"])

    day = closes.index[-1]
    if args.date and day.date() != pd.Timestamp(args.date).date():
        raise SystemExit(f"{args.date} was not a trading day (last one before it: {day:%Y-%m-%d})")
    prev = attribution.previous_trading_day(closes.index, day)

    # On a market holiday the "latest session" is one we already reported.
    # Stopping here keeps the scheduled job from rewriting (and re-committing) it.
    md_path = os.path.join(config.REPORTS_DIR, f"{day:%Y-%m-%d}.md")
    if os.path.exists(md_path) and not args.force:
        print(f"Report for {day:%d %b %Y} already exists; nothing to do (use --force to rewrite).")
        return

    # 2. News from every source, in the window between the two closes.
    win_start, win_end = attribution.session_window(day, prev)
    results = [src.fetch(win_start, win_end) for src in ALL_SOURCES]
    news = attribution.rank_and_dedupe(
        attribution.in_window([i for r in results for i in r.items], win_start, win_end))

    # 3. Outputs.
    os.makedirs(config.REPORTS_DIR, exist_ok=True)
    stem = day.strftime("%Y-%m-%d")
    # Overnight vs intraday split of the latest session (NVDA, ex-NVDA benchmark, excess).
    split = session.split_returns(closes, opens, day, prev, weights.loc[prev], weights)
    chart.plot(closes, flags, os.path.join(config.REPORTS_DIR, f"{stem}.png"), split=split)
    # Sessions Yahoo (and our archive) could not supply, within the volatility
    # window: the report names them, so a gap is never silent.
    recent = closes.index[closes.index <= day][-(config.VOL_WINDOW + 1):]
    gaps = [g for g in prices.data_gaps(closes, opens) if g in recent]
    md, message = report.build(day, flags, returns, news, results, f"{stem}.png",
                               analyst.next_earnings_date(), split=split, extra=extra,
                               gaps=gaps)
    with open(os.path.join(config.REPORTS_DIR, f"{stem}.md"), "w") as fh:
        fh.write(md)
    print(message)
    # Source health on the following lines: shows up in the GitHub Actions summary,
    # so a dead feed is visible without opening the report.
    for r in results:
        print(f"- {r.name}: {len(r.items)} items, {r.error or 'ok'}")


if __name__ == "__main__":
    main()
