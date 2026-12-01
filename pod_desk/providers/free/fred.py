"""FRED (St. Louis Fed) via its JSON API. Needs FRED_API_KEY."""
import re
import time
from datetime import date, datetime

import requests

from ...schema import Series

API = "https://api.stlouisfed.org/fred"
PAGE = "https://fred.stlouisfed.org/series/{}"


def _err(id, msg):
    return _series(id, id, "", "", [], msg)


def _series(id, label, unit, freq, points, error=None):
    return Series(
        id, label, "FRED", PAGE.format(id), unit, freq, points, datetime.now(), error=error)


def _get(http, path, params, key, sleep):
    """One retry on 429/5xx. Returns parsed JSON or raises RuntimeError with the key scrubbed."""
    for attempt in range(2):
        r = http.get(f"{API}/{path}", params={**params, "api_key": key, "file_type": "json"}, timeout=20)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504) and attempt == 0:
            sleep(2)
            continue
        try:
            msg = r.json().get("error_message", "")
        except Exception:
            msg = r.text[:200]
        raise RuntimeError(f"FRED HTTP {r.status_code}: {msg}".replace(key, "***"))


KEY_RE = re.compile(r"[a-z0-9]{32}")


def clean_key(key):
    """FRED keys are 32 lowercase letters and digits. Trim stray spaces and quotes; lower-case is safe."""
    return (key or "").strip().strip('"').strip("'").lower()


def fetch(key, id, start, http=requests, sleep=time.sleep):
    if not key:
        return _err(id, "FRED_API_KEY not set")
    key = clean_key(key)
    if not KEY_RE.fullmatch(key):
        return _err(id, f"FRED_API_KEY in .env is not a FRED key: it should be 32 letters and numbers, this one has "
                        f"{len(key)} characters. Copy it from fredaccount.stlouisfed.org/apikeys")
    try:
        meta = _get(http, "series", {"series_id": id}, key, sleep)["seriess"][0]
        obs = _get(http, "series/observations", {"series_id": id, "observation_start": start.isoformat()}, key, sleep)
    except Exception as e:
        return _err(id, str(e).replace(key, "***"))
    points = [(date.fromisoformat(o["date"]), float(o["value"])) for o in obs["observations"] if o["value"] not in (".", "")]
    s = _series(id, meta["title"], meta.get("units_short", ""), meta.get("frequency_short", "").lower(), points)
    if not points:
        s.error = "FRED returned no observations"
    return s
