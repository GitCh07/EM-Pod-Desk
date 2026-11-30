"""OECD composite leading indicators from the OECD SDMX API (no key needed). The dataflow and key
pattern live in config.toml [oecd] so a rename at OECD is a config change."""
import io
from datetime import date, datetime

import pandas as pd
import requests

from ...schema import Series

API = "https://sdmx.oecd.org/public/rest/data/{dataflow}/{key}"
AREAS = {"CHN": "China", "G20": "G20", "OECD": "OECD total"}
SERIES_DIMS = ["MEASURE", "UNIT_MEASURE", "ACTIVITY", "ADJUSTMENT", "TRANSFORMATION", "TIME_HORIZ", "METHODOLOGY"]


def cli(area, start, conf, http=requests):
    page = conf.get("page", "https://data-explorer.oecd.org")

    def out(points, error=None):
        return Series(area, f"OECD composite leading indicator, {AREAS.get(area, area)}", "OECD", page, "index", "m",
                      points, datetime.now(), error=error)

    if area not in AREAS:
        return out([], f"No OECD leading-indicator area configured for {area}")
    url = API.format(dataflow=conf["dataflow"], key=conf["key"].format(area=area))
    try:
        r = http.get(url, params={"startPeriod": start.strftime("%Y-%m"), "format": "csvfilewithlabels"}, timeout=30)
    except Exception as e:
        return out([], f"OECD request failed: {type(e).__name__}: {e}")
    if r.status_code != 200:
        return out([], f"OECD HTTP {r.status_code}: {r.text[:120]}")
    df = pd.read_csv(io.StringIO(r.text), dtype=str)
    df = df[df["REF_AREA"] == area].dropna(subset=["OBS_VALUE"])
    dims = [c for c in SERIES_DIMS if c in df]
    if dims and df[dims].drop_duplicates().shape[0] > 1:
        return out([], f"OECD returned more than one series for {area}; tighten [oecd].key in config.toml")
    points = sorted((date.fromisoformat(p + "-01"), float(v)) for p, v in zip(df["TIME_PERIOD"], df["OBS_VALUE"]))
    return out(points, None if points else f"OECD returned no observations for {area}")
