# market-recap

Daily recap of US AI equities, starting with NVDA. Python.
Two-stage pipeline (see README "Pipeline map"): Stage 1 = GitHub script
(data, deterministic, tested); Stage 2 = Claude scheduled task (analysis).

## Hard constraints (never break)
- Never commit to main. Ask BuBa before pushing, opening or merging a PR.
  Only exception: the daily automated outputs (Stage 1 report and chart,
  Stage 2 analysed news) are committed straight to main, inside `reports/`
  only (BuBa, 14 Dec). Code, tests, docs and rules always go through a PR.
- Free data sources only (SEC EDGAR, NVIDIA IR, Google News, Finnhub,
  Yahoo Finance, FRED). Keys only via env vars / GitHub secrets
  (FINNHUB_API_KEY, FRED_API_KEY, SEC_USER_AGENT); never in code or logs.
- No look-ahead bias: news window = [prev close, this close), end exclusive.
- Never weaken, skip or delete a test to make it pass; fix the code.
- Never present a guess as a fact: if a figure can't be verified, leave it out
  or say so.

## Working with BuBa
- First-time Claude Code user: explain each decision briefly, teaching tone.
- Correct finance/AI wording in replies.
- BuBa judges by output: show real dry runs across distinct scenarios.

## Workflow
- Agree a short plan before coding.
- Small stacked PRs, each with a reviewer's guide (core logic vs plumbing).
- Independent review on PRs that add logic; focused re-review after fixes.
- Run `pytest` before every push; add a test for every rule.
- Lint workflow files with `actionlint` before pushing them.

## Finance rules (Stage 1)
- Use the NYSE calendar for sessions and half-days.
- Never treat an intraday price as the close.
- Prices follow the NYSE calendar. A session Yahoo leaves out is refilled
  (Yahoo again, then our archive `data/prices.csv`); if it can't be, returns
  spanning it are n/a and the report opens with a data-gap warning. Never show
  a multi-day move as one day.
- Benchmark: semiconductor ETF ex-NVIDIA = SMH with NVDA backed out at its
  prior-close weight (live Yahoo weight only if plausible; recorded daily).
- Notable day: NVDA excess move vs SMH ex-NVIDIA beyond 2 std devs of EITHER
  its 60-day volatility ("unusual vs the norm") OR its EWMA volatility
  (lambda 0.94, half-life ~11 days, "unusual for now"), past days only; or an
  absolute NVDA move above 5%. The report says which rule fired.
- Also reported: vs SPY, sector and market beta (60-day, inputs winsorised
  at median +/- 3 MAD-based std devs per window) with beta-adjusted
  excess, relative volume (20-day) and unusual volume (> 2 std devs).
- Overnight = open / previous close - 1; intraday = close / open - 1; the two
  legs compound exactly to close-to-close (ex-NVIDIA intraday uses the
  open-drifted weight).
- News: cluster same-story headlines; each story keeps its EARLIEST known
  first-release time (New York) and is tagged after the previous close /
  before the open / during the session / time unknown. Breadth counts
  independent outlets only (syndicated copies add nothing); a single-outlet
  story can still rank high (hidden-gem slot).

## Outputs
- Stage 1 (NYSE close + 17 min, half-days included): `reports/YYYY-MM-DD.md`
  (raw report: prices, split table, every headline with time) and `.png`
  (chart). No .txt.
- Stage 2 (close + 32 min): `reports/YYYY-MM-DD-news.md` (analysed news),
  committed straight to main next to the Stage 1 files, and posted with the
  chart in the project chat. Rules: `docs/news-analysis-rules.md`.
- Charts: review every chart with the dataviz skill before showing BuBa.
  Labels must never overlap (`tests/test_chart.py` guards this). Next to the
  chart: a table splitting the latest session into overnight and intraday for
  NVDA, SMH ex-NVIDIA and the excess.
