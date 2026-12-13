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
