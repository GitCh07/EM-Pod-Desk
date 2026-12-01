"""Read the index an ETF or fund tracks from its own prospectus on SEC EDGAR (497K, else 485BPOS).
The benchmark is never typed into config: it is whatever the latest filing says, with the filing linked."""
import os
import re
from datetime import date, datetime, timedelta

CACHE_DAYS = 30
CUE = re.compile(r"\b(?:track|replicate)", re.I)
# "of the <Capitalised Words ... Index>" within a short window after the cue. Words may be J.P., GBI-EM, 100.
NAME = re.compile(r"\bof (?:the )?([A-Z0-9][\w.&'’/\-]*\s(?:(?:[A-Z0-9][\w.&'’/\-]*|ex|and|de)\s)*?Index)\b")
WINDOW = 250
# Words that start a placeholder, not a real index name ("the Underlying Index", "its Target Index").
GENERIC = {"Underlying", "Target", "Benchmark", "Reference", "Index", "Fund", "Fund's", "Primary", "Secondary"}


def _clean(s):
    return re.sub(r"\s+", " ", s.replace("®", "").replace("™", "")).strip()


def extract_index_name(text):
    """(index name, the text it came from) or None. Looks just after each 'track'/'replicate' for
    'of the <Name> Index'; generic phrases like 'of an index composed of' never match."""
    text = _clean(text)
    for cue in CUE.finditer(text):
        window = text[cue.start():cue.start() + WINDOW]
        for m in NAME.finditer(window):
            name = m.group(1).strip()
            if name.split()[0] not in GENERIC:
                return name, window[:m.end() + 40]
    return None


def _edgartools_finder(user_agent):
    os.environ.setdefault("EDGAR_RATE_LIMIT_PER_SEC", "8")  # SEC asks for under 10 a second
    os.environ.setdefault("EDGAR_HTTP_TIMEOUT", "15")
    import edgar
    edgar.set_identity(user_agent)

    def find(ticker):
        fund = edgar.funds.Fund(ticker)
        for form in ("497K", "485BPOS"):
            filings = fund.get_filings(series_only=True, form=form)
            if filings is not None and len(filings) > 0:
                f = filings.latest()
                return f.text(), f.homepage_url, date.fromisoformat(str(f.filing_date)[:10]), form
        raise LookupError(f"No 497K or 485BPOS filing found on EDGAR for {ticker}")
    return find


def benchmark_for(ticker, user_agent, store, finder=None):
    blank = dict(ticker=ticker, index_name=None, excerpt="", filing_url="", filing_date=None, form="", error=None)
    if not user_agent:
        return {**blank, "error": "EDGAR_USER_AGENT not set"}
    key = f"benchmark:{ticker}"
    cached = store.get_kv(key) if store else None
    if cached and datetime.fromisoformat(cached["_saved_at"]) > datetime.now() - timedelta(days=CACHE_DAYS):
        return {k: v for k, v in cached.items() if k != "_saved_at"}
    try:
        text, url, filed, form = (finder or _edgartools_finder(user_agent))(ticker)
    except Exception as e:
        return {**blank, "error": f"EDGAR lookup failed: {type(e).__name__}: {e}"}
    hit = extract_index_name(text)
    out = {**blank, "filing_url": url, "filing_date": filed.isoformat(), "form": form}
    if hit:
        out.update(index_name=hit[0], excerpt=hit[1][:400])
    else:
        out["error"] = f"Benchmark not found in {form} filed {filed.isoformat()}"
    if store:
        store.put_kv(key, out)
    return out
