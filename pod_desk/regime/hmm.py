"""Hidden Markov regimes on weekly EM equity, EM dollar and EM high-yield moves. States are named from
their own statistics after fitting, never assumed in advance."""
import logging
import warnings
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

MIN_WEEKS = 156
COLS = ["eq", "usd", "hy"]


@dataclass
class RegimeFit:
    n_states: int = 0
    bic: dict = field(default_factory=dict)
    labels: dict = field(default_factory=dict)
    stats: pd.DataFrame | None = None
    current: int | None = None
    prob: float | None = None
    since: date | None = None
    expected_weeks: float | None = None
    asof: date | None = None
    sequence: np.ndarray | None = None
    probs: np.ndarray | None = None
    index: pd.DatetimeIndex | None = None
    unavailable: str | None = None

    @property
    def label(self):
        return self.labels.get(self.current) if self.current is not None else None


def _weekly(s):
    p = pd.Series([v for _, v in s.points], index=pd.DatetimeIndex([d for d, _ in s.points]))
    return np.log(p.resample("W-FRI").last()).diff()


def weekly_inputs(eem, usd_em, emhy):
    return pd.concat([_weekly(eem), _weekly(usd_em), _weekly(emhy)], axis=1, keys=COLS).dropna()


def expected_weeks(p_stay):
    return 1 / (1 - p_stay)


def label_states(stats):
    labels, rest = {}, []
    for s, r in stats.iterrows():
        if r.eq_mean > 0 and r.usd_mean < 0:
            labels[s] = "Risk-on, weak dollar"
        elif r.eq_mean < 0 and r.usd_mean > 0:
            labels[s] = "Risk-off, strong dollar"
        else:
            rest.append(s)
    if rest:
        calm = min(rest, key=lambda s: stats.loc[s, "eq_vol"])
        for s in rest:
            labels[s] = "Carry / chop" if s == calm else "Mixed"
    for name in set(labels.values()):
        same = sorted([s for s in labels if labels[s] == name], key=lambda s: stats.loc[s, "eq_vol"])
        if len(same) > 1:
            for i, s in enumerate(same):
                tag = "lower vol" if i == 0 else "higher vol" if i == len(same) - 1 else "mid vol"
                labels[s] = f"{name} ({tag})"
    return labels


def _n_params(n, d):
    return n * (n - 1) + (n - 1) + n * d + n * d * (d + 1) // 2


def fit(df, states=(3, 4), seeds=range(10)):
    if len(df) < MIN_WEEKS:
        return RegimeFit(unavailable=f"Needs 3 years of weekly data, has {len(df)} weeks")
    from hmmlearn.hmm import GaussianHMM
    logging.getLogger("hmmlearn").setLevel(logging.ERROR)
    X = ((df - df.mean()) / df.std(ddof=1)).to_numpy()
    best, bic = {}, {}
    for n in states:
        for seed in seeds:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                m = GaussianHMM(n_components=n, covariance_type="full", n_iter=500, random_state=seed).fit(X)
                ll = m.score(X)
            if np.isfinite(ll) and (n not in best or ll > best[n][1]):
                best[n] = (m, ll)
        if n in best:
            bic[n] = -2 * best[n][1] + _n_params(n, X.shape[1]) * np.log(len(X))
    if not bic:
        return RegimeFit(unavailable="HMM did not converge for any state count")
    n = min(bic, key=bic.get)
    m = best[n][0]
    seq = m.predict(X)
    post = m.predict_proba(X)
    raw = df.assign(state=seq)
    st = pd.DataFrame({"eq_mean": raw.groupby("state").eq.mean() * 52, "usd_mean": raw.groupby("state").usd.mean() * 52,
                       "hy_mean": raw.groupby("state").hy.mean() * 52, "eq_vol": raw.groupby("state").eq.std() * np.sqrt(52),
                       "share": raw.groupby("state").size() / len(raw)}).reindex(range(n))
    cur = int(seq[-1])   # Viterbi state, so "since" and the label agree; prob is its posterior
    run = len(seq) - 1
    while run > 0 and seq[run - 1] == seq[-1]:
        run -= 1
    return RegimeFit(n_states=n, bic={k: float(v) for k, v in bic.items()}, labels=label_states(st.dropna()), stats=st,
                     current=cur, prob=float(post[-1, cur]), since=df.index[run].date(),
                     expected_weeks=float(expected_weeks(m.transmat_[cur, cur])), asof=df.index[-1].date(),
                     sequence=seq, probs=post, index=df.index)
