"""Test-only provider: deterministic synthetic series for every configured id. Never used by the app."""
import math
import zlib
from datetime import date, datetime, timedelta

from pod_desk.providers.free import yahoo
from pod_desk.schema import Series

TODAY = date(2026, 11, 30)


def bdays(start, end):
    d, out = start, []
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _wave(key, n, base, amp, drift=0.0):
    k = zlib.crc32(key.encode()) % 97 + 3
    return [base * (1 + drift) ** i + amp * (math.sin(i / (20 + k)) + 0.4 * math.sin(i / (3 + k % 5)) + 0.2 * math.cos(i * k / 7))
            for i in range(n)]


class FakeProvider:
    def __init__(self, fail=(), short=(), end=TODAY - timedelta(days=3)):
        self.fail, self.short, self.end, self.calls = set(fail), set(short), end, []

    def series(self, source, id, start):
        self.calls.append((source, id))
        if id in self.fail or source in self.fail:
            return Series(id, id, source, f"https://fred.stlouisfed.org/series/{id}", "", "d", [], datetime.now(), error="HTTP 500")
        if source == "OECD":
            months = [date(2005 + i // 12, i % 12 + 1, 1) for i in range((self.end.year - 2005) * 12 + self.end.month - 2)]
            return Series(id, f"OECD CLI {id}", "OECD", "https://data-explorer.oecd.org", "index", "m",
                          list(zip(months, _wave(id, len(months), 100, 1.5))), datetime.now())
        if id == "PCOPPUSDM":
            months = [date(2005 + i // 12, i % 12 + 1, 1) for i in range((self.end.year - 2005) * 12 + self.end.month - 1)]
            return Series(id, id, "FRED", f"https://fred.stlouisfed.org/series/{id}", "USD/t", "m",
                          list(zip(months, _wave(id, len(months), 7000, 900))), datetime.now())
        start_d = date(2023, 11, 30) if id.startswith("BAML") or id in self.short else date(2008, 1, 2)
        d = bdays(start_d, self.end)
        base = 120 if id.startswith("DTWEX") else 2.0 if id.startswith("BAML") else 20 if "VX" in id or "VIX" in id else 80 if "OIL" in id else 3.0
        return Series(id, id, "FRED", f"https://fred.stlouisfed.org/series/{id}", "", "d",
                      list(zip(d, _wave(id, len(d), base, base * 0.08))), datetime.now())

    def prices(self, ticker, start, adjusted=True):
        self.calls.append(("Yahoo", ticker))
        if ticker in self.fail:
            return Series(ticker if adjusted else f"{ticker}:close", ticker, yahoo.SOURCE, f"https://finance.yahoo.com/quote/{ticker}",
                          "$", "d", [], datetime.now(), error="Yahoo returned no prices")
        first = date(2017, 1, 11) if ticker == "EMXC" else date(2008, 1, 2)
        d = bdays(first, self.end)
        vals = _wave(ticker, len(d), 50, 4, drift=0.00012)
        if not adjusted:
            n = len(vals)   # unadjusted sits above adjusted in the past and equals it on the latest day, as on Yahoo
            vals = [v * (1 + 0.25 * (n - 1 - i) / (n - 1)) for i, v in enumerate(vals)]
        return Series(ticker if adjusted else f"{ticker}:close", ticker, yahoo.SOURCE, f"https://finance.yahoo.com/quote/{ticker}",
                      "$", "d", list(zip(d, vals)), datetime.now())

    def benchmark(self, ticker, store=None):
        return dict(ticker=ticker, index_name=f"Test {ticker} Index", excerpt="seeks to track the Test Index",
                    filing_url="https://www.sec.gov/test", filing_date="2026-03-01", form="497K", error=None,
                    fund_name=f"Test {ticker} Fund", class_name="CLASS I SHARES", series_id="S000000001",
                    docs_url="https://funds.example.com/docs",
                    fees=dict(gross=0.95, net=0.85, note="", filing_url="https://www.sec.gov/test", filing_date="2026-03-01", form="497K",
                              source="SEC EDGAR summary prospectus fee table", url="https://www.sec.gov/test", asof="2026-03-01"))

    def holdings(self, ticker, store=None):
        if ticker in self.fail:
            return dict(error="N-PORT lookup failed: test")
        return dict(report_date="2026-09-30", net_assets=2.5e9, n_holdings=310, top10_pct=24.0,
                    top10=[dict(name="Taiwan Semi", pct=9.5)], countries=[dict(code="CN", name="China", pct=27.0),
                    dict(code="TW", name="Taiwan", pct=19.0), dict(code="IN", name="India", pct=17.0)],
                    other_countries_pct=37.0, focus=dict(CN=27.0, HK=2.0, TW=19.0, IN=17.0, KR=9.0), usd_pct=4.0,
                    assets={"Equity": 98.0, "Cash vehicles": 2.0}, filing_url="https://www.sec.gov/nport", filing_date="2026-11-29")
