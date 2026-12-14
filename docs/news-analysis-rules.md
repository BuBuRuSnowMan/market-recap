# Stage 2: news analysis rules (the 4:32pm message)

Agreed with BuBa on 13-14 Dec 2026. The scheduled task's instructions follow
these; if the two differ, update both in the same change.

## Selecting stories
- Start from the WHOLE headline list in the raw report (top list and folded
  section). Merge reports of the same event; keep every outlet and the
  earliest release time.
- Score each story 1-5 on relevance, importance and surprise. Include every
  story with relevance >= 4 and total >= 11 of 15 (ceiling 10). A
  single-outlet story from a credible outlet or primary source with relevance
  5 is always included ("1 outlet only").
- Drop a story whose own publication date falls outside
  [previous close, this close).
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
- NVDA close-to-close vs SMH ex-NVIDIA and the gap in points, then the
  overnight and intraday moves for BOTH.

## Number checks before posting
- "Cut / lowered / fell" need new < old; "raised / rose" need new > old;
  always "from OLD to NEW".
- Beat = actual > expected; miss = actual < expected.
- Overnight and intraday legs compound to close-to-close (within 0.1 point)
  and match the report's signs.
- A read must not contradict the numbers it cites. Unresolvable: leave the
  figure out.

## Output
- One Markdown file plus the chart; no .txt. Each story ends with source
  numbers [n]; a numbered Sources list closes the file (original article URL
  preferred; the free wire copy actually read; for filings, the exhibit).
- The chat message carries the same text without the Sources list.
- Ends: "These are possible explanations, not proven causes. The reads and
  scores are Claude's judgement."
