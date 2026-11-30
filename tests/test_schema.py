from datetime import date, datetime
import pytest
from pod_desk.schema import Figure, Series


def test_figure_requires_source_when_valued():
    with pytest.raises(ValueError):
        Figure(1.0, "%", "", "", None)


def test_figure_valued_ok():
    f = Figure(1.5, "%", "FRED", "https://fred.stlouisfed.org/series/DGS10", date(2026, 11, 27), glossary_id="ust10")
    d = f.to_dict()
    assert d["value"] == 1.5 and d["asof"] == "2026-11-27" and d["glossary_id"] == "ust10"


def test_unavailable_figure_has_reason():
    f = Figure.unavailable_because("x")
    assert f.to_dict()["unavailable"] == "x" and f.value is None


def test_unvalued_without_reason_rejected():
    with pytest.raises(ValueError):
        Figure(None, "%", "FRED", "u", None)


def test_series_ok_and_asof():
    s = Series("a", "A", "FRED", "u", "", "d", [(date(2020, 1, 1), 1.0), (date(2020, 1, 2), 2.0)], datetime.now())
    assert s.ok and s.asof == date(2020, 1, 2)
    assert not Series("a", "A", "FRED", "u", "", "d", [], datetime.now(), error="e").ok
