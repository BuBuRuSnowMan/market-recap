"""Who to look at around an event: the company, its rivals and its supply chain.

WHY a hand-curated list instead of an automatic "peers" lookup: free peer lists
(Yahoo's "people also watch", SIC codes) mix in irrelevant names. Analysts keep
their own coverage universe and edit it as their view of the industry changes.
This file is yours to edit: add a group, move a ticker, delete what you don't
follow.

US listings only (ADRs for TSMC and ASML), so every ticker trades on the same
clock as NVDA. Mixing in Seoul or Taipei listings would misalign event days,
because their session ends before New York opens.
"""

# Each group maps ticker -> short description (shown in notebooks and charts).
NVDA_UNIVERSE: dict[str, dict[str, str]] = {
    "focus": {
        "NVDA": "NVIDIA",
    },
    "competitors": {
        "AMD": "AMD (GPUs, CPUs)",
        "AVGO": "Broadcom (custom AI chips, networking)",
        "INTC": "Intel",
        "MRVL": "Marvell (custom AI chips)",
    },
    "suppliers": {  # upstream: who NVDA buys from
        "TSM": "TSMC (foundry, ADR)",
        "ASML": "ASML (lithography tools, ADR)",
        "MU": "Micron (HBM memory)",
        "AMKR": "Amkor (chip packaging)",
    },
    "customers": {  # downstream: who buys NVDA's chips
        "MSFT": "Microsoft (cloud)",
        "META": "Meta Platforms",
        "GOOGL": "Alphabet (cloud)",
        "AMZN": "Amazon (AWS)",
        "ORCL": "Oracle (cloud)",
        "SMCI": "Super Micro (AI servers)",
        "DELL": "Dell (AI servers)",
    },
    "benchmarks": {
        "SPY": "S&P 500 ETF",
        "QQQ": "Nasdaq 100 ETF",
        "SMH": "Semiconductor ETF",
    },
}


def tickers(universe: dict = NVDA_UNIVERSE, groups: list[str] | None = None) -> list[str]:
    """Flat list of tickers, optionally only from some groups, in file order."""
    names = groups or list(universe)
    return [t for g in names for t in universe[g]]


def group_of(universe: dict = NVDA_UNIVERSE) -> dict[str, str]:
    """ticker -> group name, e.g. {"TSM": "suppliers", ...}."""
    return {t: g for g, members in universe.items() for t in members}
