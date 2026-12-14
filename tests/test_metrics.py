import numpy as np
import pandas as pd

from recap import metrics


def _frame(n=80, beta=1.5, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2026-01-01", periods=n)
    sector = pd.Series(rng.normal(0, 0.01, n), idx)
    stock = beta * sector + pd.Series(rng.normal(0, 0.001, n), idx)
    market = sector * 0.5
    rets = pd.DataFrame({"NVDA": stock, "SMH ex-NVDA": sector, "SPY": market})
    vol = pd.Series(100.0 + rng.normal(0, 5, n), idx)
    return rets, vol


def test_beta_is_estimated_from_past_days_and_removes_the_sector_part():
    rets, vol = _frame(beta=1.5)
    m = metrics.move_metrics(rets, vol)
    assert abs(m["beta"].iloc[-1] - 1.5) < 0.05
    # The stock is 1.5 x sector + tiny noise, so beta-adjusted excess is ~0
    # even though the plain excess (stock - sector) is not.
    assert abs(m["beta_excess"].iloc[-1]) < 0.005


def test_beta_uses_only_past_days():
    rets, vol = _frame()
    m1 = metrics.move_metrics(rets, vol)
    rets2 = rets.copy()
    rets2.iloc[-1] = [0.30, -0.10, 0.0]  # a huge last day must not change its own beta
    m2 = metrics.move_metrics(rets2, vol)
    assert m1["beta"].iloc[-1] == m2["beta"].iloc[-1]


def test_excess_vs_market_is_stock_minus_spy():
    rets, vol = _frame()
    m = metrics.move_metrics(rets, vol)
    assert np.isclose(m["excess_market"].iloc[-1], rets["NVDA"].iloc[-1] - rets["SPY"].iloc[-1])


def test_relative_and_unusual_volume():
    rets, vol = _frame()
    vol.iloc[-1] = 300.0  # three times normal
    m = metrics.move_metrics(rets, vol)
    assert 2.5 < m["rel_volume"].iloc[-1] < 3.5
    assert bool(m["unusual_volume"].iloc[-1])
    assert not bool(m["unusual_volume"].iloc[-2])


def test_market_beta_is_measured_against_spy():
    rets, vol = _frame(beta=1.5)
    # In the fixture SPY = 0.5 x sector, so the stock's market beta is 1.5 / 0.5 = 3.
    m = metrics.move_metrics(rets, vol)
    assert abs(m["beta_market"].iloc[-1] - 3.0) < 0.1
    assert abs(m["beta_excess_market"].iloc[-1]) < 0.005


def test_winsorise_caps_outliers_at_three_robust_std_devs():
    x = np.array([0.01, -0.01, 0.0, 0.005, -0.005, 0.30])
    capped = metrics.winsorise(x)
    med = np.median(x)
    sd = 1.4826 * np.median(np.abs(x - med))
    assert np.isclose(capped.max(), med + 3 * sd)     # the +30% day is capped
    assert np.array_equal(capped[:5], x[:5])          # ordinary days untouched


def test_one_extreme_day_does_not_blow_up_the_beta():
    # BuBa 14 Dec: the +31.5% day on 23 Nov pushed market beta to ~3.
    rets, vol = _frame(beta=1.5)
    rets.iloc[40] = [0.315, 0.04, 0.02]               # one jump inside the window
    m = metrics.move_metrics(rets, vol)
    assert abs(m["beta"].iloc[-1] - 1.5) < 0.2
    assert abs(m["beta_market"].iloc[-1] - 3.0) < 0.4


def test_beta_needs_half_a_window_of_past_days():
    rets, vol = _frame(n=40)
    m = metrics.move_metrics(rets, vol)
    assert m["beta"].iloc[:30].isna().all()           # fewer than 30 past days
    assert m["beta"].iloc[30:].notna().all()
