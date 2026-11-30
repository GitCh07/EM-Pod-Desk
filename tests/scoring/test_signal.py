from datetime import date, timedelta
import pytest
from pod_desk.scoring import signal


def months(n, start=date(2015, 1, 1)):
    out, y, m = [], start.year, start.month
    for _ in range(n):
        out.append(date(y, m, 1))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def test_pace_level():
    d = months(4)
    assert signal.pace(d, [1, 2, 3, 4], 3, 2, "level") == 3.5


def test_pace_pct_annualises():
    d = months(13)
    vals = [100.0] * 12 + [110.0]
    assert signal.pace(d, vals, 12, 12, "pct") == pytest.approx(10.0, abs=1e-9)


def test_pace_diff_per_month_uses_real_months():
    d = [date(2020, 1, 1), date(2020, 4, 1)]   # a skipped release: 3 months apart, 1 observation apart
    assert signal.pace(d, [10.0, 16.0], 1, 1, "diff") == pytest.approx(2.0)


def test_robust_z_known():
    gaps = [-1.0] * 10 + [0.0] * 11 + [1.0] * 11   # median 0, MAD 1, last gap 1
    assert signal.robust_z(gaps) == pytest.approx(1 / 1.4826)


def test_robust_z_none_when_flat():
    assert signal.robust_z([0.0] * 30) is None


def test_signal_none_short_history():
    d = months(20)
    assert signal.signal(d, list(range(20)), "m", "level") is None


def test_signal_level_monthly_matches_hand_calc():
    # monthly level series, windows (3, 12): gap_i = mean(last 3) - mean(last 12)
    d = months(60)
    vals = [float(i % 7) for i in range(60)]
    out = signal.signal(d, vals, "m", "level")
    gaps = [sum(vals[i - 2:i + 1]) / 3 - sum(vals[i - 11:i + 1]) / 12 for i in range(12, 60)]
    assert out["z"] == pytest.approx(signal.robust_z(gaps))
    assert out["short"] == pytest.approx(sum(vals[-3:]) / 3)


def test_vote():
    assert [signal.vote(z) for z in (0.6, 0.4, -0.51, None)] == [1, 0, -1, None]


def test_percentile_bias_bands():
    assert [signal.percentile_bias(p) for p in (85, 80, 60, 50, 40, 39.9, 20, 10)] == \
        ["Very bullish", "Very bullish", "Bullish", "Neutral", "Neutral", "Bearish", "Bearish", "Very bearish"]


def test_stale_monthly():
    today = date(2026, 11, 30)
    assert signal.is_stale(today - timedelta(days=121), "m", today) is True
    assert signal.is_stale(today - timedelta(days=30), "m", today) is False
    assert signal.is_stale(None, "d", today) is True


def test_pace_pct_daily_uses_elapsed_days():
    # 21 trading days inside one calendar month: calendar-month difference is 0, so elapsed days are used
    d = [date(2026, 1, 2) + timedelta(days=i) for i in range(29)]
    vals = [100.0] * 28 + [101.0]
    got = signal.pace(d, vals, 28, 21, "pct", freq="d")
    months = (d[28] - d[7]).days / 30.4375
    assert got == pytest.approx(((1.01) ** (12 / months) - 1) * 100)


def test_signal_daily_pct_does_not_crash():
    d = [date(2014, 1, 1) + timedelta(days=i) for i in range(3000)]
    vals = [100.0 * (1.0002 ** i) * (1 + 0.01 * ((i * 7919) % 13 - 6) / 6) for i in range(3000)]
    assert signal.signal(d, vals, "d", "pct")["z"] is not None
