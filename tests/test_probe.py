from datetime import date, datetime
from pod_desk.config import load_config
from pod_desk import probe
from pod_desk.schema import Series


class FakeProvider:
    def series(self, source, id, start):
        if id == "DTWEXEMEGS":
            raise RuntimeError("boom 500")
        return Series(id, id, source, "https://x", "", "d", [(date(2020, 1, 1), 1.0), (date(2020, 1, 2), 2.0)], datetime.now())

    def prices(self, ticker, start):
        return Series(ticker, ticker, "Yahoo", "https://y", "$", "d", [(date(2020, 1, 1), 1.0)], datetime.now())


def test_probe_reports_failure():
    rows = probe.run(load_config(env={}), FakeProvider())
    bad = [r for r in rows if r.id == "DTWEXEMEGS"]
    assert bad and bad[0].ok is False and "boom 500" in bad[0].message
    others = [r for r in rows if r.id != "DTWEXEMEGS"]
    assert others and all(r.ok for r in others)
    assert any(r.kind == "ticker" and r.id == "EEM" for r in rows)


def test_probe_error_series_not_ok():
    class P(FakeProvider):
        def prices(self, ticker, start):
            return Series(ticker, ticker, "Yahoo", "https://y", "$", "d", [], datetime.now(), error="no prices")
    rows = probe.run(load_config(env={}), P())
    r = next(r for r in rows if r.id == "EEM")
    assert r.ok is False and r.message == "no prices"
