"""The ex-NVIDIA benchmark maths, checked on numbers you can do by hand."""
import pandas as pd
import pytest

from recap import benchmark


def test_backing_out_the_stock_recovers_the_rest_of_the_basket():
    # ETF = 20% NVDA + 80% rest. NVDA +10%, rest +1% -> ETF +2.8%.
    r_etf, r_nvda, w = pd.Series([0.028]), pd.Series([0.10]), pd.Series([0.20])
    assert benchmark.ex_stock_return(r_etf, r_nvda, w).iloc[0] == pytest.approx(0.01)


def test_weight_drifts_up_when_stock_beats_the_etf():
    idx = pd.bdate_range("2026-01-05", periods=3)
    r_nvda = pd.Series([0.0, 0.10, 0.0], index=idx)
    r_etf = pd.Series([0.0, 0.028, 0.0], index=idx)
    anchors = pd.Series([0.20], index=[idx[0]])
    w = benchmark.drift_weights(r_nvda, r_etf, anchors)
    assert w.iloc[1] == pytest.approx(0.20 * 1.10 / 1.028)


def test_weight_drifts_backward_from_a_later_anchor():
    idx = pd.bdate_range("2026-01-05", periods=2)
    r_nvda = pd.Series([0.0, 0.10], index=idx)
    r_etf = pd.Series([0.0, 0.028], index=idx)
    w_today = 0.20 * 1.10 / 1.028
    w = benchmark.drift_weights(r_nvda, r_etf, pd.Series([w_today], index=[idx[1]]))
    assert w.iloc[0] == pytest.approx(0.20)  # undoes the forward drift exactly


def test_implausible_live_weight_is_ignored(monkeypatch):
    """Yahoo sometimes returns NaN instead of failing; that must not poison the benchmark."""
    import pandas as pd
    from recap import benchmark

    class Fake:
        class funds_data:
            top_holdings = pd.DataFrame({"Holding Percent": [float("nan")]}, index=["NVDA"])
    monkeypatch.setattr(benchmark.yf, "Ticker", lambda _: Fake)
    assert benchmark.live_weight() is None


def test_overnight_and_intraday_compound_to_close_to_close():
    """The split must add up: (1+overnight)(1+intraday)-1 == close-to-close, for NVDA and ex-NVDA."""
    import pandas as pd
    from recap import config, session
    t, etf = config.TICKER, config.SECTOR_ETF
    d0, d1 = pd.Timestamp("2026-12-10"), pd.Timestamp("2026-12-11")
    closes = pd.DataFrame({t: [100.0, 101.6], etf: [300.0, 310.0]}, index=[d0, d1])
    opens = pd.DataFrame({t: [99.0, 103.0], etf: [301.0, 305.0]}, index=[d0, d1])
    s = session.split_returns(closes, opens, d1, d0, w_prev=0.18)
    for row in (t, config.SECTOR_BENCHMARK):
        on, intra, cc = s.loc[row]
        assert abs((1 + on) * (1 + intra) - 1 - cc) < 1e-12
    assert abs(s.loc[t, "Close to close"] - 0.016) < 1e-12


def test_intraday_split_survives_a_missing_previous_session():
    """Prev close missing (data gap): overnight and close-to-close are n/a, but the
    intraday leg is still measured, with the open weight drifted from the last
    close we have, and equals what it would be had the gap day been there."""
    import pandas as pd
    from recap import config, session
    t, etf = config.TICKER, config.SECTOR_ETF
    d0, d1, d2 = pd.to_datetime(["2026-12-21", "2026-12-22", "2026-12-23"])
    full_c = pd.DataFrame({t: [141.44, 134.93, 140.81], etf: [465.93, 443.84, 451.68]}, index=[d0, d1, d2])
    opens = pd.DataFrame({t: [145.0, 134.9, 133.91], etf: [469.3, 444.0, 438.33]}, index=[d0, d1, d2])
    w0 = 0.18
    w1 = w0 * (134.93 / 141.44) / (443.84 / 465.93)          # drift to the 22 Dec close
    full = session.split_returns(full_c, opens, d2, d1, w_prev=w1)
    holey_c = full_c.copy()
    holey_c.loc[d1] = float("nan")
    weights = pd.Series([w0, w0, w0], index=[d0, d1, d2])
    s = session.split_returns(holey_c, opens, d2, d1, w_prev=w0, weights=weights)
    assert s.loc[t, "Overnight"] != s.loc[t, "Overnight"]          # NaN
    assert s.loc[config.SECTOR_BENCHMARK, "Close to close"] != s.loc[config.SECTOR_BENCHMARK, "Close to close"]
    assert abs(s.loc[config.SECTOR_BENCHMARK, "Intraday"] - full.loc[config.SECTOR_BENCHMARK, "Intraday"]) < 1e-12


def test_chart_line_keeps_the_move_across_a_data_gap(monkeypatch):
    """The ex-NVDA chart line must end where it would without the gap (it spans
    the gap), while the reported daily return across the gap stays n/a."""
    import pandas as pd
    from recap import config, prices
    t, etf, name = config.TICKER, config.SECTOR_ETF, config.SECTOR_BENCHMARK
    idx = pd.to_datetime(["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"])
    full = pd.DataFrame({t: [100.0, 102.0, 97.0, 101.0], etf: [400.0, 404.0, 385.0, 392.0]}, index=idx)
    monkeypatch.setattr(benchmark, "live_weight", lambda: None)
    monkeypatch.setattr(benchmark, "recorded_weights", lambda: pd.Series([0.18], index=[idx[0]]))
    c_full, r_full = benchmark.add_ex_benchmark(full, prices.daily_returns(full))
    holey = full.copy()
    holey.loc[idx[2]] = float("nan")
    c_gap, r_gap = benchmark.add_ex_benchmark(holey, prices.daily_returns(holey))
    assert abs(c_gap[name].iloc[-1] - c_full[name].iloc[-1]) < 1e-9
    assert pd.isna(c_gap[name].iloc[2])                   # the gap shows as a break
    assert pd.isna(r_gap[name].iloc[-1])                  # never a two-day "daily" return
