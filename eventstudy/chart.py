"""The standard event-window chart: one figure, three panels.

  left top     cumulative abnormal return (CAR) path, day -5..+5: the focus stock
               plus the equal-weighted average of each group
  left bottom  the focus stock's volume as a multiple of a normal day
  right        CAR over the short window (default -1..+1) for every ticker,
               grouped, so you see who reacted and in which direction

Design choices:
- Group AVERAGES on the path panel, not 15 individual lines (unreadable); the
  right panel shows every ticker individually.
- One colour per group, fixed order, the same in both panels. Focus stock in
  near-black so it stands out; benchmarks in grey because they are context.
- Lines labelled at their right end instead of a legend.
- No dual axes: volume gets its own panel.
"""
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from matplotlib.patches import Patch

TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
# Validated categorical slots 1-3 (blue, orange, aqua) for the three peer groups.
GROUP_COLORS = {"focus": TEXT, "competitors": "#257de0", "suppliers": "#f47230",
                "customers": "#00b894", "benchmarks": "#8c8c8c"}
FALLBACK = "#6a4ce2"


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def _spread_labels(ys: list[float], min_gap: float) -> list[float]:
    """Nudge end-of-line labels apart so they don't overlap."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = list(ys)
    for a, b in zip(order, order[1:]):
        if out[b] - out[a] < min_gap:
            out[b] = out[a] + min_gap
    return out


def event_chart(study, focus: str | None = None, car_days=(-1, 1), path=None):
    res, groups = study.returns, study.groups
    focus = focus or next((t for t, g in groups.items() if g == "focus"), res.car.columns[0])
    lo, hi = car_days

    fig = plt.figure(figsize=(13, 6.5))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.6, 1], height_ratios=[3, 1],
                          hspace=0.08, wspace=0.28)
    ax, axv, axb = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[1, 0]), fig.add_subplot(gs[:, 1])

    # --- CAR paths --------------------------------------------------------------
    gcar = study.group_car()
    lines = [(g, gcar[g]) for g in gcar.columns if g not in ("focus",) and g in GROUP_COLORS]
    lines.append((focus, res.car[focus]))
    days = res.car.index
    ends = []
    for name, s in lines:
        is_focus = name == focus
        color = TEXT if is_focus else GROUP_COLORS.get(name, FALLBACK)
        ax.plot(days, s * 100, color=color, lw=2.6 if is_focus else 1.8,
                ls="--" if name == "benchmarks" else "-", zorder=3 if is_focus else 2)
        ends.append((name, s.iloc[-1] * 100, color))
    ylim = ax.get_ylim()
    ys = _spread_labels([e[1] for e in ends], (ylim[1] - ylim[0]) * 0.05)
    for (name, _, color), y in zip(ends, ys):
        label = name if name == focus else f"{name} (avg)"
        ax.annotate(label, (days[-1], y), xytext=(14, 0), textcoords="offset points",
                    va="center", fontsize=9, color=TEXT, fontweight="bold" if name == focus else None)
        ax.plot([days[-1] + 0.12], [y], marker="s", ms=5, color=color, clip_on=False)
    ax.axvline(0, color=MUTED, lw=0.8, ls=":")
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_ylabel("Cumulative abnormal return", color=MUTED, fontsize=9)
    ax.set_xlim(days[0], days[-1] + 2.2)
    ax.tick_params(labelbottom=False)
    _style(ax)
    ax.set_title(f"Event study around {res.event_day:%a %d %b %Y} (day 0) · market model vs {res.market}",
                 loc="left", fontsize=11, color=TEXT)

    # --- Volume ------------------------------------------------------------------
    vr = study.volume.ratio[focus]
    axv.bar(vr.index, vr, width=0.6, color=["#8c8c8c" if d != 0 else TEXT for d in vr.index])
    axv.axhline(1, color=MUTED, lw=0.8)
    axv.set_ylabel(f"{focus} volume\n× normal", color=MUTED, fontsize=9)
    axv.set_xlim(ax.get_xlim())
    axv.set_xticks(list(days))
    axv.set_xticklabels([f"{d:+d}\n{res.dates[d]:%d %b}" if d else f"0\n{res.dates[d]:%d %b}"
                         for d in days], fontsize=7.5)
    _style(axv)

    # --- Reaction bars -------------------------------------------------------------
    table = study.table(car_days)
    col = f"car_{lo}_{hi}"
    y = range(len(table))[::-1]
    colors = [GROUP_COLORS.get(g, FALLBACK) for g in table["group"]]
    axb.barh(list(y), table[col] * 100, color=colors, height=0.7)
    axb.set_yticks(list(y))
    axb.set_yticklabels(table.index, fontsize=9, color=TEXT)
    for yi, v in zip(y, table[col] * 100):
        axb.annotate(f"{v:+.1f}%", (v, yi), xytext=(3 if v >= 0 else -3, 0),
                     textcoords="offset points", va="center", fontsize=8, color=MUTED,
                     ha="left" if v >= 0 else "right")
    axb.axvline(0, color=MUTED, lw=0.8)
    axb.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    axb.grid(axis="x", color=GRID, lw=0.8)
    for side in ("top", "right", "left"):
        axb.spines[side].set_visible(False)
    axb.spines["bottom"].set_color(GRID)
    axb.tick_params(colors=MUTED, labelsize=9, left=False)
    axb.margins(x=0.18)
    axb.set_title(f"CAR, day {lo:+d} to {hi:+d}", loc="left", fontsize=11, color=TEXT)
    # Legend for group colours (needed here: bars aren't labelled with their group).
    seen = list(dict.fromkeys(table["group"]))
    axb.legend([Patch(color=GROUP_COLORS.get(g, FALLBACK)) for g in seen], seen,
               loc="lower right", fontsize=8, frameon=False)

    fig.text(0.01, 0.005, "Source: Yahoo Finance via yfinance. Abnormal return = actual − "
             "(alpha + beta × market), fitted on the pre-event estimation window.",
             fontsize=7.5, color=MUTED)
    if path:
        fig.savefig(path, dpi=150, bbox_inches="tight")
    return fig
