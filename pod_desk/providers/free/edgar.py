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


URL = re.compile(r"\b(?:https?://|www\.)[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+(?:/[^\s\"'<>()]*)?")


def docs_url(text):
    """The web address a summary prospectus must print on its cover (SEC Rule 498) for the fund's
    prospectus, reports and other documents. That page is where issuers post factsheets."""
    for m in URL.finditer(text or ""):
        u = m.group(0).rstrip(".,;:")
        if "sec.gov" in u.lower():
            continue
        return u if u.lower().startswith("http") else f"https://{u}"
    return None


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
                series, cls = getattr(fund, "series", None), getattr(fund, "share_class", None)
                meta = dict(name=getattr(series, "name", None), class_name=getattr(cls, "name", None),
                            series_id=getattr(series, "series_id", None))
                return f.text(), f.homepage_url, date.fromisoformat(str(f.filing_date)[:10]), form, meta
        raise LookupError(f"No 497K or 485BPOS filing found on EDGAR for {ticker}")
    return find


def benchmark_for(ticker, user_agent, store, finder=None):
    blank = dict(ticker=ticker, index_name=None, excerpt="", filing_url="", filing_date=None, form="", fund_name=None,
                 class_name=None, series_id=None, docs_url=None, error=None)
    if not user_agent:
        return {**blank, "error": "EDGAR_USER_AGENT not set"}
    key = f"benchmark:v2:{ticker}"
    cached = store.get_kv(key) if store else None
    if cached and datetime.fromisoformat(cached["_saved_at"]) > datetime.now() - timedelta(days=CACHE_DAYS):
        return {k: v for k, v in cached.items() if k != "_saved_at"}
    try:
        got = (finder or _edgartools_finder(user_agent))(ticker)
        text, url, filed, form = got[:4]
        meta = got[4] if len(got) > 4 and isinstance(got[4], dict) else {}
    except Exception as e:
        return {**blank, "error": f"EDGAR lookup failed: {type(e).__name__}: {e}"}
    hit = extract_index_name(text)
    out = {**blank, "filing_url": url, "filing_date": filed.isoformat(), "form": form, "docs_url": docs_url(text),
           "fund_name": meta.get("name"), "class_name": meta.get("class_name"), "series_id": meta.get("series_id")}
    if hit:
        out.update(index_name=hit[0], excerpt=hit[1][:400])
    else:   # active funds name no index to track; the page says so rather than guessing one
        out["error"] = f"No tracked index named in the {form} filed {filed.isoformat()} (usual for an actively managed fund)"
    if store:
        store.put_kv(key, out)
    return out
