"""Rolling betas of sleeve returns to driver changes. Signs are estimated, never set by hand."""
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.linear_model import RidgeCV

WINDOW = 36
ALPHAS = [0.1, 1.0, 10.0]
LOW_R2 = 0.10
# What the spec expects the data to show; displayed beside the estimate, never imposed.
EXPECTED_SIGNS = {("em_lc", "usd_em"): -1, ("em_hc", "em_oas"): -1, ("em_corp", "em_oas"): -1,
                  ("em_eq", "usd_em"): -1, ("dm_exus", "usd_afe"): -1}


@dataclass
class BetaFit:
    ridge: dict                 # driver -> sleeve monthly return (pp) per 1-sd monthly driver move, joint fit
    univariate: dict            # driver -> (beta, t-stat), one driver at a time, same window
    full_univariate: dict       # driver -> (beta, t-stat, months), all overlapping history
    r2: float
    n: int
    alpha: float
    start: date
    end: date
    dropped: list = field(default_factory=list)

    @property
    def explains_little(self):
        return self.r2 < LOW_R2

    def to_dict(self):
        return dict(ridge=self.ridge, univariate={k: list(v) for k, v in self.univariate.items()},
                    full_univariate={k: list(v) for k, v in self.full_univariate.items()}, r2=self.r2, n=self.n,
                    alpha=self.alpha, start=self.start.isoformat(), end=self.end.isoformat(), dropped=self.dropped,
                    explains_little=self.explains_little)


@dataclass
class SignCheck:
    sleeve: str
    driver: str
    expected: int
    got: float | None
    t: float | None
    ok: bool | None


def _ols(y, x):
    xs = (x - x.mean()) / x.std(ddof=1)
    res = sm.OLS(y.to_numpy(), sm.add_constant(xs.to_numpy())).fit()
    return float(res.params[1]), float(res.tvalues[1])


def _ridge(Xw, yw):
    """Ridge on standardised columns: (coefficients, alpha, R²). Plain numpy in, so rolling fits stay fast."""
    Xs = (Xw - Xw.mean(axis=0)) / Xw.std(axis=0, ddof=1)
    m = RidgeCV(alphas=ALPHAS).fit(Xs, yw)
    return m.coef_, float(m.alpha_), float(m.score(Xs, yw))


def fit_betas(y: pd.Series, X: pd.DataFrame, window=WINDOW):
    data = X.join(y.rename("_y"), how="inner").dropna(subset=["_y"])
    if len(data) < window:
        return None
    w = data.tail(window)
    keep = [c for c in X.columns if w[c].notna().all() and w[c].std(ddof=1) > 0]
    dropped = [c for c in X.columns if c not in keep]
    if not keep:
        return None
    Xw, yw = w[keep], w["_y"]
    coef, alpha, r2 = _ridge(Xw.to_numpy(), yw.to_numpy())
    full = {}
    for c in keep:
        both = data[[c, "_y"]].dropna()
        b, t = _ols(both["_y"], both[c])
        full[c] = (b, t, len(both))
    return BetaFit(ridge={c: float(b) for c, b in zip(keep, coef)},
                   univariate={c: _ols(yw, Xw[c]) for c in keep},
                   full_univariate=full, r2=r2, n=len(w),
                   alpha=alpha, start=w.index[0].date(), end=w.index[-1].date(), dropped=dropped)


def rolling_scores(y, X, Z, window=WINDOW):
    """Score at each month-end t: ridge betas fit on the window ending t, times each driver's z as of t.
    Same ridge as fit_betas (checked in tests); numpy only, because this runs thousands of fits."""
    cols = list(X.columns)
    data = X.join(y.rename("_y"), how="inner").dropna(subset=["_y"])
    Zm = Z.reindex(index=data.index, columns=cols).to_numpy()
    Xm, ym = data[cols].to_numpy(), data["_y"].to_numpy()
    out = {}
    for i in range(window - 1, len(data)):
        zt = Zm[i]
        if np.isnan(zt).any():
            continue
        Xw, yw = Xm[i - window + 1:i + 1], ym[i - window + 1:i + 1]
        if np.isnan(Xw).any() or (Xw.std(axis=0, ddof=1) == 0).any():
            continue
        coef, _, _ = _ridge(Xw, yw)
        out[data.index[i]] = float(coef @ zt)
    return pd.Series(out, dtype=float)


def sign_check(fits):
    rows = []
    for (sleeve, driver), exp in EXPECTED_SIGNS.items():
        f = fits.get(sleeve)
        u = f.univariate.get(driver) if f else None
        rows.append(SignCheck(sleeve, driver, exp, u[0] if u else None, u[1] if u else None,
                              None if u is None else bool(np.sign(u[0]) == exp)))
    return rows
