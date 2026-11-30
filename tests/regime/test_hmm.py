from datetime import date, datetime, timedelta
import numpy as np
import pandas as pd
import pytest
from pod_desk.regime import hmm
from pod_desk.schema import Series


def stats(rows):
    return pd.DataFrame(rows, columns=["eq_mean", "usd_mean", "hy_mean", "eq_vol"]).rename_axis("state")


def test_label_rules():
    s = stats([[0.15, -0.04, 0.06, 0.15], [-0.30, 0.08, -0.10, 0.35], [0.02, 0.01, 0.03, 0.10]])
    assert hmm.label_states(s) == {0: "Risk-on, weak dollar", 1: "Risk-off, strong dollar", 2: "Carry / chop"}


def test_fourth_state_mixed():
    s = stats([[0.15, -0.04, 0.06, 0.15], [-0.30, 0.08, -0.10, 0.35], [0.02, 0.01, 0.03, 0.10], [0.05, 0.02, 0.0, 0.20]])
    assert hmm.label_states(s)[3] == "Mixed"


def test_duplicate_labels_disambiguated():
    s = stats([[0.15, -0.04, 0.06, 0.12], [0.25, -0.06, 0.06, 0.25], [-0.3, 0.08, -0.1, 0.35]])
    lab = hmm.label_states(s)
    assert lab[0] == "Risk-on, weak dollar (lower vol)" and lab[1] == "Risk-on, weak dollar (higher vol)"


def ser(id, dates, vals):
    return Series(id, id, "x", "https://x", "", "d", list(zip(dates, vals)), datetime.now())


def test_weekly_inputs_join_and_log_changes():
    d = [date(2026, 1, 5) + timedelta(days=i) for i in range(28) if (date(2026, 1, 5) + timedelta(days=i)).weekday() < 5]
    eem = ser("EEM", d, [100 * 1.01 ** i for i in range(len(d))])
    usd = ser("USD", d[:-1], [120.0] * (len(d) - 1))
    hy = ser("EMHY", d, [40.0] * len(d))
    df = hmm.weekly_inputs(eem, usd, hy)
    assert list(df.columns) == ["eq", "usd", "hy"]
    assert df["eq"].iloc[0] == pytest.approx(5 * np.log(1.01))
    assert (df["usd"] == 0).all() and all(ix.weekday() == 4 for ix in df.index)


def two_regimes(n=400, seed=1):
    rng = np.random.default_rng(seed)
    truth = np.zeros(n, dtype=int)
    for i in range(1, n):
        truth[i] = truth[i - 1] if rng.random() < 0.97 else 1 - truth[i - 1]
    mu = np.array([[0.006, -0.002, 0.003], [-0.012, 0.004, -0.006]])
    sd = np.array([[0.015, 0.004, 0.006], [0.04, 0.01, 0.02]])
    x = mu[truth] + sd[truth] * rng.normal(size=(n, 3))
    idx = pd.date_range("2015-01-02", periods=n, freq="W-FRI")
    return pd.DataFrame(x, columns=["eq", "usd", "hy"], index=idx), truth


def test_fit_recovers_two_regimes():
    df, truth = two_regimes()
    f = hmm.fit(df, states=(2,), seeds=range(3))
    seq = f.sequence
    agree = max((seq == truth).mean(), (seq == 1 - truth).mean())
    assert agree > 0.9
    assert f.n_states == 2 and set(f.labels) == {0, 1}
    assert 0 < f.prob <= 1 and f.asof == df.index[-1].date()


def test_bic_selects_and_reports():
    df, _ = two_regimes()
    f = hmm.fit(df, states=(2, 3), seeds=range(2))
    assert set(f.bic) == {2, 3} and f.n_states == min(f.bic, key=f.bic.get)


def test_short_sample_unavailable():
    df, _ = two_regimes(100)
    f = hmm.fit(df)
    assert f.unavailable == "Needs 3 years of weekly data, has 100 weeks"


def test_expected_duration():
    assert hmm.expected_weeks(0.9) == pytest.approx(10.0)
