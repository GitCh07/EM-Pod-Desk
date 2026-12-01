"""Strict JSON for the browser. Python writes NaN and Infinity into JSON, but browsers refuse to parse them,
so one bad float would blank a whole page. Every value the desk saves or serves passes through clean()."""
import math


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):   # numpy scalars
        try:
            o = o.item()
        except (ValueError, TypeError):
            return str(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o
