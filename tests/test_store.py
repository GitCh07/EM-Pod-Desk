from datetime import date, datetime
from pod_desk.schema import Series
from pod_desk.store import Store


def S(points, **kw):
    return Series("DGS10", "10y", "FRED", "https://fred.stlouisfed.org/series/DGS10", "%", "d", points,
                  datetime(2026, 11, 30, 12, 0), **kw)


def test_store_roundtrip(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    s = S([(date(2026, 1, 1), 4.1), (date(2026, 1, 2), 4.2), (date(2026, 1, 5), 4.0)], note="n")
    st.put(s)
    assert st.get("FRED", "DGS10") == s


def test_store_put_replaces_points(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    st.put(S([(date(2026, 1, 1), 4.1), (date(2026, 1, 2), 4.2)]))
    st.put(S([(date(2026, 1, 2), 9.9)]))
    assert st.get("FRED", "DGS10").points == [(date(2026, 1, 2), 9.9)]


def test_error_series_roundtrip(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    st.put(S([], error="FRED_API_KEY not set"))
    got = st.get("FRED", "DGS10")
    assert got.ok is False and got.error == "FRED_API_KEY not set"


def test_failed_refetch_keeps_last_good_points(tmp_path):
    # A failed fetch must not wipe yesterday's good data; it is stored as a note on the kept series.
    st = Store(tmp_path / "c.sqlite")
    st.put(S([(date(2026, 1, 1), 4.1)]))
    st.put(S([], error="HTTP 500"))
    got = st.get("FRED", "DGS10")
    assert got.points == [(date(2026, 1, 1), 4.1)] and got.error is None
    assert "HTTP 500" in got.note


def test_kv_and_snapshot(tmp_path):
    st = Store(tmp_path / "c.sqlite")
    assert st.get_kv("x") is None and st.latest_snapshot() is None
    st.put_kv("x", {"a": 1})
    assert st.get_kv("x")["a"] == 1
    st.put_snapshot('{"s": 1}')
    st.put_snapshot('{"s": 2}')
    assert st.latest_snapshot() == '{"s": 2}'


def test_missing_returns_none(tmp_path):
    assert Store(tmp_path / "c.sqlite").get("FRED", "NOPE") is None
