"""Tests for the event-study maths, using made-up data where we know the answer.

Each test builds a fake stock that follows R = alpha + beta * R_market + noise,
plants a known shock on the event day, and checks the toolkit recovers it.
"""
import numpy as np
import pandas as pd
import pytest

from eventstudy import abnormal, volume
from eventstudy.study import EventStudy, run_event_study
from eventstudy.data import PriceData

N_DAYS = 300
EVENT_ROW = 270  # day 0 sits at this row: 270 days of history, 29 after


def _fake_returns(alpha=0.0005, beta=1.5, shock=0.10, noise=0.002, seed=0):
    rng = np.random.default_rng(seed)  # fixed seed: same answer every run
    idx = pd.bdate_range("2025-11-03", periods=N_DAYS)
    mkt = rng.normal(0.0004, 0.01, N_DAYS)
    stock = alpha + beta * mkt + rng.normal(0, noise, N_DAYS)
    stock[EVENT_ROW] += shock
    return pd.DataFrame({"STOCK": stock, "MKT": mkt}, index=idx), idx[EVENT_ROW]


def test_recovers_alpha_and_beta():
    rets, day0 = _fake_returns()
    res = abnormal.market_model(rets, "MKT", day0)
    assert res.params.loc["STOCK", "beta"] == pytest.approx(1.5, abs=0.03)
    assert res.params.loc["STOCK", "alpha"] == pytest.approx(0.0005, abs=0.0005)
    assert res.params.loc["STOCK", "n_obs"] == 240  # days -250..-11 inclusive


def test_planted_shock_shows_up_as_day0_abnormal_return():
    rets, day0 = _fake_returns(shock=0.10)
    res = abnormal.market_model(rets, "MKT", day0)
    assert res.ar.loc[0, "STOCK"] == pytest.approx(0.10, abs=0.01)
    # Other days are just noise: no abnormal return beyond a few noise sigmas.
    assert res.ar.drop(index=0)["STOCK"].abs().max() < 0.01
    s = res.summary()
    assert s.loc["STOCK", "t_ar_day0"] > 10  # 10% shock vs 0.2% noise: very significant


def test_market_move_alone_is_not_abnormal():
    """If the market jumps 5% and the stock jumps beta * 5%, nothing abnormal happened."""
    rets, day0 = _fake_returns(shock=0.0)
    rets.loc[day0, "MKT"] += 0.05
    rets.loc[day0, "STOCK"] += 1.5 * 0.05
    res = abnormal.market_model(rets, "MKT", day0)
    assert abs(res.ar.loc[0, "STOCK"]) < 0.01


def test_car_is_running_sum_of_ar():
    rets, day0 = _fake_returns()
    res = abnormal.market_model(rets, "MKT", day0)
    assert np.allclose(res.car["STOCK"], res.ar["STOCK"].cumsum())
    s = res.summary((-1, 1))
    assert s.loc["STOCK", "car_-1_1"] == pytest.approx(res.ar.loc[-1:1, "STOCK"].sum())


def test_weekend_event_maps_to_next_trading_day():
    rets, day0 = _fake_returns()
    saturday = day0 - pd.Timedelta(days=(day0.weekday() + 2) % 7)  # Saturday before day0
    assert saturday.weekday() == 5
    res = abnormal.market_model(rets, "MKT", saturday)
    monday = rets.index[rets.index.searchsorted(saturday)]
    assert res.event_day == monday


def test_estimation_window_excludes_the_event():
    """A huge shock on day 0 must not change beta: the fit stops at day -11."""
    a, day0 = _fake_returns(shock=0.0)
    b, _ = _fake_returns(shock=0.5)
    assert (abnormal.market_model(a, "MKT", day0).params.loc["STOCK", "beta"]
            == abnormal.market_model(b, "MKT", day0).params.loc["STOCK", "beta"])


def test_market_adjusted_model_is_simple_difference():
    rets, day0 = _fake_returns()
    res = abnormal.market_model(rets, "MKT", day0, model="market_adjusted")
    expected = (rets["STOCK"] - rets["MKT"]).loc[day0]
    assert res.ar.loc[0, "STOCK"] == pytest.approx(expected)


def test_rejects_too_little_history():
    rets, _ = _fake_returns()
    with pytest.raises(ValueError, match="history"):
        abnormal.market_model(rets, "MKT", rets.index[100])


def test_rejects_overlapping_windows():
    rets, day0 = _fake_returns()
    with pytest.raises(ValueError, match="before the event window"):
        abnormal.market_model(rets, "MKT", day0, estimation=(-250, -3), window=(-5, 5))


def test_volume_ratio_and_z():
    idx = pd.bdate_range("2025-11-03", periods=N_DAYS)
    rng = np.random.default_rng(1)
    vol = pd.DataFrame({"STOCK": np.exp(rng.normal(np.log(1e6), 0.2, N_DAYS))}, index=idx)
    vol.iloc[EVENT_ROW, 0] = 3 * vol["STOCK"].iloc[EVENT_ROW - 250: EVENT_ROW - 10].mean()
    res = volume.abnormal_volume(vol, idx[EVENT_ROW])
    assert res.ratio.loc[0, "STOCK"] == pytest.approx(3.0)
    assert res.z.loc[0, "STOCK"] > 4  # ln(3) ~ 1.1 vs 0.2 spread -> ~5.5 sigma
    assert res.ratio.drop(index=0)["STOCK"].between(0.4, 2.5).all()


def test_run_event_study_end_to_end_without_network():
    rets, day0 = _fake_returns()
    closes = (1 + rets).cumprod() * 100
    vols = pd.DataFrame(1e6, index=closes.index, columns=closes.columns)
    uni = {"focus": {"STOCK": "Test Co"}, "benchmarks": {"MKT": "Market"}}
    study = run_event_study(day0, universe_=uni, market="MKT", prices=PriceData(closes, vols))
    assert isinstance(study, EventStudy)
    table = study.table()
    assert list(table.index) == ["STOCK"]
    assert table.loc["STOCK", "ar_day0"] == pytest.approx(0.10, abs=0.01)
    assert table.loc["STOCK", "volume_x_normal_day0"] == pytest.approx(1.0)
