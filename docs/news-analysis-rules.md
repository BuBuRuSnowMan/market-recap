# Stage 2: news analysis rules (the 4:32pm message)

Agreed with BuBa on 13-14 Dec 2026. The scheduled task's instructions follow
these; if the two differ, update both in the same change.

## Selecting stories
- Start from the WHOLE headline list in the raw report (top list and folded
  section). Merge reports of the same event; keep every outlet and the
  earliest PRECISE release time (a date-only stamp never counts; if no
  precise time exists, the story goes under "Time not known").
- Old stories: drop a story whose own publication date falls outside
  [previous close, this close), unless there is a genuinely new development
  in the window; then keep it and say what is new.
- Score each story 1-5 using these anchors:
  - Relevance (filter only, not shown): must be >= 4 (about Nvidia itself).
  - Importance: 1 = no plausible price effect; 3 = could move the stock about
    1-2% (e.g. broker target changes, a mid-sized deal); 5 = core to the
    investment thesis (earnings and guidance, CEO change, export ban).
  - Surprise: 1 = fully expected or already known; 3 = partly anticipated;
    5 = unforeseen.
- Include a story if relevance >= 4 AND importance + surprise >= 7 of 10
  (ceiling about 10; note the rest as "and N more"). Always include primary
  sources (filings, company releases) and credible relevance-5 scoops ("1
  outlet only"), even below 7.
- Ignore evergreen opinion pieces, TV segment listings and marketing blogs.

## Reading the source
- Read the full text and write your own summary of the substance. Never a bare
  headline or form name.
- SEC 8-K: the cover page has no content; read the exhibits (EX-99.1 press
  release, EX-99.2 CFO commentary).
- A site that blocks automated reading (e.g. CNBC) is not a paywall: use
  same-day, same-event free wire coverage, crediting the original. Only if
  none exists: "headline only, the site blocks automated reading".
- Paywalled with no free same-event coverage: "headline only, behind a
  paywall".
- Numbers come from primary documents (press release, CFO commentary, 10-Q,
  transcript) where they exist, not from media retellings.
- Also count as sources: broker rating and price-target changes, Form 4
  (insider trades), 13D/13G (large holders), S-3/424B (share offerings).

## Consensus and yardsticks
- Record each consensus figure's source, date, number of analysts if known,
  and basis (GAAP or non-GAAP, which period). Compare like with like.
- If no public consensus exists, say so and compare against company guidance
  and the same quarter a year ago instead.

## Sector and market drivers (BuBa 14 Dec)
- A short "## Sector and market drivers" section right after the opening
  paragraph, before the Nvidia stories. Summarised: 3-4 bullets, no
  What happened / Read / Why blocks and no scores.
- Market: S&P 500 and Nasdaq moves, the SPY overnight vs session split, the
  main stated cause from a free market wrap (AP or Reuters copies), the
  10-year yield, and any Fed or macro data that day.
- Chips: SOX (or SMH) move and its overnight vs session split; the biggest
  and smallest movers among the main SMH holdings (Yahoo daily prices); the
  stated causes from same-day sector news.
- End with a one-line read: broad risk-off or sector-specific. If no clear
  cause is found, say so. Events after the close (e.g. after-hours earnings)
  are outside the window and cannot explain the day.
## Writing each story
- Title led by its first-release time (New York) and outlet, grouped under
  "Overnight news, after the previous close and before the open", "During
  the session" and "Time not known", in time order.
- **What happened** (facts, numbers), **Read** (bullish / bearish / mixed for
  NVDA), **Why** (2-4 sentences on the mechanism: revenue, margins, risk or
  the valuation multiple), then "Importance N of 5. Surprise N of 5."
  Relevance is not shown.
- Comparison basis: every beat, miss, strong, weak or "soft spot" says what it
  is measured against, using Nvidia's own benchmarks (consensus, prior
  quarter, a year ago, its multi-year range or targets, earlier guidance), not
  other companies. If no consensus exists, say so.
- Earnings: explain guidance assumptions in plain words (e.g. China revenue
  excluded and how big it was; an extra fiscal week; the stated reason for a
  margin change and whether it was flagged earlier). Say GAAP or non-GAAP
  and never mix them in one comparison.

## Opening paragraph
- First line: "Likely drivers:" one sentence naming the main cause(s).
- Then NVDA close-to-close vs SMH ex-NVIDIA and vs the S&P 500 (SPY), the
  gap in points, the beta-adjusted excess, relative volume, and the overnight
  and intraday moves for BOTH NVDA and SMH ex-NVIDIA.
- If the run happens before the official close, label it "partial day" and
  never treat the last price as the close. The open is the official opening
  auction price.
- News in the final minutes before the close (or released at the close)
  gets "limited time to price in".

## Number checks before posting
- "Cut / lowered / fell" need new < old; "raised / rose" need new > old;
  always "from OLD to NEW".
- Beat = actual > expected; miss = actual < expected.
- Overnight and intraday legs compound to close-to-close (within 0.1 point)
  and match the report's signs.
- A read must not contradict the numbers it cites. Unresolvable: leave the
  figure out.
- Units and periods: say quarter vs year, GAAP vs non-GAAP, billions vs
  millions; "%" for changes in a quantity, "percentage points" for the gap
  between two percentages.
- No prices from after the window (no look-ahead).

## Output
- One Markdown file plus the chart; no .txt. Saved as
  `reports/YYYY-MM-DD-news.md` and committed straight to main (no PR), touching
  nothing outside `reports/`; also kept in the project files and posted. Aim for about one page. Each story ends with source
  numbers [n]; a numbered Sources list closes the file (original article URL
  preferred; the free wire copy actually read; for filings, the exhibit).
- The chat message carries the same text without the Sources list.
- Ends: "These are possible explanations, not proven causes. The reads and
  scores are Claude's judgement."
