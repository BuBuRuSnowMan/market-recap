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

## Event studies (ad hoc research)

`eventstudy/` is a reusable toolkit for asking "how did the market react to X?":

| Module | What it does |
|---|---|
| `universe.py` | Coverage universe: NVDA, competitors, suppliers, customers, benchmarks (edit freely) |
| `data.py` | Prices and volumes for any ticker list, with enough history for the model |
| `abnormal.py` | **Core maths:** market-model abnormal returns (AR), CAR, t-stats |
| `volume.py` | **Core maths:** abnormal volume (× normal, and log-volume z-score) |
| `news.py` | Headlines for any company and date window (Google News, plus Finnhub if keyed) |
| `chart.py` | The standard event-window figure |
| `study.py` | `run_event_study("2026-11-12")`: all of the above in one call |

Worked example: [`notebooks/01_nvda_ceo_event_study.ipynb`](notebooks/01_nvda_ceo_event_study.ipynb).

### Run it in the cloud with GitHub Codespaces

The `.devcontainer/` folder tells Codespaces how to build the machine: Python 3.12,
Jupyter, every library in `requirements*.txt`, this repo installed as a package,
and the Claude Code CLI. Nothing is stored on your laptop.

1. **Add your keys once** (optional, but needed for Finnhub news and FRED):
   github.com → your profile picture → **Settings** → **Codespaces** → **Secrets** →
   **New secret**. Add `FINNHUB_API_KEY`, `FRED_API_KEY` and `SEC_USER_AGENT`, and
   under *Repository access* pick `market-recap`. These are separate from the
   GitHub Actions secrets the daily recap uses.
2. **Create the Codespace:** on the repo page, click **Code** → **Codespaces** →
   **Create codespace on main** (or on a branch). The first build takes about 3–5 minutes;
   after that it starts in seconds.
3. **Open the notebook** (it opens automatically), click **Select Kernel** →
   *Python Environments* → *Python 3.12*, then **Run All**.
4. **Use Claude Code:** open the terminal (Ctrl+`), run `claude`, sign in once,
   and ask things like *"run an event study on AMD around its last earnings date"*.

Cost: personal GitHub accounts get a free monthly Codespaces allowance (about 60 hours
on this 2-core machine). Codespaces stop after 30 minutes idle; **delete** old ones at
github.com/codespaces so their storage doesn't count against the free quota.
