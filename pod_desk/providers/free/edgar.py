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
        """Candidate filings, newest first: up to four 497Ks, then up to two 485BPOS. A recent 497K is often a
        short supplement that names no index, so the caller reads on until one does."""
        fund = edgar.funds.Fund(ticker)
        series, cls = getattr(fund, "series", None), getattr(fund, "share_class", None)
        meta = dict(name=getattr(series, "name", None), class_name=getattr(cls, "name", None),
                    series_id=getattr(series, "series_id", None))
        found = False
        for form, n in (("497K", 4), ("485BPOS", 2)):
            filings = fund.get_filings(series_only=True, form=form)
            if filings is None or len(filings) == 0:
                continue
            top = filings.latest(n)
            for f in ([top] if not hasattr(top, "data") else [top[i] for i in range(len(top))]):
                found = True
                yield f.text(), f.homepage_url, date.fromisoformat(str(f.filing_date)[:10]), form, meta
        if not found:
            raise LookupError(f"No 497K or 485BPOS filing found on EDGAR for {ticker}")
    return find


def benchmark_for(ticker, user_agent, store, finder=None):
    blank = dict(ticker=ticker, index_name=None, excerpt="", filing_url="", filing_date=None, form="", fund_name=None,
                 class_name=None, series_id=None, docs_url=None, error=None)
    if not user_agent:
        return {**blank, "error": "EDGAR_USER_AGENT not set"}
    key = f"benchmark:v4:{ticker}"
    cached = store.get_kv(key) if store else None
    if cached and datetime.fromisoformat(cached["_saved_at"]) > datetime.now() - timedelta(days=CACHE_DAYS):
        return {k: v for k, v in cached.items() if k != "_saved_at"}
    from .sec_funds import parse_fees
    checked, first, hit, broke, fees, found, first_fee_error = 0, None, None, None, None, None, None
    try:
        got = (finder or _edgartools_finder(user_agent))(ticker)
        for cand in ([got] if isinstance(got, tuple) else got):
            text, url, filed, form = cand[:4]
            meta = cand[4] if len(cand) > 4 and isinstance(cand[4], dict) else {}
            checked += 1
            first = first or (text, url, filed, form, meta)
            if not hit:
                hit = extract_index_name(text)
                if hit:
                    found = (text, url, filed, form, meta)
            if fees is None and form == "497K":   # the summary prospectus holds one fund's fee table
                f = parse_fees(text, meta.get("class_name"))
                if "error" not in f:
                    fees = dict(f, filing_url=url, filing_date=filed.isoformat(), form=form,
                                source="SEC EDGAR summary prospectus fee table", url=url, asof=filed.isoformat())
                elif first_fee_error is None:
                    first_fee_error = f["error"]
            if hit and fees:
                break
    except Exception as e:
        if first is None:
            return {**blank, "error": f"EDGAR lookup failed: {type(e).__name__}: {e}"}
        broke = f"{type(e).__name__}: {e}"
    text, url, filed, form, meta = found if hit else first
    out = {**blank, "filing_url": url, "filing_date": filed.isoformat(), "form": form,
           "docs_url": docs_url(text) or docs_url(first[0]),
           "fund_name": meta.get("name"), "class_name": meta.get("class_name"), "series_id": meta.get("series_id")}
    out["fees"] = fees or dict(error=first_fee_error or "No fee table found in its recent summary prospectuses")
    if hit:
        out.update(index_name=hit[0], excerpt=hit[1][:400])
    else:   # active funds name no index to track; the page says so rather than guessing one
        word = "filing" if checked == 1 else f"{checked} latest filings"
        out["error"] = (f"No tracked index named in the {form} filed {filed.isoformat()} (usual for an actively managed fund)"
                        if checked == 1 else f"No tracked index named in its {word} (usual for an actively managed fund)")
    if broke and not hit:   # EDGAR dropped out before every filing was read: say so, and try again next refresh
        out["error"] = f"EDGAR lookup stopped after {checked} filing{'s' if checked > 1 else ''} ({broke})"
        return out
    if store:
        store.put_kv(key, out)
    return out
