from datetime import date
from pathlib import Path
from pod_desk.config import load_config
from pod_desk.providers.free import oecd

FIX = Path(__file__).parent.parent / "fixtures"


class R:
    def __init__(self, status, text):
        self.status_code, self.text = status, text


class Http:
    def __init__(self, status=200, text=None):
        self.status, self.text, self.urls = status, text, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.urls.append(url)
        return R(self.status, self.text if self.text is not None else (FIX / "oecd_cli.csv").read_text())


def test_parse_cli_csv():
    http = Http()
    s = oecd.cli("CHN", date(2000, 1, 1), load_config(env={}).oecd, http=http)
    assert s.points == [(date(2026, 8, 1), 99.10), (date(2026, 9, 1), 99.21), (date(2026, 10, 1), 99.35)]
    assert s.source == "OECD" and s.url.startswith("https://data-explorer.oecd.org")
    assert "CHN.M.LI" in http.urls[0]


def test_unknown_area_error():
    s = oecd.cli("XXX", date(2000, 1, 1), load_config(env={}).oecd, http=Http())
    assert s.error and "XXX" in s.error


def test_http_error():
    s = oecd.cli("CHN", date(2000, 1, 1), load_config(env={}).oecd, http=Http(404, "NoRecordsFound"))
    assert s.error and "404" in s.error


def test_ambiguous_series_is_error():
    text = (FIX / "oecd_cli.csv").read_text().splitlines()
    extra = text[1].replace(",AA,Amplitude adjusted,", ",NOR,Normalised,")
    s = oecd.cli("CHN", date(2000, 1, 1), load_config(env={}).oecd, http=Http(200, "\n".join(text + [extra])))
    assert s.error and "more than one" in s.error
