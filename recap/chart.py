"""Price chart: NVDA vs its sector, rebased to 100, with notable days marked.

Design choices (each one deliberate):
- Rebased to 100 instead of raw prices on two y-axes. Dual axes let you make any
  two lines look correlated by stretching one scale; a common base is honest.
- SMH drawn in gray: it's context, so it should recede behind NVDA.
- Lines labelled at their right end instead of a legend: the eye doesn't have
  to travel back and forth.
- Volume in its own panel below, sharing the date axis (again: no dual axis).
"""
import matplotlib

matplotlib.use("Agg")  # render to file without a screen (needed in the cloud)
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from recap import config

NVDA_COLOR = "#257de0"
BENCH_COLOR = "#8c8c8c"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
LABEL_TOP_N = 6  # annotate only the biggest moves; labelling all would be clutter


def plot(closes: pd.DataFrame, flags: pd.DataFrame, path: str) -> str:
    start = closes.index[-1] - pd.Timedelta(days=config.CHART_LOOKBACK_DAYS)
    c = closes[closes.index >= start]
    f = flags.loc[c.index]
    t, b = config.TICKER, config.SECTOR_BENCHMARK
    rebased = c[[t, b]] / c[[t, b]].iloc[0] * 100

    fig, (ax, axv) = plt.subplots(2, 1, figsize=(11, 6.2), sharex=True,
                                  gridspec_kw={"height_ratios": [4, 1], "hspace": 0.06})
    ax.plot(rebased.index, rebased[b], color=BENCH_COLOR, lw=1.5)
    ax.plot(rebased.index, rebased[t], color=NVDA_COLOR, lw=2)

    for col, color in ((t, NVDA_COLOR), (b, BENCH_COLOR)):
        last = rebased[col].iloc[-1]
        ax.annotate(f"{col} {last - 100:+.0f}%", (rebased.index[-1], last),
                    xytext=(6, 0), textcoords="offset points", va="center",
                    color=TEXT, fontsize=9, fontweight="bold" if col == t else "normal")

    notable = f[f["notable"]]
    ax.scatter(notable.index, rebased.loc[notable.index, t], s=18, color=NVDA_COLOR,
               edgecolor="white", linewidth=1.2, zorder=3)
    # Each label names BOTH moves and is tied to its NVDA dot by a thin leader
    # line, so it can't be misread as the gray benchmark's move.
    for day in notable["ret"].abs().nlargest(LABEL_TOP_N).index:
        r, br = f.loc[day, "ret"], f.loc[day, "bench_ret"]
        near_right_edge = day > rebased.index[-1] - pd.Timedelta(days=30)  # keep clear of end labels
        ax.annotate(f"{day:%d %b}\n{t} {r:+.1%}\n{b} {br:+.1%}", (day, rebased.loc[day, t]),
                    xytext=(-40 if near_right_edge else 0, 34 if r > 0 else -34),
                    textcoords="offset points",
                    ha="right" if near_right_edge else "center", va="bottom" if r > 0 else "top", fontsize=7.5, color=TEXT,
                    arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.7, "shrinkA": 0, "shrinkB": 3},
                    bbox={"boxstyle": "round,pad=0.25", "fc": "white", "ec": GRID, "lw": 0.8})

    axv.bar(c.index, c["volume"] / 1e6, color="#c9c9c9", width=1.0)
    axv.set_ylabel("Vol (m)", color=MUTED, fontsize=8)

    for a in (ax, axv):
        a.spines[["top", "right", "left"]].set_visible(False)
        a.spines["bottom"].set_color(GRID)
        a.tick_params(colors=MUTED, labelsize=8, length=0)
        a.grid(axis="y", color=GRID, lw=0.8)
        a.set_axisbelow(True)
    ax.axhline(100, color=MUTED, lw=0.8, ls=":")
    ax.set_ylabel("Rebased (start = 100)", color=MUTED, fontsize=8)
    axv.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.margins(x=0.01)
    lo, hi = rebased.min().min(), rebased.max().max()
    ax.set_ylim(lo - 0.40 * (hi - lo), hi + 0.25 * (hi - lo))  # room for labels above and below

    last_day = c.index[-1]
    ax.set_title(f"{config.TICKER} vs {config.SECTOR_BENCHMARK_LONG}, {c.index[0]:%d %b %Y} to {last_day:%d %b %Y}",
                 loc="left", color=TEXT, fontsize=12, fontweight="bold", pad=20)
    ax.text(0, 1.015, f"Dots mark notable {t} days: {t} beat or lagged {b} by more than "
            f"{config.Z_THRESHOLD:g} std devs, or {t} moved more than {config.ABS_MOVE_THRESHOLD:.0%}",
            transform=ax.transAxes, fontsize=8, color=MUTED)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)  # free memory; matters when this runs every day in a loop
    return path
