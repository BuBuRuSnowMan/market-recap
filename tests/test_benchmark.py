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
