"""SEC EDGAR filings: 8-K material events, 10-Q/10-K reports, Form 4 insider trades.

Official, free, no key. The SEC only asks for a User-Agent naming who you are
and at most 10 requests a second; we make one request per run.
"""
from collections import Counter
from datetime import datetime, timezone

from recap import config
from recap.models import NewsItem, SourceResult
from recap.sources import _http

NAME = "SEC EDGAR"

# 8-K "items" are standard codes for what happened. Translating them turns
# "8-K 2.02" into something a human understands at a glance.
EIGHT_K_ITEMS = {
    "1.01": "material agreement",
    "2.02": "earnings results",
    "2.05": "restructuring costs",
    "5.02": "executive/director change",
    "5.07": "shareholder vote results",
    "7.01": "Reg FD disclosure",
    "8.01": "other material event",
}
FORM_LABELS = {
    "10-Q": "Quarterly report (10-Q)",
    "10-K": "Annual report (10-K)",
    "4": "Insider transaction (Form 4)",
    "144": "Proposed insider sale (Form 144)",
    "SC 13G": "Large holder stake (13G)",
    "SC 13G/A": "Large holder stake update (13G/A)",
}


def fetch(start: datetime, end: datetime) -> SourceResult:
    result = SourceResult(NAME)
    try:
        url = f"https://data.sec.gov/submissions/CIK{config.SEC_CIK}.json"
        data = _http.get(url, headers={"User-Agent": config.SEC_USER_AGENT}).json()
    except Exception as exc:  # broad on purpose: any failure becomes a note in the report
        result.error = str(exc)
        return result

    recent = data["filings"]["recent"]
    cik = int(config.SEC_CIK)
    insider_counts: Counter = Counter()
    last_insider: dict[str, datetime] = {}

    for i, form in enumerate(recent["form"]):
        accepted = datetime.fromisoformat(recent["acceptanceDateTime"][i].replace("Z", "+00:00"))
        if not (start < accepted <= end):
            continue
        accession = recent["accessionNumber"][i].replace("-", "")
        doc_url = (f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/"
                   f"{recent['primaryDocument'][i]}")

        # Executives often file a dozen Form 4s in one day. Listing each one
        # buries the signal, so we count them and emit a single summary line.
        if form in ("4", "144"):
            insider_counts[form] += 1
            last_insider[form] = max(accepted, last_insider.get(form, accepted))
            continue

        if form.startswith("8-K"):
            codes = [c.strip() for c in recent["items"][i].split(",") if c.strip()]
            meaning = ", ".join(EIGHT_K_ITEMS.get(c, c) for c in codes if c != "9.01")
            title = f"8-K filed: {meaning or 'current report'}"
        else:
            title = FORM_LABELS.get(form, f"Form {form} filed")
        result.items.append(NewsItem(accepted, NAME, title, doc_url, "SEC", "filing"))

    for form, n in insider_counts.items():
        label = FORM_LABELS[form]
        title = f"{n} x {label}" if n > 1 else label
        search = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type={form}"
        result.items.append(NewsItem(last_insider[form].astimezone(timezone.utc), NAME,
                                     title, search, "SEC", "insider"))
    return result
