"""Sleeve score = Σ (ridge beta × current driver z). Bias word from the percentile of the long-history part
of the score within its own history (see docs/decisions.md)."""
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from ..providers.free import yahoo
from . import betas as B
from .drivers import month_end
from .signal import percentile_bias

MIN_Z_MONTHS = 60
MIN_HISTORY = 36
SPARK_MONTHS = 60


@dataclass
class SleeveRead:
    id: str
    label: str
    proxy: str
    family: str
    score: float | None = None
    percentile: float | None = None
    bias: str | None = None
    contributions: dict = field(default_factory=dict)
    dropped: list = field(default_factory=list)
    excluded_from_percentile: list = field(default_factory=list)
    betas: B.BetaFit | None = None
    spark: list = field(default_factory=list)
    unavailable: str | None = None
    percentile_note: str | None = None
    returns_asof: str | None = None


def percentile_of(current, hist):
    return float((hist <= current).mean() * 100)


def _complete_months(s, today):
    return s[s.index < pd.Timestamp(today.year, today.month, 1)]


def build_sleeve(cfg, store, driver_reads, today: date):
    r = SleeveRead(cfg.id, cfg.label, cfg.proxy, cfg.family)
    px = store.get(yahoo.SOURCE, cfg.proxy)
    if px is None or not px.ok:
        r.unavailable = f"No prices for {cfg.proxy}: {(px.error if px else None) or 'not fetched yet'}"
        return r
    y = _complete_months(month_end(px.points).pct_change().dropna() * 100, today)
    r.returns_asof = y.index[-1].date().isoformat() if len(y) else None
    if len(y) < B.WINDOW:
        r.unavailable = f"Needs {B.WINDOW} months of returns, has {len(y)}"
        return r
    scored = [d for d in driver_reads if d.role == "score"]
    r.dropped = [d.id for d in scored if d.z is None or d.monthly_changes is None]
    use = [d for d in scored if d.id not in r.dropped]
    if not use:
        r.unavailable = "No driver has a current z-score"
        return r
    X = _complete_months(pd.DataFrame({d.id: d.monthly_changes for d in use}), today)
    z_now = {d.id: d.z for d in use}
    fit = B.fit_betas(y, X)
    if fit is None:
        r.unavailable = f"Needs {B.WINDOW} months where returns and driver changes overlap"
        return r
    r.betas, r.dropped = fit, r.dropped + fit.dropped
    r.contributions = {c: b * z_now[c] for c, b in fit.ridge.items()}
    r.score = sum(r.contributions.values())

    zh = {d.id: d.z_history for d in use if d.id in fit.ridge}
    long = [c for c, h in zh.items() if h is not None and h.notna().sum() >= MIN_Z_MONTHS]
    r.excluded_from_percentile = [c for c in fit.ridge if c not in long]
    if not long:
        r.percentile_note = f"No driver has {MIN_Z_MONTHS} months of z history"
        return r
    hist = B.rolling_scores(y, X[long], pd.DataFrame({c: zh[c] for c in long}))
    sub = B.fit_betas(y, X[long])
    r.spark = [(t.date().isoformat(), float(v)) for t, v in hist.tail(SPARK_MONTHS).items()]
    if len(hist) < MIN_HISTORY or sub is None:
        r.percentile_note = f"Needs {MIN_HISTORY} months of score history, has {len(hist)}"
        return r
    comparable = sum(b * z_now[c] for c, b in sub.ridge.items())
    r.percentile = percentile_of(comparable, hist)
    r.bias = percentile_bias(r.percentile)
    return r
