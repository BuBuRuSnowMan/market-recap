"""Event-study toolkit: how did a stock, its rivals and its supply chain react to news?

Modules (each usable on its own):
    universe  who to look at (edit NVDA_UNIVERSE to change coverage)
    data      prices and volumes from Yahoo Finance
    abnormal  market-model abnormal returns (AR, CAR, t-stats)  <- core maths
    volume    abnormal trading volume                           <- core maths
    news      headlines for any company and date window
    chart     the standard event-window figure
    study     run_event_study(): all of the above in one call
"""
from eventstudy.study import EventStudy, run_event_study

__all__ = ["EventStudy", "run_event_study"]
