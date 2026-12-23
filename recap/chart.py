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
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import pandas as pd

from recap import config

NOTABLE_DOT = "#0d3f7a"  # darker step of the NVDA blue, visible on the line
NVDA_COLOR = "#257de0"
BENCH_COLOR = "#8c8c8c"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
LABEL_TOP_N = 6  # number only the biggest moves; numbering every dot would be clutter

# Candidate label offsets (points from the dot), nearest first. Each number takes
# the first spot that doesn't collide with anything already placed. Searching
# outward like this is automatic, unlike hand-tuned bubble positions.
_OFFSETS = [(dx * r, dy * r) for r in (7, 12, 18, 26, 36, 48)
            for dx, dy in ((0, 1), (0, -1.3), (1.1, 0), (-1.1, 0), (1, 1), (-1, 1), (1, -1.3), (-1, -1.3))]


def _overlaps(box, boxes) -> bool:
    return any(box.overlaps(other) for other in boxes)


def _place_numbers(fig, ax, points: list[tuple[pd.Timestamp, float]], taken: list) -> list:
    """Put 1..n next to each point without overlapping each other or `taken` boxes."""
    renderer = fig.canvas.get_renderer()
    axes_box = ax.get_window_extent(renderer)
    texts = []
    for n, (x, y) in enumerate(points, 1):
        for dx, dy in _OFFSETS:
            txt = ax.annotate(str(n), (x, y), xytext=(dx, dy), textcoords="offset points",
                              ha="center", va="center", fontsize=8, fontweight="bold",
                              color=TEXT, zorder=4,  # text ink, not series color
                              path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])
            box = txt.get_window_extent(renderer).expanded(1.15, 1.15)
            inside = axes_box.contains(box.x0, box.y0) and axes_box.contains(box.x1, box.y1)
            if inside and not _overlaps(box, taken):
                taken.append(box)
                texts.append(txt)
                break
            txt.remove()
        else:  # pragma: no cover - only if 48 candidate spots are all taken
            raise RuntimeError(f"could not place label {n} without overlap")
    return texts


def build(closes: pd.DataFrame, flags: pd.DataFrame, split: pd.DataFrame | None = None):
    """Draw the chart; return (figure, all text labels, tables) so tests can check overlaps."""
    start = closes.index[-1] - pd.Timedelta(days=config.CHART_LOOKBACK_DAYS)
    c = closes[closes.index >= start]
    f = flags.loc[c.index]
    t, b = config.TICKER, config.SECTOR_BENCHMARK
    rebased = c[[t, b]] / c[[t, b]].iloc[0] * 100

    # Chart on the left, a table of the numbered days on the right. Numbers on
    # the chart + details in a table can't overlap the way text bubbles can.
    fig = plt.figure(figsize=(13, 6.2))
    gs = fig.add_gridspec(2, 2, width_ratios=[4, 1.7], height_ratios=[4, 1],
                          hspace=0.06, wspace=0.32)  # gap leaves room for line-end labels
    ax = fig.add_subplot(gs[0, 0])
    axv = fig.add_subplot(gs[1, 0], sharex=ax)
    axt = fig.add_subplot(gs[:, 1])
    axt.axis("off")

    ax.plot(rebased.index, rebased[b], color=BENCH_COLOR, lw=1.5)
    ax.plot(rebased.index, rebased[t], color=NVDA_COLOR, lw=2)

    notable = f[f["notable"]]
    # A darker shade of the NVDA hue, with no white ring: the ring cut gaps into the
    # line and made busy stretches look dotted (dataviz review, 13 Dec).
    ax.scatter(notable.index, rebased.loc[notable.index, t], s=16, color=NOTABLE_DOT,
               linewidth=0, zorder=3)

    axv.bar(c.index, c["volume"] / 1e6, color="#c9c9c9", width=1.0)
    axv.set_ylabel("Vol (m)", color=MUTED, fontsize=8)
    for a in (ax, axv):
        a.spines[["top", "right", "left"]].set_visible(False)
        a.spines["bottom"].set_color(GRID)
        a.tick_params(colors=MUTED, labelsize=8, length=0)
        a.grid(axis="y", color=GRID, lw=0.8)
        a.set_axisbelow(True)
    plt.setp(ax.get_xticklabels(), visible=False)
    # Reference line per the dataviz spec: dashed, secondary text color, named.
    ax.axhline(100, color=MUTED, lw=1.0, dashes=(6, 4), zorder=1)
    # Named in the axis label, not inline, so the name can never sit on the data lines.
    ax.set_ylabel("Rebased: dashed line = 100 at start", color=MUTED, fontsize=8)
    axv.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.margins(x=0.01)
    lo, hi = rebased.min().min(), rebased.max().max()
    ax.set_ylim(lo - 0.12 * (hi - lo), hi + 0.12 * (hi - lo))

    last_day = c.index[-1]
    ax.set_title(f"{t} vs {config.SECTOR_BENCHMARK_LONG}, {c.index[0]:%d %b %Y} to {last_day:%d %b %Y}",
                 loc="left", color=TEXT, fontsize=12, fontweight="bold", pad=20)
    ax.text(0, 1.015, f"Dots mark notable {t} days: {t} beat or lagged {b} by more than "
            f"{config.Z_THRESHOLD:g} std devs (60-day or EWMA), or {t} moved more than {config.ABS_MOVE_THRESHOLD:.0%}. "
            f"Numbered: the {LABEL_TOP_N} largest, detailed in the table.",
            transform=ax.transAxes, fontsize=8, color=MUTED)

    # Line-end labels go in first, so numbers are placed around them.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    taken, end_labels = [], []
    for col in (t, b):
        last = rebased[col].iloc[-1]
        lbl = ax.annotate(f"{col} {last - 100:+.0f}%", (rebased.index[-1], last),
                          xytext=(6, 0), textcoords="offset points", va="center",
                          color=TEXT, fontsize=9, fontweight="bold" if col == t else "normal",
                          annotation_clip=False)
        taken.append(lbl.get_window_extent(renderer))
        end_labels.append(lbl)

    # Number the biggest excess moves in date order (1 = earliest).
    top = sorted(notable["excess"].abs().nlargest(LABEL_TOP_N).index)
    # A ring marks which dot each number belongs to when dots sit close together.
    ax.scatter(top, rebased.loc[top, t], s=70, facecolor="none", edgecolor=NVDA_COLOR,
               linewidth=1.3, zorder=3)
    numbers = _place_numbers(fig, ax, [(d, rebased.loc[d, t]) for d in top], taken)

    rows = [[str(n), f"{d:%d %b %y}", f"{f.loc[d, 'ret']:+.1%}", f"{f.loc[d, 'bench_ret']:+.1%}",
             f"{f.loc[d, 'excess']:+.1%}"] for n, d in enumerate(top, 1)]
    table = axt.table(cellText=rows or [["", "No notable days", "", "", ""]],
                      colLabels=["#", "Date", t, b.replace(" ", "\n"), "Excess"],
                      loc="upper center", cellLoc="right", colLoc="right",
                      colWidths=[0.08, 0.27, 0.2, 0.25, 0.2], bbox=[0, 1 - 0.07 * (len(rows) + 1), 1, 0.07 * (len(rows) + 1)])
    table.auto_set_font_size(False)
    table.set_fontsize(8)
    _style(table, header_lines=2)
    tables = [table]

    if split is not None:
        # Second table, bottom right: the latest session split into overnight
        # (previous close to open) and intraday (open to close). Same column
        # widths and styling as the table above, so the two read as one panel.
        names = {t: t, b: b.replace(" ", "\n"), "Excess": "Excess"}
        srows = [[names[r]] + [("n/a" if pd.isna(v) else f"{v:+.1%}") for v in split.loc[r]]
                 for r in split.index]
        h = 0.07 * (len(srows) + 1.6)
        top_of_split = 0.36  # fixed slot, clear of the 6-row table above
        stable = axt.table(cellText=srows, colLabels=["", "Overnight", "Intraday", "Close to\nclose"],
                           cellLoc="right", colLoc="right", colWidths=[0.26, 0.26, 0.24, 0.24],
                           bbox=[0, top_of_split - h, 1, h])
        stable.auto_set_font_size(False)
        stable.set_fontsize(8)
        _style(stable, header_lines=2)
        for (r, col), cell in stable.get_celld().items():
            if r > 0 and col == 0:
                cell.set_text_props(ha="left", color=TEXT, fontweight="bold")
                cell._loc = "left"
        title = axt.text(0, top_of_split + 0.03, f"{last_day:%a %d %b}: where the move happened",
                         transform=axt.transAxes, fontsize=9, fontweight="bold", color=TEXT)
        tables.append(stable)
        end_labels.append(title)
        if split["Close to close"].isna().any():
            # A data gap: say why the cells are empty, right under the table.
            note = axt.text(0, top_of_split - h - 0.05,
                            "n/a: previous session's prices missing (data gap)",
                            transform=axt.transAxes, fontsize=8, color=TEXT)
            end_labels.append(note)
    return fig, numbers + end_labels, tables


def _style(table, header_lines: int = 1) -> None:
    for (r, col), cell in table.get_celld().items():
        cell.set_edgecolor(GRID)
        cell.set_linewidth(0.6)
        if r == 0:
            cell.set_text_props(color=MUTED, fontweight="bold")
            if header_lines == 2:
                cell.set_height(cell.get_height() * 1.6)
        elif col == 0:
            cell.set_text_props(color=TEXT, fontweight="bold")


def plot(closes: pd.DataFrame, flags: pd.DataFrame, path: str, split: pd.DataFrame | None = None) -> str:
    fig, _, _ = build(closes, flags, split)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)  # free memory; matters when this runs every day in a loop
    return path
