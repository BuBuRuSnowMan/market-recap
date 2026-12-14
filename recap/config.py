"""All the knobs in one place.

WHY: Hard-coded numbers scattered across files are the #1 source of "why does it
do that?" bugs. Keeping every tunable here means you change one file to adapt
the recap to a different stock or a stricter threshold.
"""
import os
from zoneinfo import ZoneInfo

# --- Coverage -----------------------------------------------------------------
TICKER = "NVDA"
COMPANY_NAME = "NVIDIA"
SEC_CIK = "0001045810"  # NVIDIA's SEC Central Index Key (10 digits, zero-padded)

# Benchmarks used to separate "NVDA-specific" moves from "the whole market moved".
SECTOR_ETF = "SMH"  # VanEck Semiconductor ETF: the closest peer basket
BENCHMARKS = ["QQQ", "SPY", SECTOR_ETF]  # downloaded from Yahoo
# NVDA is ~18% of SMH, so we compare against SMH with NVDA backed out
# (built in recap/benchmark.py). This is the column name used everywhere.
SECTOR_BENCHMARK = "SMH ex-NVDA"
SECTOR_BENCHMARK_LONG = "Semiconductor ETF ex-NVIDIA"

# Peers and suppliers whose news often moves NVDA. Name is what we search for.
PEERS = {
    "AMD": "AMD",
    "TSM": "TSMC",
    "AVGO": "Broadcom",
    "MSFT": "Microsoft",
    "META": "Meta Platforms",
}

# --- Notable-move rule --------------------------------------------------------
# A day is "notable" if EITHER condition holds:
#   1. |NVDA return - SMH ex-NVDA return| is more than Z_THRESHOLD standard deviations
#      of that excess return over the previous VOL_WINDOW trading days, or
#   2. the same excess is more than Z_THRESHOLD x its EWMA volatility (RiskMetrics,
#      decay factor EWMA_LAMBDA = 0.94, half-life ~11 trading days): "unusual for
#      NOW", reacting faster to a calm or turbulent regime (BuBa, 14 Dec), or
#   3. |NVDA return| is larger than ABS_MOVE_THRESHOLD outright.
VOL_WINDOW = 60
Z_THRESHOLD = 2.0
EWMA_LAMBDA = 0.94
# 5%, not 3%: NVDA's daily volatility is ~3.4%, so a 3% move is an ordinary day
# and flagged 25% of sessions. At 5% about 1 day in 9 is flagged.
ABS_MOVE_THRESHOLD = 0.05

# --- Chart --------------------------------------------------------------------
CHART_LOOKBACK_DAYS = 365  # calendar days shown on the chart

# --- Time ---------------------------------------------------------------------
# US equities close at 16:00 New York time. News "belongs" to a trading day if it
# was published after the previous close and up to this day's close.
# Exact close times (incl. 1pm half-days) come from the NYSE calendar in attribution.py.
MARKET_TZ = ZoneInfo("America/New_York")

# --- Secrets & identity (read from the environment, never committed) ---------
# WHY env vars: code goes to GitHub; keys must not. Set these in your shell
# (export FINNHUB_API_KEY=...) or later as GitHub Actions secrets.
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "")
FRED_API_KEY = os.getenv("FRED_API_KEY", "")
# The SEC asks every automated client to identify itself with a name and email.
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "market-recap personal research script")

# --- Output -------------------------------------------------------------------
REPORTS_DIR = "reports"
HTTP_TIMEOUT = 20  # seconds; never let one slow site hang the whole run
