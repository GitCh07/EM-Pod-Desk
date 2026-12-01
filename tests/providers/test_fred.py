import json
from datetime import date
from pathlib import Path
import pytest
from pod_desk.providers.free import fred

FIX = Path(__file__).parent.parent / "fixtures"
KEY = "0123456789abcdef0123456789abcdef"


class Resp:
    def __init__(self, status, payload):
        self.status_code, self._p = status, payload
        self.text = json.dumps(payload) if not isinstance(payload, str) else payload

    def json(self):
        return self._p if not isinstance(self._p, str) else json.loads(self._p)


class FakeHttp:
    def __init__(self, status=200):
        self.status, self.calls = status, []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if self.status != 200:
            return Resp(self.status, {"error_code": self.status, "error_message": f"Bad Request. api_key={params['api_key']} invalid"})
        name = "fred_series.json" if url.endswith("/series") else "fred_observations.json"
        return Resp(200, json.loads((FIX / name).read_text()))


def test_parse_drops_dots():
    s = fred.fetch(KEY, "DTWEXEMEGS", date(2000, 1, 1), http=FakeHttp(), sleep=lambda _: None)
    assert s.points == [(date(2026, 11, 24), 129.8847), (date(2026, 11, 26), 130.209), (date(2026, 11, 27), 130.4018)]
    assert s.unit == "Index Jan 2006=100" and s.label.startswith("Nominal Emerging")


def test_url_is_public_page():
    s = fred.fetch(KEY, "DTWEXEMEGS", date(2000, 1, 1), http=FakeHttp(), sleep=lambda _: None)
    assert s.url == "https://fred.stlouisfed.org/series/DTWEXEMEGS"
    assert s.source == "FRED"


def test_no_key_is_unavailable():
    http = FakeHttp()
    s = fred.fetch(None, "DTWEXEMEGS", date(2000, 1, 1), http=http)
    assert s.error == "FRED_API_KEY not set" and http.calls == []


def test_http_error_kept_without_key_leak():
    s = fred.fetch(KEY, "NOPE", date(2000, 1, 1), http=FakeHttp(400), sleep=lambda _: None)
    assert s.error and "400" in s.error
    assert KEY not in s.error


def test_retry_on_500_then_error():
    http = FakeHttp(500)
    s = fred.fetch(KEY, "X", date(2000, 1, 1), http=http, sleep=lambda _: None)
    assert s.error and len(http.calls) == 2


def test_network_exception_becomes_error():
    class Boom:
        def get(self, *a, **k):
            raise ConnectionError("no route to host")
    s = fred.fetch(KEY, "X", date(2000, 1, 1), http=Boom(), sleep=lambda _: None)
    assert "no route" in s.error


def test_registry_unknown_provider_raises():
    from pod_desk.providers import get_provider
    from pod_desk.config import load_config
    with pytest.raises(ValueError):
        get_provider("nope", load_config(env={}))
    assert get_provider("free", load_config(env={})) is not None


def test_malformed_key_caught_before_calling():
    http = FakeHttp()
    s = fred.fetch("your_fred_key", "DTWEXEMEGS", date(2000, 1, 1), http=http)
    assert http.calls == []
    assert s.error.startswith("FRED_API_KEY in .env is not a FRED key") and "13 characters" in s.error


def test_key_whitespace_and_case_tolerated():
    http = FakeHttp()
    s = fred.fetch("  ABCDEF0123456789ABCDEF0123456789 ", "DTWEXEMEGS", date(2000, 1, 1), http=http, sleep=lambda _: None)
    assert s.ok and http.calls[0][1]["api_key"] == "abcdef0123456789abcdef0123456789"
