"""Fund watchlist: mutual funds and ETFs you add by ticker. For each one, from Yahoo Finance prices and the
fund's own SEC prospectus: last price or NAV, trailing returns, volatility, worst drawdown, the sleeve it moves
most like, and how it did in each EM regime. Nothing is estimated: a figure without enough data says why."""
import logging
import math
import re
import threading
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .providers.free import yahoo
from .schema import Figure

log = logging.getLogger("pod_desk")
TICKER = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
KEY = "watchlist"
VERSION = 2               # bump when a card gains fields; older saved cards are rebuilt at start
MIN_WEEKS_CORR = 100      # about two years of common weekly returns before naming a closest sleeve
MIN_WEEKS_STATE = 26      # half a year in a regime state before showing the fund's record there
YH = "https://finance.yahoo.com/quote/{}"


def clean_ticker(t):
    t = (t or "").strip().upper()
    if not TICKER.fullmatch(t):
        raise ValueError("Use the ticker as Yahoo Finance shows it: letters, digits, dots or dashes, up to 10 characters.")
    return t


def tickers(store):
    got = store.get_kv(KEY)
    return list(got["tickers"]) if got else []


def _at_or_before(points, d):
    lo = None
    for p in points:
        if p[0] > d:
            break
        lo = p
    return lo


def _weekly(points):
    s = pd.Series([v for _, v in points], index=pd.DatetimeIndex([d for d, _ in points]))
    return np.log(s.resample("W-FRI").last()).diff().dropna()


def _ret(adj, back_days=None, since=None, annualise=False, gid=None):
    src, url = f"{yahoo.SOURCE} (adjusted close)", YH.format(adj.id)
    last = adj.points[-1]
    start = since if since else last[0] - timedelta(days=back_days)
    base = _at_or_before(adj.points, start)
    if base is None or adj.points[0][0] > start + timedelta(days=7):
        return Figure.unavailable_because("Not enough price history", glossary_id=gid).to_dict()
    r = last[1] / base[1] - 1
    if annualise:
        yrs = (last[0] - base[0]).days / 365.25
        r = (1 + r) ** (1 / yrs) - 1
    return Figure(r * 100, "%", src, url, last[0], glossary_id=gid).to_dict()


def analyse(cfg, provider, store, ticker, today=None):
    """One fund's card. Fetches its prices (adjusted and unadjusted) and its prospectus benchmark."""
    from .precompute import benchmarks
    today = today or date.today()
    url = YH.format(ticker)
    adj = provider.prices(ticker, cfg.history_start, adjusted=True)
    raw = provider.prices(ticker, cfg.history_start, adjusted=False)
    store.put(adj), store.put(raw)
    bm = benchmarks(provider, store, [ticker])[ticker]
    out = dict(v=VERSION, ticker=ticker, name=bm.get("fund_name"), class_name=bm.get("class_name"), url=url, benchmark=bm,
               docs_url=bm.get("docs_url"), status="ready", unavailable=None,
               sec_url=(f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={bm['series_id']}&type=497&dateb=&owner=include&count=40"
                        if bm.get("series_id") else None))
    if not adj.ok:
        out["unavailable"] = f"No prices from Yahoo Finance for {ticker}: {adj.error}"
        return out
    last = adj.points[-1]
    out["first_date"] = adj.points[0][0].isoformat()
    out["price"] = _price(raw, adj, url)
    out["returns"] = {
        "m1": _ret(adj, 30, gid="watch.returns"), "m3": _ret(adj, 91, gid="watch.returns"),
        "ytd": _ret(adj, since=date(last[0].year - 1, 12, 31), gid="watch.returns"),
        "y1": _ret(adj, 365, gid="watch.returns"),
        "y3": _ret(adj, 3 * 365, annualise=True, gid="watch.annualised"),
        "y5": _ret(adj, 5 * 365, annualise=True, gid="watch.annualised"),
    }
    src = f"{yahoo.SOURCE} (adjusted close)"
    wk = _weekly(adj.points)
    w3 = wk[wk.index >= pd.Timestamp(last[0] - timedelta(days=3 * 365))]
    out["vol"] = (Figure(float(w3.std() * math.sqrt(52) * 100), "%", src, url, last[0], glossary_id="watch.vol").to_dict()
                  if len(w3) >= 104 else Figure.unavailable_because("Needs about three years of prices", glossary_id="watch.vol").to_dict())
    p5 = pd.Series([v for d, v in adj.points if d >= last[0] - timedelta(days=5 * 365)])
    out["max_dd"] = (Figure(float((p5 / p5.cummax() - 1).min() * 100), "%", src, url, last[0], glossary_id="watch.max_dd").to_dict()
                     if adj.points[0][0] <= last[0] - timedelta(days=5 * 365 - 7)
                     else Figure.unavailable_because("Needs five years of prices", glossary_id="watch.max_dd").to_dict())
    out["closest"] = _closest(cfg, store, w3)
    out["regimes"] = _regimes(store, wk)
    return out


def _price(raw, adj, url):
    """Last close, shown only when it agrees with the adjusted series' last value for the same day (Yahoo's
    adjusted close equals the close on the latest day, since adjustments only reach back in time)."""
    gid = "watch.price"
    if not raw.ok:
        return Figure.unavailable_because(f"No close: {raw.error}", glossary_id=gid).to_dict()
    (d0, c), (d1, a) = raw.points[-1], adj.points[-1]
    if d0 != d1 or abs(c / a - 1) > 0.001:
        return Figure.unavailable_because(f"Yahoo's close ({c:.2f} on {d0}) and adjusted close ({a:.2f} on {d1}) disagree; "
                                          "check the fund's Yahoo page", glossary_id=gid).to_dict()
    return Figure(c, "$", yahoo.SOURCE, url, d0, glossary_id=gid).to_dict()


def _closest(cfg, store, w3):
    best = []
    for s in cfg.sleeves:
        sp = store.get(yahoo.SOURCE, s.proxy)
        if not (sp and sp.ok):
            continue
        both = pd.concat([w3, _weekly(sp.points)], axis=1, join="inner").dropna()
        if len(both) >= MIN_WEEKS_CORR:
            best.append((float(both.corr().iloc[0, 1]), s, len(both)))
    if not best:
        return dict(unavailable=f"Needs {MIN_WEEKS_CORR} weeks of prices shared with the sleeve ETFs")
    best.sort(key=lambda b: -b[0])
    return [dict(sleeve=s.label, proxy=s.proxy, corr=c, weeks=n) for c, s, n in best[:3]]


def _regimes(store, wk):
    got = store.get_kv("regime:path")
    if not got:
        return dict(unavailable="The regime model has not run yet")
    path = pd.Series({pd.Timestamp(d): st for d, st in got["path"]})
    both = pd.concat([wk.rename("r"), path.rename("state")], axis=1, join="inner").dropna()
    rows = []
    for sid, label in got["labels"].items():
        if not label:
            continue
        r = both.loc[both["state"] == int(sid), "r"]
        rows.append(dict(state=label, weeks=int(len(r)),
                         ret=float(r.mean() * 52 * 100) if len(r) >= MIN_WEEKS_STATE else None,
                         vol=float(r.std() * math.sqrt(52) * 100) if len(r) >= MIN_WEEKS_STATE else None))
    if not both.size:
        return dict(unavailable="No weeks shared with the regime history")
    return dict(rows=rows, start=both.index[0].date().isoformat(), end=both.index[-1].date().isoformat(), min_weeks=MIN_WEEKS_STATE)


class Watchlist:
    """Tickers live in the desk's database, so the list survives restarts and any browser sees the same one.
    Adding one analyses it in the background; every refresh re-analyses them all."""

    def __init__(self, cfg, provider, store):
        self.cfg, self.provider, self.store = cfg, provider, store
        self.lock = threading.Lock()

    def items(self):
        out = []
        for t in tickers(self.store):
            got = self.store.get_kv(f"{KEY}:{t}")
            if got:
                got = {k: v for k, v in got.items() if k != "_saved_at"} | {"saved_at": got["_saved_at"]}
            out.append(got or dict(ticker=t, status="pending"))
        return out

    def add(self, ticker):
        t = clean_ticker(ticker)
        with self.lock:
            ts = tickers(self.store)
            if t in ts:
                return "already on the list"
            self.store.put_kv(KEY, dict(tickers=ts + [t]))
            self.store.put_kv(f"{KEY}:{t}", dict(ticker=t, status="pending"))
        threading.Thread(target=self._run, args=(t,), daemon=True).start()
        return "added"

    def remove(self, ticker):
        t = clean_ticker(ticker)
        with self.lock:
            self.store.put_kv(KEY, dict(tickers=[x for x in tickers(self.store) if x != t]))
        return "removed"

    def _run(self, t):
        try:
            card = analyse(self.cfg, self.provider, self.store, t)
        except Exception as e:   # a bad ticker or a data hiccup marks this card, never the desk
            log.exception("watchlist %s", t)
            card = dict(ticker=t, status="ready", unavailable=f"Could not analyse {t}: {type(e).__name__}: {e}")
        if t in tickers(self.store):
            self.store.put_kv(f"{KEY}:{t}", card)

    def upgrade(self):
        """Rebuild cards saved by an older version, in the background, so new fields show without a refresh."""
        old = [t for t in tickers(self.store) if (self.store.get_kv(f"{KEY}:{t}") or {}).get("v") != VERSION]
        if old:
            threading.Thread(target=lambda: [self._run(t) for t in old], daemon=True).start()

    def refresh_all(self):
        for t in tickers(self.store):
            self._run(t)
