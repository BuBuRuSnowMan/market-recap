"""Guard: chart labels must never overlap each other or the side table."""
import itertools

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from recap import attribution, chart, config


def _crowded_data():
    """A year of prices with notable days packed close together: the worst case."""
    idx = pd.bdate_range("2025-11-01", "2026-11-30")
    rng = np.random.default_rng(1)
    bench = rng.normal(0, 0.01, len(idx))
    nvda = bench + rng.normal(0, 0.005, len(idx))
    for i in (-30, -28, -27, -25, -3, -2, -1):  # big moves on neighbouring days
        nvda[i] += 0.08 * (1 if i % 2 else -1)
    r = pd.DataFrame({config.TICKER: nvda, config.SECTOR_BENCHMARK: bench}, index=idx)
    closes = (1 + r).cumprod() * 100
    closes["volume"] = 1e8
    return closes, attribution.flag_notable(r)


def test_no_label_overlaps_in_a_crowded_chart():
    fig, labels, table = chart.build(*_crowded_data())
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = [t.get_window_extent(renderer) for t in labels]
    table_box = table.get_window_extent(renderer)
    plt.close(fig)
    assert len(labels) == chart.LABEL_TOP_N + 2  # six numbers + two line-end labels
    for a, b in itertools.combinations(boxes, 2):
        assert not a.overlaps(b)
    for box in boxes:
        assert not box.overlaps(table_box)
