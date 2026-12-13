# market-recap

Daily NVIDIA (NVDA) recap: a one-year price chart against the semiconductor sector,
a check for whether today's move was unusual, and the news that may explain it.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export SEC_USER_AGENT="market-recap your-name your-email@example.com"  # SEC asks for this
export FINNHUB_API_KEY=...   # optional, free at finnhub.io/register
export FRED_API_KEY=...      # optional, free at fredaccount.stlouisfed.org
python run_daily.py                    # latest trading day
python run_daily.py --date 2026-11-23  # any past trading day
pytest -q                              # tests for the core rules
```

Output: `reports/YYYY-MM-DD.md` (the recap), `reports/YYYY-MM-DD.txt` (plain sentences for text-to-speech) and `reports/YYYY-MM-DD.png` (the chart).

## How it works

| Step | File | What it does |
|---|---|---|
| 1 | `recap/prices.py` | Daily prices for NVDA, QQQ, SPY, SMH from Yahoo Finance |
| 2 | `recap/attribution.py` | Flags notable days; picks news between the previous close and this close; ranks it |
| 3 | `recap/sources/*.py` | One adapter per source: SEC EDGAR, NVIDIA press releases, analyst actions, Google News (incl. peers), Finnhub, FRED |
| 4 | `recap/chart.py`, `recap/report.py` | Chart PNG and Markdown recap |

All settings (ticker, peers, thresholds) live in `recap/config.py`.

## Known limits

- Rules-based: headlines are candidate explanations, not proven causes.
- Google News gives headlines only, and for older dates often a date without a time.
- NVIDIA's press-release feed only holds the latest ~20 releases.
