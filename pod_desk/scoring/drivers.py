"""Turn stored series into driver reads: the current figure, its Macro-Terminal-style z, a sparkline,
monthly changes for the beta fits and a point-in-time z history for percentiles."""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from .. import mt_link
from ..providers.free import yahoo
from ..schema import Figure, Series
from . import signal

STORE_SOURCE = {"FRED": "FRED", "OECD": "OECD", "Yahoo": yahoo.SOURCE}
SHORT_HISTORY_YEARS = 5
SPARK_MONTHS = 60


@dataclass
class DriverRead:
    id: str
    label: str
    role: str
    sign_note: str
    current: Figure
    z: float | None = None
    vote: int | None = None
    short: float | None = None
    long: float | None = None
    short_history: bool = False
    stale: bool = False
    spark: list = field(default_factory=list)
    history: list = field(default_factory=list)
    monthly_changes: pd.Series | None = None
    change_source: str = ""
    z_history: pd.Series | None = None
    flags: list = field(default_factory=list)
    kind: str = "level"
    freq: str = "d"
    z_source: str = "Computed here"


def derive(a: Series, b: Series, op: str) -> Series:
    if op != "minus":
        raise ValueError(f"unknown derive op {op}")
    bm = dict(b.points)
    pts = [(d, v - bm[d]) for d, v in a.points if d in bm]
    return Series(f"{a.id}-{b.id}", f"{a.label} minus {b.label}", a.source, a.url, a.unit, a.freq, pts,
                  min(a.fetched_at, b.fetched_at), note=f"{a.id} minus {b.id}, common dates only")


def month_end(points):
    """Last observation in each calendar month, indexed by month-end timestamp."""
    s = pd.Series([v for _, v in points], index=pd.DatetimeIndex([d for d, _ in points]))
    return s.resample("ME").last().dropna()


def gap_series(dates, vals, freq, kind):
    """Short pace minus long pace at every index i >= long window (same maths as signal.signal, vectorised)."""
    short_n, long_n = signal.WINDOWS[freq]
    v = np.asarray(vals, dtype=float)
    idx = np.arange(long_n, len(v))
    if not len(idx):
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))

    def pace(n):
        if kind == "level":
            c = np.concatenate([[0.0], np.cumsum(v)])
            return (c[idx + 1] - c[idx + 1 - n]) / n
        d = pd.DatetimeIndex(dates)
        if freq in ("d", "w"):
            months = (d[idx] - d[idx - n]).days.to_numpy() / 30.4375
        else:
            months = ((d[idx].year - d[idx - n].year) * 12 + d[idx].month - d[idx - n].month).to_numpy()
        if kind == "pct":
            return ((v[idx] / v[idx - n]) ** (12 / months) - 1) * 100
        return (v[idx] - v[idx - n]) / months

    return pd.Series(pace(short_n) - pace(long_n), index=pd.DatetimeIndex([dates[i] for i in idx]))


def z_history(dates, vals, freq, kind):
    """z at each month-end using only gaps up to that date (ten-year lookback, as signal.signal)."""
    gaps = gap_series(dates, vals, freq, kind)
    out = {}
    for me, g in gaps.resample("ME"):
        if g.empty:
            continue
        t = g.index[-1]
        window = gaps[(gaps.index >= t - pd.Timedelta(days=signal.LOOKBACK_DAYS)) & (gaps.index <= t)]
        if len(window) >= signal.MIN_HISTORY:
            z = signal.robust_z(window.tolist())
            if z is not None:
                out[me] = z
    return pd.Series(out, dtype=float)


def monthly_changes(points, kind):
    m = month_end(points)
    return (m.pct_change() * 100 if kind == "pct" else m.diff()).dropna()


def proxy_level(a: Series, b: Series):
    """A spread-like daily index from two total-return series: minus the cumulative log-return gap of a over
    b, in percentage points. It rises when a (EM high yield) lags b (Treasuries), as when spreads widen."""
    bm = dict(b.points)
    common = [(d, v, bm[d]) for d, v in a.points if d in bm and v > 0 and bm[d] > 0]
    if len(common) < 2:
        return [], []
    d0, a0, b0 = common[0]
    return [d for d, _, _ in common], [float(-100 * (np.log(va / a0) - np.log(vb / b0))) for _, va, vb in common]


def _load(cfg, store):
    src = STORE_SOURCE[cfg.source]
    parts = [store.get(src, sid) for sid in cfg.series]
    for sid, p in zip(cfg.series, parts):
        if p is None:
            return None, "Not fetched yet: run a refresh"
        if not p.ok:
            return p, p.error or f"No observations for {sid}"
    s = parts[0] if not cfg.derive else derive(parts[0], parts[1], cfg.derive)
    if cfg.derive and not s.points:
        return s, f"{cfg.series[0]} and {cfg.series[1]} share no dates"
    return s, None


def build_driver(cfg, store, today: date, mt_path=None, now=None) -> DriverRead:
    gid = f"driver.{cfg.id}"
    base = dict(id=cfg.id, label=cfg.label, role=cfg.role, sign_note=cfg.sign_note, kind=cfg.kind, freq=cfg.freq)
    s, why = _load(cfg, store)
    if why:
        return DriverRead(**base, current=Figure.unavailable_because(why, source=s.source if s else "",
                                                                      url=s.url if s else "", glossary_id=gid))
    dates, vals = [d for d, _ in s.points], [v for _, v in s.points]
    stale = signal.is_stale(s.asof, cfg.freq, today)
    cur = Figure(vals[-1], s.unit, s.source, s.url, s.asof, proxy_for=cfg.proxy_for, stale=stale, glossary_id=gid)
    sig = signal.signal(dates, vals, cfg.freq, cfg.kind)
    m = month_end(s.points)
    r = DriverRead(**base, current=cur, stale=stale,
                   short_history=dates[0] > today - timedelta(days=365 * SHORT_HISTORY_YEARS),
                   spark=[(d.date().isoformat() if d != m.index[-1] else s.asof.isoformat(), float(v))
                          for d, v in m.tail(SPARK_MONTHS).items()],
                   history=[(d.date().isoformat(), float(v)) for d, v in m.items()],
                   z_history=z_history(dates, vals, cfg.freq, cfg.kind))
    if s.note:
        r.flags.append(s.note)
    if sig:
        r.z, r.short, r.long, r.vote = sig["z"], sig["short"], sig["long"], signal.vote(sig["z"])
    else:
        r.flags.append("Not enough history to score (needs 24 readings of the pace gap)")
    mt = mt_link.mt_z(mt_path, cfg.mt_id, now=now) if cfg.mt_id else None
    if mt:
        msg = mt_link.reconcile(r.z, mt["z"])
        if msg:
            r.flags.append(msg)
        r.z, r.vote = mt["z"], signal.vote(mt["z"])
        r.z_source = f"Macro Terminal cache ({cfg.mt_id}, data to {mt['date']}, fetched {mt['fetched_at'][:16]})"
    if cfg.history_proxy:
        a, b = (store.get(yahoo.SOURCE, t) for t in cfg.history_proxy)
        if a and b and a.ok and b.ok:
            if r.short_history and r.z_source == "Computed here":
                # The series itself is too short for a ten-year scale, so its z would be measured against a calm
                # couple of years. Score the same idea on the long stand-in instead, and keep the short one as a note.
                pd_, pv = proxy_level(a, b)
                psig = signal.signal(pd_, pv, "d", "level") if pd_ else None
                if psig:
                    if r.z is not None:
                        r.flags.append(f"z on its own {(today - dates[0]).days / 365.25:.1f} years of history: {r.z:+.2f}")
                    r.z, r.vote = psig["z"], signal.vote(psig["z"])
                    r.z_history = z_history(pd_, pv, "d", "level")
                    r.z_source = (f"{a.id} minus {b.id} stand-in, scaled over up to ten years "
                                  f"(its own series starts {dates[0].isoformat()})")
            ra, rb = monthly_changes(a.points, "pct"), monthly_changes(b.points, "pct")
            r.monthly_changes = -(ra - rb).dropna()
            r.change_source = (f"{a.id} minus {b.id} monthly total return, negated: proxy for the change in "
                               f"{cfg.label.lower()} (FRED keeps about three years of ICE BofA data)")
        else:
            r.flags.append(f"History proxy {'/'.join(cfg.history_proxy)} unavailable; betas use {s.id} alone")
    if r.monthly_changes is None:
        r.monthly_changes = monthly_changes(s.points, cfg.kind)
        r.change_source = f"{s.id} month-end {'% change' if cfg.kind == 'pct' else 'change'}"
    return r
