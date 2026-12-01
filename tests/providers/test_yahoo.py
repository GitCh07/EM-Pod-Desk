from datetime import date
import math
import pandas as pd
from pod_desk.providers.free import yahoo


class FakeTicker:
    def __init__(self, df):
        self.df = df

    def history(self, start=None, auto_adjust=None, actions=None):
        assert auto_adjust is False
        return self.df


class FakeYF:
    def __init__(self, df):
        self.df = df

    def Ticker(self, t):
        return FakeTicker(self.df)


def frame():
    idx = pd.DatetimeIndex(["2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"], tz="America/New_York")
    return pd.DataFrame({"Close": [40.0, 41.0, float("nan"), 42.0], "Adj Close": [39.0, 40.0, 40.5, 41.0]}, index=idx)


def test_adjusted_and_unadjusted():
    a = yahoo.prices("EEM", date(2020, 1, 1), yf=FakeYF(frame()))
    assert a.points[-1] == (date(2026, 11, 27), 41.0) and len(a.points) == 4
    assert a.url == "https://finance.yahoo.com/quote/EEM" and a.source == "Yahoo Finance via yfinance"
    assert a.id == "EEM"
    c = yahoo.prices("EEM", date(2020, 1, 1), adjusted=False, yf=FakeYF(frame()))
    assert c.id == "EEM:close" and [v for _, v in c.points] == [40.0, 41.0, 42.0]


def test_yahoo_empty_is_error():
    s = yahoo.prices("ZZZZ", date(2020, 1, 1), yf=FakeYF(pd.DataFrame()))
    assert "no prices" in s.error


def test_nonpositive_dropped_with_note():
    df = frame()
    df.loc[df.index[1], "Adj Close"] = 0.0
    s = yahoo.prices("EEM", date(2020, 1, 1), yf=FakeYF(df))
    assert all(v > 0 and math.isfinite(v) for _, v in s.points) and len(s.points) == 3
    assert "dropped 1" in s.note


def test_one_download_serves_both_series(monkeypatch):
    calls = []

    class YF(FakeYF):
        def Ticker(self, t):
            calls.append(t)
            return FakeTicker(frame())
    import sys, types
    monkeypatch.setitem(sys.modules, "yfinance", YF(None))
    yahoo._RECENT.clear()
    a = yahoo.prices("EEM", date(2020, 1, 1))
    c = yahoo.prices("EEM", date(2020, 1, 1), adjusted=False)
    assert calls == ["EEM"] and a.ok and c.ok
