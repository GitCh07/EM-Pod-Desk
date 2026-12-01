"""Two things a fund files with the SEC that matter for judging it:
- the fee table in its summary prospectus (497K): total annual operating expenses, gross and after waivers,
  matched to this ticker's share class;
- its latest public portfolio report (Form N-PORT): net assets, holdings, country, currency and asset mix.
Both are read from the filings themselves. When a number can't be matched with confidence it is left out
and the reason is given, never estimated."""
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date

PCT = re.compile(r"(\d{1,2}\.\d{1,3})\s*%")
TOTAL = re.compile(r"Total\s+Annual\s+(?:Fund\s+|Portfolio\s+)?Operating\s+Expenses", re.I)
NET = re.compile(r"(?:after|net\s+of)\s+(?:fee\s+)?(?:waivers?|expense\s+reimburse|reimburse)|Net\s+(?:Annual\s+)?(?:Fund\s+)?(?:Operating\s+)?Expenses", re.I)
# column labels a fee table uses for share classes, in the order they appear
CLASS_LABEL = re.compile(r"\b(Class\s+[A-Z0-9]{1,3}\b|Institutional(?:\s+Plus)?|Investor|Admiral|Retail|Advisor|Service|Open|"
                         r"Premier|Select|Investor\s+A|R6|Y)\b")


def _row_values(text, start):
    """The percentages in one fee-table row, starting just after its label. Stops at the next label, so a
    table flattened to one value per line still reads correctly."""
    vals, i = [], start
    tail = text[start:start + 400]
    for tok in re.finditer(r"(\d{1,2}\.\d{1,3})\s*%|None|—|-{1,2}|N/?A|([A-Za-z]{3,})", tail):
        if tok.group(2):
            if vals:
                break
            continue        # words between the label and the first figure (a footnote phrase)
        vals.append(float(tok.group(1)) if tok.group(1) else None)
        if len(vals) >= 8:
            break
    return [v for v in vals]


def _norm_class(name):
    n = re.sub(r"\bshares?\b", "", (name or ""), flags=re.I).strip()
    n = re.sub(r"\s+", " ", n)
    m = re.match(r"(?i)class\s+([a-z0-9]{1,3})$", n)
    return f"Class {m.group(1).upper()}" if m else n.title()


def parse_fees(text, class_name=None):
    """{'gross': %, 'net': % or None, 'note': ...} or {'error': why}. Matches the share-class column by the
    class labels heading the table; a single-column table (most ETFs) needs no match."""
    t = re.sub(r"[ \t ]+", " ", text or "")
    tot = [m for m in TOTAL.finditer(t)]
    if not tot:
        return dict(error="No fee table found in this filing")
    first = tot[0]
    gross = _row_values(t, first.end())
    net_row = None
    for m in NET.finditer(t, first.end(), first.end() + 1500):
        net_row = _row_values(t, m.end())
        if net_row:
            break
    if not gross or all(v is None for v in gross):
        return dict(error="Fee table found but its total row has no figures")
    if len(gross) == 1:
        return dict(gross=gross[0], net=(net_row[0] if net_row else None), note="")
    # several share classes: the column headings are the nearest line above the total row that names exactly
    # as many classes as the row has figures; if lines were flattened, the first labels in order after the heading
    labels = []
    head_start = max(0, t.rfind("Annual", 0, first.start() - 10) - 1500)
    for line in reversed(t[head_start:first.start()].splitlines()):
        found = []
        for m in CLASS_LABEL.finditer(line):
            lab = _norm_class(m.group(1))
            if lab not in found:
                found.append(lab)
        if len(found) == len(gross):
            labels = found
            break
    if not labels:
        for m in CLASS_LABEL.finditer(t, head_start, first.start()):
            if re.match(r"\s*(?:\(12b-1\)|Fees?\b)", t[m.end():m.end() + 10]):
                continue   # "Distribution and Service (12b-1) Fees" is a row, not a column
            lab = _norm_class(m.group(1))
            if lab not in labels:
                labels.append(lab)
    want = _norm_class(class_name)
    if class_name and len(labels) == len(gross) and want in labels:
        i = labels.index(want)
        net = net_row[i] if net_row and len(net_row) == len(gross) else None
        return dict(gross=gross[i], net=net, note=f"{want} column of {len(gross)}")
    vals = [v for v in gross if v is not None]
    return dict(error=f"Fee table has {len(gross)} share-class columns ({min(vals):.2f}% to {max(vals):.2f}%) and "
                      f"this class's column couldn't be matched with confidence")


COUNTRY = {
    "CN": "China", "HK": "Hong Kong", "TW": "Taiwan", "IN": "India", "KR": "South Korea", "BR": "Brazil", "ZA": "South Africa",
    "MX": "Mexico", "SA": "Saudi Arabia", "AE": "UAE", "ID": "Indonesia", "TH": "Thailand", "MY": "Malaysia", "PH": "Philippines",
    "CL": "Chile", "PE": "Peru", "CO": "Colombia", "TR": "Turkey", "PL": "Poland", "HU": "Hungary", "CZ": "Czechia", "GR": "Greece",
    "QA": "Qatar", "KW": "Kuwait", "EG": "Egypt", "AR": "Argentina", "VN": "Vietnam", "NG": "Nigeria", "RO": "Romania",
    "US": "United States", "GB": "United Kingdom", "JP": "Japan", "DE": "Germany", "FR": "France", "CH": "Switzerland",
    "NL": "Netherlands", "IT": "Italy", "ES": "Spain", "SE": "Sweden", "DK": "Denmark", "NO": "Norway", "FI": "Finland",
    "BE": "Belgium", "IE": "Ireland", "AU": "Australia", "NZ": "New Zealand", "SG": "Singapore", "CA": "Canada", "IL": "Israel",
    "AT": "Austria", "PT": "Portugal", "LU": "Luxembourg", "KY": "Cayman Islands", "BM": "Bermuda", "DO": "Dominican Republic",
    "EC": "Ecuador", "PA": "Panama", "UY": "Uruguay", "OM": "Oman", "BH": "Bahrain", "KZ": "Kazakhstan", "UA": "Ukraine",
    "CI": "Ivory Coast", "KE": "Kenya", "AO": "Angola", "PK": "Pakistan", "LK": "Sri Lanka", "SN": "Senegal", "GT": "Guatemala",
    "CR": "Costa Rica", "SV": "El Salvador", "JM": "Jamaica", "MA": "Morocco", "RS": "Serbia",
}
ASSET = {"EC": "Equity", "EP": "Preferred equity", "DBT": "Debt", "STIV": "Cash vehicles", "ABS-O": "Asset-backed",
         "DE": "Derivatives", "DCO": "Derivatives", "DFE": "Derivatives", "DIR": "Derivatives", "DCR": "Derivatives"}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _find(el, name):
    for c in el.iter():
        if _local(c.tag) == name:
            return c
    return None


def _txt(el, name):
    c = _find(el, name)
    return c.text.strip() if c is not None and c.text else None


def parse_nport(xml_text):
    """Summary of one N-PORT filing. Weights are the filing's own pctVal (percent of net assets)."""
    root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    rep = _txt(root, "repPdDate") or _txt(root, "repPdEnd")
    net = _txt(root, "netAssets")
    rows = []
    for inv in root.iter():
        if _local(inv.tag) != "invstOrSec":
            continue
        pct = _txt(inv, "pctVal")
        try:
            pct = float(pct)
        except (TypeError, ValueError):
            continue
        cur = _txt(inv, "curCd")
        if cur is None:
            cc = _find(inv, "currencyConditional")
            cur = cc.get("curCd") if cc is not None else None
        rows.append(dict(name=_txt(inv, "name") or _txt(inv, "title") or "", pct=pct, country=_txt(inv, "invCountry") or "",
                         cur=cur or "", asset=_txt(inv, "assetCat") or "", issuer=_txt(inv, "issuerCat") or ""))
    if not rows:
        return dict(error="The N-PORT filing lists no holdings with weights")
    by_country, by_cur, by_asset = defaultdict(float), defaultdict(float), defaultdict(float)
    for r in rows:
        by_country[r["country"] or "??"] += r["pct"]
        by_cur["USD" if r["cur"] == "USD" else "Other"] += r["pct"]
        by_asset[ASSET.get(r["asset"], "Other")] += r["pct"]
    top = sorted(rows, key=lambda r: -r["pct"])[:10]
    countries = sorted(by_country.items(), key=lambda kv: -kv[1])
    return dict(
        report_date=rep, net_assets=float(net) if net else None, n_holdings=len(rows),
        top10_pct=sum(r["pct"] for r in top), top10=[dict(name=r["name"], pct=r["pct"]) for r in top],
        countries=[dict(code=c, name=COUNTRY.get(c, c if c != "??" else "Not given"), pct=p) for c, p in countries[:8]],
        other_countries_pct=sum(p for _, p in countries[8:]),
        focus={c: by_country.get(c, 0.0) for c in ("CN", "HK", "TW", "IN", "KR")},
        usd_pct=by_cur.get("USD", 0.0), assets=dict(sorted(by_asset.items(), key=lambda kv: -kv[1])),
    )


def nport_finder(user_agent):
    from .edgar import _edgartools_finder   # sets identity and rate limit
    _edgartools_finder(user_agent)
    import edgar

    def find(ticker):
        fund = edgar.funds.Fund(ticker)
        filings = fund.get_filings(series_only=True, form="NPORT-P")
        if filings is None or len(filings) == 0:
            raise LookupError(f"No N-PORT filing found on EDGAR for {ticker} (ETFs and mutual funds file them; some trusts don't)")
        f = filings.latest()
        return f.xml(), f.homepage_url, date.fromisoformat(str(f.filing_date)[:10])
    return find


def holdings_for(ticker, user_agent, store, finder=None, cache_days=7):
    from datetime import datetime, timedelta
    key = f"nport:v1:{ticker}"
    if not user_agent:
        return dict(error="EDGAR_USER_AGENT not set")
    got = store.get_kv(key) if store else None
    if got and datetime.fromisoformat(got["_saved_at"]) > datetime.now() - timedelta(days=cache_days):
        return {k: v for k, v in got.items() if k != "_saved_at"}
    try:
        xml, url, filed = (finder or nport_finder(user_agent))(ticker)
        if not xml:
            return dict(error="The N-PORT filing has no readable XML")
        out = parse_nport(xml)
    except Exception as e:
        return dict(error=f"N-PORT lookup failed: {type(e).__name__}: {e}")
    out.update(filing_url=url, filing_date=filed.isoformat())
    if store and "error" not in out:
        store.put_kv(key, out)
    return out
