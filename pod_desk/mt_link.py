"""Read driver z-scores from the Macro Terminal's own cache.json, if its path is set in config.
Read-only: the desk never imports, copies or writes the Macro Terminal's code or files."""
import json
from datetime import datetime, timedelta
from pathlib import Path

TOLERANCE = 0.05   # the Terminal rounds z to 2 dp


def mt_z(path, mt_id, now=None, max_age_hours=36):
    """{'z', 'date', 'fetched_at'} for one factor, or None when there is no path, no file, an unreadable file,
    a cache older than max_age_hours, or no scored z for that id."""
    if not path or not Path(path).exists():
        return None
    try:
        raw = json.loads(Path(path).read_text())
        fetched = datetime.fromisoformat(raw["fetched_at"])
    except (ValueError, KeyError, OSError):
        return None
    now = now or datetime.now(fetched.tzinfo)
    if now - fetched > timedelta(hours=max_age_hours):
        return None
    f = next((f for f in raw.get("factors", []) if f.get("id") == mt_id), None)
    if not f or f.get("z") is None:
        return None
    return dict(z=f["z"], date=f.get("date"), fetched_at=raw["fetched_at"])


def reconcile(own_z, mt_z_value, tol=TOLERANCE):
    if own_z is None or mt_z_value is None or abs(own_z - mt_z_value) <= tol:
        return None
    return f"Macro Terminal z {mt_z_value:.2f} differs from this desk's {own_z:.2f} for the same series (check both caches are current)"
