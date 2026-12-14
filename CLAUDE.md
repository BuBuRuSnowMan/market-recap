# market-recap

Daily recap of US AI equities, starting with NVDA. Python.

## Working with BuBa
- First-time Claude Code user: explain each decision briefly, teaching tone.
- Correct finance/AI wording in replies.
- Ask before pushing, opening or merging PRs. Never commit to main.

## Workflow
- Agree a short plan before coding.
- Small stacked PRs, each with a reviewer's guide (core logic vs plumbing).
- Independent review on PRs that add logic; focused re-review after fixes.

## Code rules
- Free data sources only (approved: SEC EDGAR, NVIDIA IR, Google News,
  Finnhub, Yahoo Finance, FRED).
- API keys only via env vars (FINNHUB_API_KEY, FRED_API_KEY). Never in code.
- Run tests with `pytest` before every push; add a test for every rule.
- Lint workflow files with `actionlint` before pushing them.

## Finance rules
- No look-ahead bias: news window = [prev close, this close), end exclusive.
- Use the NYSE calendar for sessions and half-days.
- Never treat an intraday price as the close.
- Notable day: excess move vs SMH beyond 2 std devs (60-day, past days only),
  or an absolute NVDA move above 5%.

## Outputs
- Each day: `reports/YYYY-MM-DD.md` (report) and `.png` (chart). No .txt
  (BuBa, 14 Dec). The 4:32pm task posts its analysed news as Markdown
  (what happened, read, why, importance and surprise, sources) plus the chart.
- Timing follows US market time: GitHub Actions builds and commits the report
  17 minutes after the NYSE close (half-days included); a Claude scheduled task
  posts the scored news items 32 minutes after the close, each with its
  first-release time (New York) and whether it came before the open or during
  the session.
- Charts: review every chart with the dataviz skill (aesthetics and data-ink)
  before showing BuBa, then let BuBa take the final look. Labels must never
  overlap (`tests/test_chart.py` guards this).
- Next to the chart: a table splitting the latest session into overnight
  (previous close to open) and intraday (open to close) returns.
