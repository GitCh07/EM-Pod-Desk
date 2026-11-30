from datetime import date, datetime
import numpy as np
import pandas as pd
import pytest
from pod_desk.config import SleeveCfg
from pod_desk.schema import Series
from pod_desk.store import Store
from pod_desk.scoring import sleeves
from pod_desk.scoring.drivers import DriverRead
from pod_desk.schema import Figure
from pod_desk.providers.free import yahoo

TODAY = date(2026, 11, 30)


def read(id, changes, zhist, z, role="score"):
    return DriverRead(id=id, label=id, role=role, sign_note="", current=Figure(1.0, "", "FRED", "https://x", date(2026, 11, 27)),
                      z=z, monthly_changes=changes, z_history=zhist, change_source="t")


def setup(tmp_path, months=120, seed=1):
    rng = np.random.default_rng(seed)
    me = pd.date_range(end="2026-11-30", periods=months, freq="ME")
    x1, x2 = rng.normal(size=months), rng.normal(size=months)
    rets = 1.5 * x1 - 0.8 * x2 + rng.normal(0, 0.3, months)
    price = 100 * np.cumprod(1 + rets / 100)
    st = Store(tmp_path / "c.sqlite")
    st.put(Series("EEM", "EEM", yahoo.SOURCE, "https://finance.yahoo.com/quote/EEM", "$", "d",
                  [(d.date(), float(p)) for d, p in zip(me, price)], datetime(2026, 11, 30)))
    z = pd.Series(np.linspace(-1, 1, months), index=me)
    ds = [read("usd_em", pd.Series(x1, index=me), z, 0.5), read("em_oas", pd.Series(x2, index=me), z.tail(30), 1.0)]
    return st, ds


def test_score_is_sum_of_contributions(tmp_path):
    st, ds = setup(tmp_path)
    r = sleeves.build_sleeve(SleeveCfg("em_eq", "EM Equity", "EEM", "MSCI"), st, ds, TODAY)
    assert r.score == pytest.approx(sum(r.contributions.values()), abs=1e-12)
    assert set(r.contributions) == {"usd_em", "em_oas"}


def test_percentile_uses_long_history_drivers_only(tmp_path):
    st, ds = setup(tmp_path)
    r = sleeves.build_sleeve(SleeveCfg("em_eq", "EM Equity", "EEM", "MSCI"), st, ds, TODAY)
    assert r.excluded_from_percentile == ["em_oas"]
    assert 0 <= r.percentile <= 100 and r.bias in ("Very bullish", "Bullish", "Neutral", "Bearish", "Very bearish")
    assert len(r.spark) > 0


def test_current_incomplete_month_excluded(tmp_path):
    st, ds = setup(tmp_path)
    r = sleeves.build_sleeve(SleeveCfg("em_eq", "EM Equity", "EEM", "MSCI"), st, ds, TODAY)
    assert r.betas.end == date(2026, 10, 31)


def test_unavailable_reason_counts_months(tmp_path):
    st, ds = setup(tmp_path, months=21)
    r = sleeves.build_sleeve(SleeveCfg("em_eq", "EM Equity", "EEM", "MSCI"), st, ds, TODAY)
    assert r.unavailable == "Needs 36 months of returns, has 19" and r.score is None and r.bias is None


def test_missing_proxy_unavailable(tmp_path):
    _, ds = setup(tmp_path)
    r = sleeves.build_sleeve(SleeveCfg("em_eq", "EM Equity", "EEM", "MSCI"), Store(tmp_path / "e.sqlite"), ds, TODAY)
    assert r.unavailable.startswith("No prices for EEM")


def test_display_and_unscored_drivers_ignored(tmp_path):
    st, ds = setup(tmp_path)
    ds.append(read("em_oas_asia", ds[0].monthly_changes, ds[0].z_history, 2.0, role="display"))
    ds.append(read("oil", ds[0].monthly_changes, ds[0].z_history, None))
    r = sleeves.build_sleeve(SleeveCfg("em_eq", "EM Equity", "EEM", "MSCI"), st, ds, TODAY)
    assert "em_oas_asia" not in r.contributions and "oil" not in r.contributions
    assert "oil" in r.dropped


def test_percentile_from_history():
    assert sleeves.percentile_of(85.0, pd.Series(np.arange(1, 101, dtype=float))) == pytest.approx(85.0)
