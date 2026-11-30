from datetime import date, datetime, timedelta
import math
import pytest
from pod_desk.config import DriverCfg
from pod_desk.schema import Series
from pod_desk.store import Store
from pod_desk.scoring import drivers, signal
from pod_desk.providers.free import yahoo

TODAY = date(2026, 11, 30)


def bdays(start, end):
    d, out = start, []
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def put(st, source, id, dates, vals, **kw):
    st.put(Series(id, id, source, f"https://fred.stlouisfed.org/series/{id}", "%", "d", list(zip(dates, vals)),
                  datetime(2026, 11, 30), **kw))


def wave(n, base=4.0):
    return [base + math.sin(i / 37) + 0.3 * math.sin(i / 5) for i in range(n)]


def cfg(**kw):
    base = dict(id="ust10", label="10-year Treasury yield", source="FRED", series=["DGS10"], kind="level", freq="d")
    base.update(kw)
    return DriverCfg(**base)


def test_derived_spread_common_dates_only():
    a = Series("A", "A", "FRED", "https://a", "%", "d", [(date(2026, 1, d), float(d)) for d in (1, 2, 3)], datetime.now())
    b = Series("B", "B", "FRED", "https://b", "%", "d", [(date(2026, 1, d), 1.0) for d in (2, 3, 4)], datetime.now())
    s = drivers.derive(a, b, "minus")
    assert s.points == [(date(2026, 1, 2), 1.0), (date(2026, 1, 3), 2.0)]
    assert s.url == "https://a" and "A" in s.label and "B" in s.label


def test_missing_series_gives_unavailable(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    st.put(Series("DGS10", "x", "FRED", "https://fred.stlouisfed.org/series/DGS10", "", "d", [], datetime.now(), error="FRED_API_KEY not set"))
    r = drivers.build_driver(cfg(), st, TODAY)
    assert r.current.unavailable.startswith("FRED_API_KEY not set") and r.z is None and r.current.value is None


def test_never_fetched_is_unavailable(tmp_path):
    r = drivers.build_driver(cfg(), Store(tmp_path / "c.sqlite"), TODAY)
    assert r.current.unavailable == "Not fetched yet: run a refresh"


def test_current_figure_and_z(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    d = bdays(date(2012, 1, 2), date(2026, 11, 27))
    v = wave(len(d))
    put(st, "FRED", "DGS10", d, v)
    r = drivers.build_driver(cfg(), st, TODAY)
    assert r.current.value == v[-1] and r.current.asof == d[-1] and r.current.source == "FRED"
    assert r.current.glossary_id == "driver.ust10"
    assert r.z == pytest.approx(signal.signal(d, v, "d", "level")["z"])
    assert r.short_history is False and r.stale is False


def test_short_history_flag(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    d = bdays(date(2023, 11, 1), date(2026, 11, 27))
    put(st, "FRED", "BAMLEMCBPIOAS", d, wave(len(d), 1.5))
    r = drivers.build_driver(cfg(id="em_oas", series=["BAMLEMCBPIOAS"]), st, TODAY)
    assert r.short_history is True and r.z is not None


def test_stale_flag(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    d = bdays(date(2012, 1, 2), date(2026, 10, 1))
    put(st, "FRED", "DGS10", d, wave(len(d)))
    assert drivers.build_driver(cfg(), st, TODAY).stale is True


def test_history_proxy_used_for_changes(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    d = bdays(date(2023, 11, 1), date(2026, 11, 27))
    put(st, "FRED", "BAMLEMCBPIOAS", d, wave(len(d), 1.5))
    dp = bdays(date(2012, 4, 2), date(2026, 11, 27))
    put(st, yahoo.SOURCE, "EMHY", dp, [50 * 1.0003 ** i for i in range(len(dp))])
    put(st, yahoo.SOURCE, "IEI", dp, [100 * 1.0001 ** i for i in range(len(dp))])
    r = drivers.build_driver(cfg(id="em_oas", series=["BAMLEMCBPIOAS"], history_proxy=["EMHY", "IEI"]), st, TODAY)
    assert "proxy" in r.change_source and "EMHY" in r.change_source
    assert len(r.monthly_changes) > 150
    assert (r.monthly_changes < 0).all()   # EMHY out-returns IEI every month -> negated gap (spread tighter) < 0


def test_level_changes_are_differences(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    d = [date(2020, m, 28) for m in range(1, 13)]
    put(st, "FRED", "DGS10", d, [float(m) for m in range(1, 13)])
    r = drivers.build_driver(cfg(freq="m"), st, TODAY)
    assert list(r.monthly_changes.round(9)) == [1.0] * 11


def test_spark_last_60_month_ends(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    d = bdays(date(2012, 1, 2), date(2026, 11, 27))
    put(st, "FRED", "DGS10", d, wave(len(d)))
    r = drivers.build_driver(cfg(), st, TODAY)
    assert len(r.spark) == 60 and r.spark[-1][0] == "2026-11-27"


def test_z_history_point_in_time(tmp_path):
    # z at a past month-end uses only data up to that month-end
    st = Store(tmp_path / "c.sqlite")
    d = bdays(date(2010, 1, 4), date(2026, 11, 27))
    v = wave(len(d))
    put(st, "FRED", "DGS10", d, v)
    r = drivers.build_driver(cfg(), st, TODAY)
    cut = max(i for i, x in enumerate(d) if x <= date(2020, 6, 30))
    expect = signal.signal(d[:cut + 1], v[:cut + 1], "d", "level")["z"]
    assert r.z_history.loc["2020-06"].iloc[0] == pytest.approx(expect)
