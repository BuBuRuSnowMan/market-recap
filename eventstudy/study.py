"""One call that runs the whole event study. This is what notebooks use.

    from eventstudy import run_event_study
    res = run_event_study("2026-11-20")
    res.table()          # one row per ticker, grouped
    res.chart()          # CAR paths + reaction bars

Defaults follow common practice; every one is an argument you can change:
- market="SPY": broad-market model. Try market="SMH" to ask "did NVDA move
  more than the chip sector?", which strips out sector-wide news.
- estimation (-250, -11), window (-5, +5): see abnormal.py.
"""
from dataclasses import dataclass

import pandas as pd

from eventstudy import abnormal, data, universe, volume


@dataclass
class EventStudy:
    event_date: str
    groups: dict[str, str]          # ticker -> group
    prices: data.PriceData
    returns: abnormal.EventStudyResult
    volume: volume.VolumeResult

    def table(self, car_days: tuple[int, int] = (-1, 1)) -> pd.DataFrame:
        """Per-ticker reaction: returns, abnormal returns, t-stats and volume, by group."""
        t = self.returns.summary(car_days)
        t.insert(0, "group", [self.groups.get(x, "") for x in t.index])
        t["volume_x_normal_day0"] = self.volume.ratio.loc[0].reindex(t.index)
        t["volume_z_day0"] = self.volume.z.loc[0].reindex(t.index)
        order = {g: i for i, g in enumerate(dict.fromkeys(self.groups.values()))}
        return t.sort_values(["group", f"car_{car_days[0]}_{car_days[1]}"],
                             key=lambda s: s.map(order) if s.name == "group" else -s)

    def group_car(self) -> pd.DataFrame:
        """Equal-weighted average CAR path per group (index = relative day)."""
        car = self.returns.car
        return car.T.groupby(lambda t: self.groups.get(t, "other")).mean().T

    def chart(self, focus: str | None = None, car_days: tuple[int, int] = (-1, 1), path=None):
        from eventstudy import chart  # imported lazily: matplotlib is slow to load
        return chart.event_chart(self, focus=focus, car_days=car_days, path=path)


def run_event_study(event_date: str,
                    universe_: dict = universe.NVDA_UNIVERSE,
                    market: str = "SPY",
                    estimation: tuple[int, int] = abnormal.ESTIMATION,
                    window: tuple[int, int] = abnormal.WINDOW,
                    model: str = "market",
                    prices: data.PriceData | None = None) -> EventStudy:
    """Download prices (unless given), then compute abnormal returns and volume."""
    tickers = universe.tickers(universe_)
    if market not in tickers:
        tickers.append(market)
    prices = prices or data.load_for_event(tickers, event_date, estimation[0], window[1])
    ret = abnormal.market_model(prices.returns(), market, event_date, estimation, window, model)
    vol = volume.abnormal_volume(prices.volumes, event_date, estimation, window)
    return EventStudy(event_date, universe.group_of(universe_), prices, ret, vol)
