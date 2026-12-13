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


def _split():
    t, b = config.TICKER, config.SECTOR_BENCHMARK
    return pd.DataFrame([[0.021, -0.005, 0.0160], [0.010, 0.026, 0.0366], [0.011, -0.031, -0.0206]],
                        index=[t, b, "Excess"], columns=["Overnight", "Intraday", "Close to close"])


def test_no_label_overlaps_in_a_crowded_chart():
    fig, labels, tables = chart.build(*_crowded_data(), split=_split())
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = [t.get_window_extent(renderer) for t in labels]
    table_boxes = [t.get_window_extent(renderer) for t in tables]
    plt.close(fig)
    assert len(labels) == chart.LABEL_TOP_N + 3  # six numbers, two line-end labels, split title
    assert len(tables) == 2
    for a, b in itertools.combinations(boxes, 2):
        assert not a.overlaps(b)
    for box in boxes:
        for tb in table_boxes:
            assert not box.overlaps(tb)
    assert not table_boxes[0].overlaps(table_boxes[1])
