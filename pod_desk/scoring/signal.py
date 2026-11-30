"""The Macro Terminal's scoring maths, reimplemented (not forked) so driver z-scores mean the same thing
in both tools: short pace minus long pace, scaled by the median absolute deviation of that gap over ten years."""
import bisect
import statistics
from datetime import timedelta

WINDOWS = {"d": (21, 252), "w": (4, 52), "m": (3, 12), "q": (1, 4)}
THRESHOLD = 0.5
MIN_HISTORY = 24
STALE_DAYS = {"d": 10, "w": 21, "m": 120, "q": 220}
LOOKBACK_DAYS = 3653


def pace(dates, vals, i, n, kind, freq="m"):
    """The reading at index i measured over the previous n observations. Monthly and quarterly series count
    calendar months, as the Macro Terminal does (a skipped release does not distort the rate); daily and weekly
    series count elapsed days / 30.4375, because a 21-day window can sit inside one calendar month."""
    if kind == "level":
        return sum(vals[i - n + 1:i + 1]) / n
    if freq in ("d", "w"):
        months = (dates[i] - dates[i - n]).days / 30.4375
    else:
        months = (dates[i].year - dates[i - n].year) * 12 + dates[i].month - dates[i - n].month
    if kind == "pct":
        return ((vals[i] / vals[i - n]) ** (12 / months) - 1) * 100
    return (vals[i] - vals[i - n]) / months


def robust_z(gaps):
    """Last gap divided by 1.4826 x MAD of all gaps (MAD, not stdev, so 2020 does not swamp the scale)."""
    mid = statistics.median(gaps)
    typical = 1.4826 * statistics.median(abs(g - mid) for g in gaps)
    return None if typical == 0 else gaps[-1] / typical


def signal(dates, vals, freq, kind):
    short_n, long_n = WINDOWS[freq]
    if len(vals) <= long_n:
        return None
    start = max(long_n, bisect.bisect_left(dates, dates[-1] - timedelta(days=LOOKBACK_DAYS)))
    gaps = [pace(dates, vals, i, short_n, kind, freq) - pace(dates, vals, i, long_n, kind, freq) for i in range(start, len(vals))]
    if len(gaps) < MIN_HISTORY:
        return None
    z = robust_z(gaps)
    if z is None:
        return None
    last = len(vals) - 1
    return dict(short=pace(dates, vals, last, short_n, kind, freq), long=pace(dates, vals, last, long_n, kind, freq), z=z)


def vote(z):
    return None if z is None else (z > THRESHOLD) - (z < -THRESHOLD)


def percentile_bias(p):
    if p >= 80:
        return "Very bullish"
    if p >= 60:
        return "Bullish"
    if p >= 40:
        return "Neutral"
    if p >= 20:
        return "Bearish"
    return "Very bearish"


def is_stale(asof, freq, today):
    return asof is None or (today - asof).days > STALE_DAYS[freq]
