import numpy as np
import pandas as pd

from recap import prices


def _frame(tickers, empty=()):
    idx = pd.bdate_range("2026-12-01", periods=3)
    cols = pd.MultiIndex.from_product([["Open", "Close", "Volume"], tickers])
    data = pd.DataFrame(1.0, index=idx, columns=cols)
    for t in empty:
        data.loc[:, (slice(None), t)] = np.nan
    return data


def test_a_ticker_yahoo_dropped_is_fetched_again():
    calls = []

    def fake(tickers):
        calls.append(list(tickers))
        # first call: SPY comes back empty (rate limit); the retry returns it
        return _frame(tickers, empty=("SPY",) if len(calls) == 1 else ())

    data = prices._download(["NVDA", "SPY", "SMH"], "2026-12-01", None, downloader=fake)
    assert calls == [["NVDA", "SPY", "SMH"], ["SPY"]]
    assert not data["Close"]["SPY"].isna().any()


def test_no_retry_when_nothing_is_missing():
    calls = []

    def fake(tickers):
        calls.append(list(tickers))
        return _frame(tickers)

    prices._download(["NVDA", "SPY"], "2026-12-01", None, downloader=fake)
    assert len(calls) == 1


def test_gives_up_after_the_retries_and_leaves_the_gap():
    calls = []

    def fake(tickers):
        calls.append(list(tickers))
        return _frame(tickers, empty=("SPY",))

    data = prices._download(["NVDA", "SPY"], "2026-12-01", None, downloader=fake)
    assert len(calls) == 1 + prices.RETRIES
    assert data["Close"]["SPY"].isna().all()   # shown as n/a, never invented


# --- Missing sessions (data-completeness check) -----------------------------
# Real case: on 23 Dec 2026 Yahoo's daily history had no 22 Dec row, and the
# report showed the 21->23 Dec two-day move as one day.

from datetime import datetime, timezone

from recap import report


def _yahoo(days, tickers=("NVDA", "SMH"), drop=(), price=100.0):
    """A Yahoo-shaped frame (Open/Close/Volume x ticker) for the given days,
    with the `drop` days left out entirely, as Yahoo did with 22 Dec."""
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in days if d not in drop])
    cols = pd.MultiIndex.from_product([["Open", "Close", "Volume"], list(tickers)])
    data = pd.DataFrame(price, index=idx, columns=cols)
    for i, d in enumerate(idx):           # distinct prices per day
        data.loc[d, ("Close", slice(None))] = price + i
        data.loc[d, ("Open", slice(None))] = price + i - 0.5
    return data


DEC = ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"]
EMPTY = pd.DataFrame(columns=["date", "ticker", "open", "close", "volume"])


def _no_yahoo(tickers):
    return pd.DataFrame()


def test_a_session_yahoo_left_out_becomes_a_gap_not_a_skipped_day():
    f = prices.complete_sessions(_yahoo(DEC, drop={"2026-12-22"}), ["NVDA", "SMH"],
                                 archive=EMPTY, downloader=_no_yahoo)
    assert pd.Timestamp("2026-12-22") in f["Close"].index
    assert f["Close"].loc["2026-12-22"].isna().all()
    assert prices.data_gaps(f["Close"], f["Open"], ["NVDA", "SMH"]) == [pd.Timestamp("2026-12-22")]


def test_return_after_a_gap_is_na_never_a_two_day_move():
    f = prices.complete_sessions(_yahoo(DEC, drop={"2026-12-22"}), ["NVDA", "SMH"],
                                 archive=EMPTY, downloader=_no_yahoo)
    r = prices.daily_returns(f["Close"])
    assert r.loc["2026-12-23"].isna().all()
    assert r.loc["2026-12-21"].notna().all()


def test_holidays_and_weekends_are_not_gaps():
    # 24 Dec half-day and 26 Dec are sessions; 25 Dec (holiday) and the weekend are not.
    days = ["2026-12-23", "2026-12-24", "2026-12-28"]
    f = prices.complete_sessions(_yahoo(days), ["NVDA", "SMH"], archive=EMPTY, downloader=_no_yahoo)
    assert pd.Timestamp("2026-12-25") not in f["Close"].index
    assert prices.data_gaps(f["Close"], f["Open"], ["NVDA", "SMH"]) == []


def test_gap_is_refilled_when_yahoo_answers_the_second_ask():
    def again(tickers):
        return _yahoo(["2026-12-22"], tickers=tickers, price=500.0)

    f = prices.complete_sessions(_yahoo(DEC, drop={"2026-12-22"}), ["NVDA", "SMH"],
                                 archive=EMPTY, downloader=again)
    assert f["Close"].at[pd.Timestamp("2026-12-22"), "NVDA"] == 500.0
    assert prices.data_gaps(f["Close"], f["Open"], ["NVDA", "SMH"]) == []


def test_gap_is_refilled_from_the_archive_rescaled_to_yahoos_adjustment():
    # Yahoo now: 21 Dec close 102. Archive (saved before a later dividend
    # re-adjustment) had 21 Dec at 204 and 22 Dec at 210, so factor = 0.5.
    archive = pd.DataFrame({
        "date": pd.to_datetime(["2026-12-21", "2026-12-22"] * 2),
        "ticker": ["NVDA", "NVDA", "SMH", "SMH"],
        "open": [200.0, 206.0, 200.0, 206.0], "close": [204.0, 210.0, 204.0, 210.0],
        "volume": [1, 2, 1, 2]})
    f = prices.complete_sessions(_yahoo(DEC, drop={"2026-12-22"}), ["NVDA", "SMH"],
                                 archive=archive, downloader=_no_yahoo)
    assert f["Close"].at[pd.Timestamp("2026-12-22"), "NVDA"] == 105.0   # 210 x 102/204
    assert f["Open"].at[pd.Timestamp("2026-12-22"), "NVDA"] == 103.0    # 206 x 0.5
    assert prices.data_gaps(f["Close"], f["Open"], ["NVDA", "SMH"]) == []


def test_archive_never_stores_a_session_that_has_not_closed(tmp_path):
    path = tmp_path / "prices.csv"
    f = prices.complete_sessions(_yahoo(DEC), ["NVDA", "SMH"], archive=EMPTY, downloader=_no_yahoo)
    # 23 Dec 21:10 UTC = 4:10pm New York: closed, but not yet close + 15 minutes.
    prices.update_archive(f, ["NVDA", "SMH"], now=datetime(2026, 12, 23, 21, 10, tzinfo=timezone.utc),
                          path=str(path))
    saved = prices.load_archive(str(path))
    assert pd.Timestamp("2026-12-23") not in set(saved["date"])
    assert pd.Timestamp("2026-12-22") in set(saved["date"])


def test_archive_keeps_a_session_yahoo_later_drops(tmp_path):
    path = str(tmp_path / "prices.csv")
    later = datetime(2026, 12, 24, tzinfo=timezone.utc)
    full = prices.complete_sessions(_yahoo(DEC), ["NVDA", "SMH"], archive=EMPTY, downloader=_no_yahoo)
    prices.update_archive(full, ["NVDA", "SMH"], now=later, path=path)
    holey = prices.complete_sessions(_yahoo(DEC, drop={"2026-12-22"}), ["NVDA", "SMH"],
                                     archive=EMPTY, downloader=_no_yahoo)
    prices.update_archive(holey, ["NVDA", "SMH"], now=later, path=path)
    saved = prices.load_archive(path)
    assert ((saved["date"] == "2026-12-22") & (saved["ticker"] == "NVDA")).sum() == 1


def test_report_says_data_gap_instead_of_normal_day():
    day = pd.Timestamp("2026-12-23")
    flags = pd.DataFrame({"ret": [float("nan")], "bench_ret": [float("nan")], "excess": [float("nan")],
                          "z": [float("nan")], "z_ewma": [float("nan")], "notable": [False],
                          "notable_by": [""]}, index=[day])
    returns = pd.DataFrame({c: [float("nan")] for c in ["NVDA", "QQQ", "SPY", "SMH", "SMH ex-NVDA"]},
                           index=[day])
    md, msg = report.build(day, flags, returns, [], [], "x.png", None,
                           gaps=[pd.Timestamp("2026-12-22")])
    assert "Normal day" not in md and "DATA GAP" in md
    assert "Data gap:** no official prices for Tue 22 Dec 2026" in md
    assert "Data gap: 22 Dec missing" in msg


def test_latest_session_yahoo_dropped_is_still_a_row_and_refilled():
    # 31 Dec 2026 00:30 UTC: Yahoo's data ends on 22 Dec although 23 Dec has
    # closed. The day must not vanish: it is refilled from the archive.
    archive = pd.DataFrame({
        "date": pd.to_datetime(["2026-12-22", "2026-12-23"] * 2),
        "ticker": ["NVDA", "NVDA", "SMH", "SMH"],
        "open": [100.0, 103.0, 100.0, 103.0], "close": [102.0, 104.0, 102.0, 104.0],
        "volume": [1, 2, 1, 2]})
    days = [d for d in DEC if d <= "2026-12-22"]
    now = datetime(2026, 12, 23, 21, 30, tzinfo=timezone.utc)      # 4:30pm New York
    f = prices.complete_sessions(_yahoo(days), ["NVDA", "SMH"], end="2026-12-24",
                                 archive=archive, downloader=_no_yahoo, now=now)
    assert f["Close"].index[-1] == pd.Timestamp("2026-12-23")
    assert prices.data_gaps(f["Close"], f["Open"], ["NVDA", "SMH"]) == []


def test_latest_session_not_refillable_is_a_gap_not_a_silent_skip():
    days = [d for d in DEC if d <= "2026-12-22"]
    now = datetime(2026, 12, 23, 21, 30, tzinfo=timezone.utc)
    f = prices.complete_sessions(_yahoo(days), ["NVDA", "SMH"], end="2026-12-24",
                                 archive=EMPTY, downloader=_no_yahoo, now=now)
    assert prices.data_gaps(f["Close"], f["Open"], ["NVDA", "SMH"]) == [pd.Timestamp("2026-12-23")]


def test_a_session_still_trading_is_not_added():
    days = [d for d in DEC if d <= "2026-12-22"]
    now = datetime(2026, 12, 23, 20, 0, tzinfo=timezone.utc)       # 3pm New York
    f = prices.complete_sessions(_yahoo(days), ["NVDA", "SMH"], end="2026-12-24",
                                 archive=EMPTY, downloader=_no_yahoo, now=now)
    assert f["Close"].index[-1] == pd.Timestamp("2026-12-22")


def test_latest_session_without_prices_blocks_the_report():
    days = [d for d in DEC if d <= "2026-12-22"]
    now = datetime(2026, 12, 23, 21, 30, tzinfo=timezone.utc)
    f = prices.complete_sessions(_yahoo(days), ["NVDA", "SMH"], end="2026-12-24",
                                 archive=EMPTY, downloader=_no_yahoo, now=now)
    assert prices.latest_session_missing(f["Close"], f["Open"], ["NVDA", "SMH"])


def test_an_earlier_gap_does_not_block_the_report():
    f = prices.complete_sessions(_yahoo(DEC, drop={"2026-12-22"}), ["NVDA", "SMH"],
                                 archive=EMPTY, downloader=_no_yahoo)
    assert not prices.latest_session_missing(f["Close"], f["Open"], ["NVDA", "SMH"])
