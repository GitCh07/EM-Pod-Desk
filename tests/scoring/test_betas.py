from datetime import date
import numpy as np
import pandas as pd
import pytest
from pod_desk.scoring import betas


def idx(n, end="2026-10-31"):
    return pd.date_range(end=end, periods=n, freq="ME")


def synthetic(n=36, seed=0):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame({"x1": rng.normal(0, 1, n), "x2": rng.normal(0, 2, n)}, index=idx(n))
    y = 2 * X["x1"] / X["x1"].std() - 1 * X["x2"] / X["x2"].std() + rng.normal(0, 0.05, n)
    return y, X


def test_fit_recovers_known_betas():
    y, X = synthetic()
    f = betas.fit_betas(y, X)
    assert f.univariate["x1"][0] == pytest.approx(2, abs=0.6)   # univariate absorbs some of x2 by chance correlation
    assert f.univariate["x2"][0] == pytest.approx(-1, abs=0.6)
    assert f.ridge["x1"] > 0 and f.ridge["x2"] < 0
    assert f.ridge["x1"] == pytest.approx(2, abs=0.25) and f.ridge["x2"] == pytest.approx(-1, abs=0.25)
    assert f.n == 36 and f.r2 > 0.9 and f.alpha in (0.1, 1.0, 10.0)
    assert f.end == date(2026, 10, 31)


def test_fit_none_under_36():
    y, X = synthetic(30)
    assert betas.fit_betas(y, X) is None


def test_uses_last_36_only():
    y, X = synthetic(60)
    f = betas.fit_betas(y, X)
    assert f.n == 36 and f.start == date(2023, 11, 30)


def test_dropped_driver_listed():
    y, X = synthetic(40)
    X["x3"] = np.nan
    X.loc[X.index[:5], "x3"] = 1.0
    f = betas.fit_betas(y, X)
    assert f.dropped == ["x3"] and "x3" not in f.ridge


def test_full_history_univariate_present():
    y, X = synthetic(80)
    f = betas.fit_betas(y, X)
    assert set(f.full_univariate) == {"x1", "x2"} and f.full_univariate["x1"][2] == 80


def test_low_r2_flag():
    rng = np.random.default_rng(5)
    X = pd.DataFrame({"x1": rng.normal(size=36)}, index=idx(36))
    y = pd.Series(rng.normal(size=36), index=idx(36))
    assert betas.fit_betas(y, X).explains_little is True


def test_sign_check_flags_wrong_sign():
    y, X = synthetic()
    fits = {"em_lc": betas.fit_betas(y, X.rename(columns={"x1": "usd_em"}))}
    out = betas.sign_check(fits)
    row = next(r for r in out if r.sleeve == "em_lc" and r.driver == "usd_em")
    assert row.expected == -1 and row.got > 0 and row.ok is False


def test_rolling_scores_shape():
    y, X = synthetic(60)
    Z = pd.DataFrame({"x1": 1.0, "x2": 0.0}, index=X.index)
    s = betas.rolling_scores(y, X, Z)
    assert len(s) == 25 and s.index[0] == X.index[35]
    f = betas.fit_betas(y, X)
    assert s.iloc[-1] == pytest.approx(f.ridge["x1"] * 1.0)
